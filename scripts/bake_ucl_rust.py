"""Bake UCL's metal_rusting.blend in a standalone Blender background process.

blender -b --factory-startup -Y data/processed/ucl_ode/metal_rusting.blend \
    --python-exit-code 1 -P scripts/bake_ucl_rust.py -- --out outputs/runs/rust

The source is a mix of two closures. We export its material parameters, not
the flash-lit camera image. A single Principled surface is an approximation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np


def bake_rust(out, size, frames):
    scene = bpy.context.scene
    source = Path(bpy.data.filepath)
    if source.name != 'metal_rusting.blend':
        raise ValueError("Load UCL metal_rusting.blend before running this script")
    if size < 16 or any(not scene.frame_start <= f <= scene.frame_end for f in frames):
        raise ValueError("Check image size and scene frame range")
    plane = bpy.data.objects['Plane']
    tree = plane.active_material.node_tree
    surface = tree.get_output_node('CYCLES').inputs['Surface']
    mix = surface.links[0].from_node
    if mix.type != 'MIX_SHADER':
        raise ValueError("Unexpected surface shader")
    weight = mix.inputs[0].links[0].from_socket
    rust, clean = [s.links[0].from_node for s in mix.inputs[1:3]]
    for node in (rust, clean):
        if node.type != 'BSDF_PRINCIPLED' or any(
                node.inputs[k].is_linked for k in ('Metallic', 'Roughness')):
            raise ValueError("Expected two Principled nodes with constant metallic and roughness")
    if any(n.type == 'TEX_NOISE' and n.inputs['Vector'].is_linked for n in tree.nodes):
        raise ValueError("Check procedural texture coordinates before changing UVs")
    out.mkdir(parents=True, exist_ok=False)
    bpy.ops.object.select_all(action='DESELECT')
    plane.select_set(True)
    bpy.context.view_layer.objects.active = plane
    # The default automap covers [-0.5, 1.5]. UVMap covers the entire plane once.
    uv = plane.data.uv_layers
    uv.active_index = uv.find('UVMap')
    uv['UVMap'].active_render = True
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_animated_seed = False
    scene.render.bake.target = 'IMAGE_TEXTURES'
    scene.render.bake.use_cage = False
    target = tree.nodes.new('ShaderNodeTexImage')
    image = bpy.data.images.new('Baked', size, size, alpha=False, float_buffer=True, is_data=True)
    target.image = image
    emission = tree.nodes.new('ShaderNodeEmission')
    color = tree.nodes.new('ShaderNodeMixRGB')
    tree.links.new(weight, color.inputs[0])
    for i, node in enumerate((rust, clean), 1):
        base = node.inputs['Base Color']
        if base.is_linked:
            tree.links.new(base.links[0].from_socket, color.inputs[i])
        else:
            color.inputs[i].default_value = base.default_value

    def bake(kind, signal=None):
        if signal is not None:
            tree.links.new(signal, emission.inputs['Color'])
        tree.links.new((emission if signal is not None else mix).outputs[0], surface)
        tree.nodes.active = target
        result = bpy.ops.object.bake(type=kind, uv_layer='UVMap', margin=0,
            use_selected_to_active=False, use_clear=True, normal_space='TANGENT',
            normal_r='POS_X', normal_g='POS_Y', normal_b='POS_Z')
        if 'FINISHED' not in result:
            raise RuntimeError(result)
        data = np.empty((size, size, 4), dtype=np.float32)
        image.pixels.foreach_get(data.ravel())
        if not np.isfinite(data).all():
            raise ValueError(f"Non-finite values baking {kind}")
        return data[:, :, :3]

    # Store explicit 8-bit values without the scene's display transform.
    png = bpy.data.images.new('PNG', size, size, alpha=False, is_data=True)
    png.file_format = 'PNG'
    rgba = np.ones((size, size, 4), dtype=np.float32)

    def save(path, data):
        rgba[:, :, :3] = np.clip(data, 0, 1)
        png.pixels.foreach_set(rgba.ravel())
        png.filepath_raw = str(path)
        png.save()

    rows = []
    for f in frames:
        scene.frame_set(f)
        folder = out / f'{f:03d}'
        folder.mkdir()
        mask = np.clip(1 - bake('EMIT', weight)[:, :, :1], 0, 1)
        base = np.clip(bake('EMIT', color.outputs[0]), 0, 1)
        normal = bake('NORMAL')
        rough = bake('ROUGHNESS')[:, :, :1]

        def blend(key):
            return mask * rust.inputs[key].default_value + (1-mask) * clean.inputs[key].default_value

        metal = blend('Metallic')
        error = float(np.abs(rough - blend('Roughness')).max())
        if error > 1e-4 or np.min(normal[:, :, 2]) < 0.5:
            raise ValueError(f"Unexpected bake at frame {f}, roughness error {error}")
        srgb = np.where(base <= .0031308, base * 12.92, 1.055 * base**(1/2.4) - .055)
        save(folder / 'Diffuse.png', srgb)
        save(folder / 'nor_gl.png', normal)
        save(folder / 'Roughness.png', rough)
        save(folder / 'Metallic.png', metal)
        save(folder / 'RustMask.png', mask)
        save(folder / 'arm.png', np.concatenate((np.ones_like(rough), rough, metal), axis=-1))
        rows.append(dict(frame=f, rust_mean=float(mask.mean()), roughness_mean=float(rough.mean()),
                         metallic_mean=float(metal.mean()), roughness_max_error=error))
        print(rows[-1], flush=True)
    info = dict(blender=bpy.app.version_string, source=source.name,
                source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                size=size, uv='UVMap', fps=scene.render.fps/scene.render.fps_base,
                color='Diffuse is sRGB Base Color', normal='tangent +Y',
                arm='AO=1 (placeholder), roughness, metallic', mask='1 - Mix Shader factor',
                frames=rows)
    (out / 'bake.json').write_text(json.dumps(info, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--size', type=int, default=1024)
    parser.add_argument('--frames', nargs='+', type=int, default=[0, 12, 25, 36, 43, 50, 65, 73, 99])
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    bake_rust(args.out.resolve(), args.size, sorted(set(args.frames)))
