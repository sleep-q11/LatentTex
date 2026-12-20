"""Bake a street exterior from RTXGI's nested glTF nodes, preserving material IDs."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.bistro_data import PANEL, EXTRA, asset
from src.bistro import Bistro, OUT, SPEC


def unit(v):
    return v / np.maximum(1e-10,np.linalg.norm(v,axis=-1,keepdims=True))


def bake(folder):
    b = Bistro()
    parts = defaultdict(list)
    # Keep tables visible through the door, omit dense bottle and glass collections.
    for ids,m,p in b.walk():
        i = p['material']
        if ids[2] in (2,3464,5094) or ids[3] in (1139,2943) or i not in PANEL+EXTRA:
            continue
        pos = b.positions(m,p)
        bounds = np.array([[-38,-2,-14],[18,26,42]])
        if np.any(pos.min(0)>bounds[1]) or np.any(pos.max(0)<bounds[0]):
            continue
        a = p['attributes']
        uv = b.accessor(a['TEXCOORD_0'])
        t = b.accessor(a['TANGENT'])
        normal = unit(b.accessor(a['NORMAL'])@np.linalg.inv(m[:3,:3]))
        tang = unit(t[:,:3]@m[:3,:3].T)
        sign = np.sign(np.linalg.det(m[:3,:3]))
        vert = np.column_stack((pos,normal,tang,sign*t[:,3],uv,np.full(len(pos),i))).astype('f4')
        idx = b.accessor(p['indices']).reshape(-1,3)
        if sign<0:
            idx = idx[:,::-1]
        parts[i].append((vert,idx))
    verts,inds,table = [],[],{}
    nv = ni = 0
    for i,v in sorted(parts.items()):
        start = ni
        for x,idx in v:
            verts.append(x)
            inds.append(idx.astype('u4')+nv)
            nv += len(x)
            ni += idx.size
        table[str(i)] = [ni-start,start]
    if set(PANEL)-parts.keys():
        raise ValueError('Missing geometry')
    print(nv,'vertices',ni//3,'triangles',len(table),'materials',flush=True)
    folder.mkdir(parents=True)
    np.save(folder/'vertices.npy',np.concatenate(verts))
    np.save(folder/'indices.npy',np.concatenate(inds).reshape(-1))
    (folder/'ranges.json').write_text(json.dumps(table,indent=2))
    # Bake fixed surrounding surfaces to one RGBA atlas, with masked foliage.
    colors,params,layers = [],np.zeros((256,8),'f4'),{}
    for i in sorted(parts):
        if i in PANEL:
            continue
        mat = b.materials[i]
        spec = mat.get('extensions',{}).get(SPEC,{})
        factor = spec.get('diffuseFactor',mat.get('pbrMetallicRoughness',{}).get('baseColorFactor',[1]*4))
        uri = b.maps(i).get('base')
        if uri not in layers:
            if uri:
                with Image.open(asset(uri)) as im:
                    img = np.asarray(im.convert('RGBA').resize((256,256),Image.Resampling.LANCZOS))
            else:
                img = np.full((256,256,4),255,'u1')
            layers[uri] = len(colors)
            colors.append(img)
        glass = 'KHR_materials_transmission' in mat.get('extensions',{})
        emission = np.array(mat.get('emissiveFactor',[0,0,0]))
        params[i] = [*factor[:3],layers[uri],*emission,2 if glass else int(mat['alphaMode']=='MASK')]
    np.save(folder/'background.npy',np.stack(colors))
    np.save(folder/'params.npy',params)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    bake(p.parse_args().out/'street')
