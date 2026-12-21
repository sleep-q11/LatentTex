"""Blender background conversion of the four CC0 Poly Haven models to geometry-only GLB."""
import bpy
from pathlib import Path
import json
import hashlib

root = Path("data/processed/street_ph").resolve()
budgets = {
    'potted_plant_01': dict(leaves=23500, stem=2900, pot=3600, pebbles=4000),
    'potted_plant_02': dict(leaves=9000, pot=4000, dirt=2000),
    'namaqualand_stones_01': dict(default=250),
    'bark_debris_01': dict(default=420),
}

for name, targets in budgets.items():
    folder = root/name
    info = json.loads((root/(name+'.json')).read_text())['gltf']['1k']['gltf']
    for key, asset in {name+'.gltf':info, **info['include']}.items():
        if hashlib.md5((folder/key).read_bytes()).hexdigest()!=asset['md5']:
            raise ValueError(key)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(folder/(name+'.gltf')))
    for obj in bpy.context.scene.objects:
        if obj.type!='MESH':
            continue
        bpy.context.view_layer.objects.active = obj
        if 'default' in targets:
            bpy.ops.object.select_all(action='DESELECT')
            obj.select_set(True)
            bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY',center='BOUNDS')
            obj.location=(0,0,obj.dimensions.z*.5)
        kind = obj.name.split('_')[-1]
        target = targets['default'] if 'default' in targets else targets[kind]
        m = obj.modifiers.new('Simplify','DECIMATE')
        m.ratio = min(1.,target/len(obj.data.polygons))
        bpy.ops.object.modifier_apply(modifier=m.name)
        print(obj.name, len(obj.data.polygons))
    bpy.ops.export_scene.gltf(filepath=str(root/(name+'.glb')),export_format='GLB',
                              export_materials='NONE',export_texcoords=True,export_normals=True)
