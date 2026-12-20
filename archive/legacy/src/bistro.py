"""Small reader for the uncompressed, single-buffer RTXGI Bistro glTF."""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'data/processed/bistro'
OUT = ROOT/'outputs/runs/bistro'
SPEC = 'KHR_materials_pbrSpecularGlossiness'


def transform(node):
    x,y,z,w = node.get('rotation',(0,0,0,1))
    m = np.eye(4)
    m[:3,:3] = np.array([
        [1-2*y*y-2*z*z,2*x*y-2*z*w,2*x*z+2*y*w],
        [2*x*y+2*z*w,1-2*x*x-2*z*z,2*y*z-2*x*w],
        [2*x*z-2*y*w,2*y*z+2*x*w,1-2*x*x-2*y*y]])*node.get('scale',[1]*3)
    m[:3,3] = node.get('translation',[0]*3)
    return m


class Bistro:
    def __init__(self):
        self.doc = json.loads((DATA/'scene.gltf').read_text())
        self.nodes = self.doc['nodes']
        self.materials = self.doc['materials']
        self.buffer = np.memmap(DATA/'mesh.bin',mode='r',dtype='u1')
        if len(self.buffer)!=self.doc['buffers'][0]['byteLength']:
            raise ValueError('Incomplete geometry')

    def accessor(self,i):
        a = self.doc['accessors'][i]
        v = self.doc['bufferViews'][a['bufferView']]
        t = {5126:'<f4',5123:'<u2',5125:'<u4'}[a['componentType']]
        n = {'VEC3':3,'VEC4':4,'SCALAR':1,'VEC2':2}[a['type']]
        if v.get('byteStride',n*np.dtype(t).itemsize)!=n*np.dtype(t).itemsize:
            raise ValueError('Unsupported stride')
        return np.frombuffer(self.buffer,t,count=n*a['count'],
               offset=v.get('byteOffset',0)+a.get('byteOffset',0)).reshape(-1,n)

    def walk(self,i=0,parent=None,ancestors=()):
        node = self.nodes[i]
        m = (np.eye(4) if parent is None else parent) @ transform(node)
        if 'mesh' in node:
            for p in self.doc['meshes'][node['mesh']]['primitives']:
                yield ancestors+(i,),m,p
        for j in node.get('children',[]):
            yield from self.walk(j,m,ancestors+(i,))

    def positions(self,m,p):
        return self.accessor(p['attributes']['POSITION'])@m[:3,:3].T+m[:3,3]

    def uri(self,entry):
        return self.doc['images'][self.doc['textures'][entry['index']]['source']]['uri']

    def maps(self,i):
        m = self.materials[i]
        spec = m.get('extensions',{}).get(SPEC,{})
        pbr = m.get('pbrMetallicRoughness',{})
        return {k:self.uri(v) for k,v in [('base',spec.get('diffuseTexture',pbr.get('baseColorTexture'))),
                ('normal',m.get('normalTexture')),('spec',spec.get('specularGlossinessTexture')),
                ('em',m.get('emissiveTexture'))] if v}
