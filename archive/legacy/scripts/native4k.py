"""2M material preparation. Reuse the DDS mip chain and stock BC7 / BC5 profiles."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import struct
from time import perf_counter

import ispc_texcomp as bc
import numpy as np
import texture2ddecoder as decoder

from scripts.bistro_data import asset
from src.bistro import OUT, SPEC, Bistro

SLOTS = (2,3,8,19,51,115)
ROOT = OUT/'native4k'
MAPS = ('color','xy','arm')


def sizes(side):
    while side:
        yield side
        side //= 2


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def source(path):
    raw = path.read_bytes()
    h,w = struct.unpack_from('<II',raw,12)
    if (raw[:4]!=b'DDS ' or h!=w or struct.unpack_from('<I',raw,128)[0] not in (98,99)
            or struct.unpack_from('<I',raw,28)[0]!=w.bit_length()):
        raise ValueError(path)
    start = 148
    levels = []
    for n in sizes(w):
        length = max(n,4)**2
        levels.append(raw[start:start+length])
        start += length
    if len(raw)!=start:
        raise ValueError(path)
    return w,levels


def decode(raw,n,xy=False):
    fn = decoder.decode_bc5 if xy else decoder.decode_bc7
    return np.frombuffer(fn(raw,n,n),dtype='u1').reshape(n,n,4)[:,:,2::-1]


def rgba(a):
    return np.pad(a,((0,0),(0,0),(0,1)),constant_values=255)


def encode(a):
    n = max(4,len(a))
    if n>len(a):
        a = np.pad(a,((0,n-len(a)),(0,n-len(a)),(0,0)),mode='edge')
    if a.shape[-1]==2:
        raw = bc.compress_blocks_bc5(bc.RGBASurface(a.tobytes(),n,n,2*n))
    else:
        raw = bc.compress_blocks_bc7(bc.RGBASurface(rgba(a).tobytes(),n,n),
                                     bc.BC7EncSettings.from_profile('basic'))
    if len(raw)!=n*n:
        raise ValueError('Unexpected block count')
    return raw


def convert(diff,normal,spec,cfg):
    from scripts.bistro_fit import linear,convert as invert
    base,arm = np.empty_like(diff),np.empty_like(diff)
    xy = np.empty((*diff.shape[:2],2),'u1')
    def quant(a):
        return np.rint(np.clip(a,0.,1.)*255).astype('u1')
    for start in range(0,len(diff),128):
        s = slice(start,start+128)
        d,n,p = [a[s].astype('f4')/255 for a in (diff,normal,spec)]
        v = n*2-1
        v /= np.maximum(1e-7,np.sqrt((v*v).sum(2,keepdims=True)))
        xy[s] = quant(v[...,:2]*.5+.5)
        color,m = invert(linear(d)*np.array(cfg['diffuseFactor'][:3],'f4'),
                         linear(p[...,:3])*np.array(cfg['specularFactor'],'f4'))
        base[s] = quant(color)
        arm[s,...,0] = 255
        arm[s,...,1] = quant(1-p[...,3]*cfg['glossinessFactor'])
        arm[s,...,2] = quant(m)
    return base,xy,arm


def prepare(args):
    root,i = args
    start = perf_counter()
    folder = root/str(i)
    folder.mkdir(exist_ok=True)
    if any(folder.iterdir()):
        raise FileExistsError(folder)
    b = Bistro()
    cfg = b.materials[i]['extensions'][SPEC]
    files = [asset(b.maps(i)[k]) for k in ('base','normal','spec')]
    inputs = [source(p) for p in files]
    if [w for w,_ in inputs]!=[4096,4096,32 if i==2 else 4096]:
        raise ValueError(i)
    for level,n in enumerate(sizes(4096)):
        x,y = [decode(levels[level],n) for _,levels in inputs[:2]]
        w,levels = inputs[2]
        side = min(w,n)
        # Slot 2 has a constant 32-square specular map. Do not allocate a 4K BC map for it.
        raw = levels[max(0,level-(4096//w).bit_length()+1)]
        p = np.frombuffer(decoder.decode_bc7(raw,side,side),'u1').reshape(side,side,4)[:,:,[2,1,0,3]]
        if i==2 and not np.all(p==p[0,0]):
            raise ValueError('Expected constant specular map')
        maps = convert(x,y,np.broadcast_to(p[0,0] if i==2 else p,(n,n,4)),cfg)
        for k,a in zip(MAPS,maps):
            if i==2 and k=='arm' and n>w:
                continue
            (folder/f'{k}{n}.raw').write_bytes(a.tobytes())
            (folder/f'{k}{n}.bc').write_bytes(encode(a))
        if level==0:
            print('LOD 0',i,round(perf_counter()-start,1),flush=True)
    row = dict(slot=i,seconds=perf_counter()-start,inputs={p.name:digest(p) for p in files},
               outputs={p.name:digest(p) for p in sorted(folder.iterdir())})
    (folder/'source.json').write_text(json.dumps(row,indent=2))
    print('prepared',i,round(row['seconds'],2),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--slots',type=int,nargs='+',choices=SLOTS,default=SLOTS)
    a = p.parse_args()
    a.root.mkdir(parents=True,exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(prepare,[(a.root,i) for i in a.slots]))
