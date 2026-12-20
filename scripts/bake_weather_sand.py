"""Bake single-Principled UCL dielectric surfaces in background mode."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import bpy
import numpy as np


def bake(out, size=512):
    source = Path(bpy.data.filepath)
    if source.name not in ('sand_drying.blend', 'paintedmetal_rusting.blend',
                           'cement_leveling.blend', 'wood_aging.blend', 'leather_aging.blend'):
        raise ValueError(source)
    out.mkdir(parents=True)
    scene = bpy.context.scene
    plane = bpy.data.objects['Plane']
    bpy.ops.object.select_all(action='DESELECT')
    plane.select_set(True)
    bpy.context.view_layer.objects.active = plane
    plane.data.uv_layers.active = plane.data.uv_layers['UVMap']
    plane.data.uv_layers.active.active_render = True
    tree = plane.active_material.node_tree
    output = tree.get_output_node('CYCLES')
    surface = output.inputs['Surface']
    bsdf = surface.links[0].from_node
    graph = tree
    if bsdf.type == 'GROUP':
        active_socket = surface.links[0].from_socket.identifier
        graph = bsdf.node_tree
        group_out = next(n for n in graph.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output)
        surface = next(s for s in group_out.inputs if s.identifier==active_socket)
        bsdf = surface.links[0].from_node
    if bsdf.type != 'BSDF_PRINCIPLED':
        raise ValueError('Expected a single Principled surface')
    # Sample the BSDF itself without converting geometric displacement into normals.
    for link in list(output.inputs['Displacement'].links):
        tree.links.remove(link)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.render.bake.target = 'IMAGE_TEXTURES'
    target = tree.nodes.new('ShaderNodeTexImage')
    img = bpy.data.images.new('Weather', size, size, alpha=False, float_buffer=True, is_data=True)
    target.image = img
    emit = graph.nodes.new('ShaderNodeEmission')

    def channel(key):
        if key == 'Normal':
            graph.links.new(bsdf.outputs[0], surface)
            kind = 'NORMAL'
        else:
            graph.links.new(bsdf.inputs[key].links[0].from_socket, emit.inputs['Color'])
            graph.links.new(emit.outputs[0], surface)
            kind = 'EMIT'
        tree.nodes.active = target
        status = bpy.ops.object.bake(type=kind, uv_layer='UVMap', use_selected_to_active=False,
                                     use_clear=True, margin=0, normal_space='TANGENT',
                                     normal_r='POS_X', normal_g='POS_Y', normal_b='POS_Z')
        if 'FINISHED' not in status:
            raise RuntimeError(status)
        a = np.empty(size*size*4, 'f4')
        img.pixels.foreach_get(a)
        a = a.reshape(size,size,4)[::-1,:,:3].copy()
        if not np.isfinite(a).all():
            raise ValueError(key)
        return a.clip(0, 1)

    times = np.rint(np.linspace(0, 99, 17)).astype(int).tolist()
    records = []
    frames = []
    for f in times:
        scene.frame_set(f)
        base = channel('Base Color')
        rough = channel('Roughness')[:,:,0]
        normal = channel('Normal')
        socket = bsdf.inputs['Metallic']
        metallic = channel('Metallic').max() if socket.is_linked else socket.default_value
        if normal[:,:,2].min()<.5 or metallic!=0:
            raise ValueError('Check normal and metallic assumptions')
        srgb = np.where(base<=.0031308,12.92*base,1.055*base**(1/2.4)-.055)
        frames.append(np.rint(255*np.dstack([srgb,normal[:,:,:2],rough])).astype('u1'))
        rec = dict(frame=f, linear_rgb=float(base.mean()), roughness=float(rough.mean()))
        records.append(rec)
        print(source.stem,rec,flush=True)
    np.save(out/'maps.npy', np.array(frames))
    info = dict(source=source.name, sha256=sha256(source.read_bytes()).hexdigest(), times=times,
                channels=['R','G','B','Nx','Ny','roughness'], model='ggx', size=size,
                blender=bpy.app.version_string, observations=records)
    (out/'info.json').write_text(json.dumps(info,indent=2)+'\n', encoding='utf8')


if __name__=='__main__':
    bake(Path(sys.argv[sys.argv.index('--')+1]).resolve())
