"""2N. Fit with official RTXNTC, then decode saved packages in a separate Vulkan process."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import time

import numpy as np
from PIL import Image

from scripts.ntc_sources import FRESH,HIGH,KEYS,PATH,PIN

SDK = Path('outputs/runs/ntc_sdk/official')
if not SDK.is_dir():
    SDK = Path(__file__).resolve().parents[3] / SDK
CLI = SDK/'bin/windows-x64/ntc-cli.exe'
OUT = Path('outputs/runs/ntc_2n_v1')
DEV = ['red_brick','wood_planks','rusty_metal_03','denim_fabric','concrete_floor_01','sand_01']
GROUPS = {'dev':DEV,'poly1k':[k for k in FRESH if k not in HIGH],
          'ambient2k':['MetalPlates013','PavingStones070','Tiles135D'],'poly4k':list(HIGH)}
RATES = {'mid':3.75,'weighted':3.75,'low':2.5,'high':5.0}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path,obj):
    with path.open('x',encoding='utf8') as f:
        json.dump(obj,f,indent=2,allow_nan=False)
        f.write('\n')


def rgb(path):
    with Image.open(path) as im:
        return np.array(im.convert('RGB'))


def source(n):
    if n in GROUPS['ambient2k']:
        d = SDK/'assets/materials'/n
        color,normal = [rgb(d/k) for k in ('Color.jpg','NormalDX.jpg')]
        normal[...,1] = 255-normal[...,1]
        arm = np.zeros_like(color)
        for c,k in enumerate(['AmbientOcclusion','Roughness','Metalness']):
            p = d/(k+'.jpg')
            if p.exists():
                arm[...,c] = rgb(p)[...,0]
        return [color,normal,arm]
    d = (PATH if n in FRESH else Path('data/processed/pbr'))/n
    paths = [d/(k+'.jpg') for k in KEYS]
    if n in FRESH:
        pin = json.loads(PIN.read_text())[n]
        if any(digest(p)!=pin[k]['sha256'] for p,k in zip(paths,KEYS)):
            raise ValueError(n)
    return list(map(rgb,paths))


def normalize(a):
    return a/np.maximum(1e-7,np.linalg.norm(a,axis=-1,keepdims=True))


def shade(x,angle):
    # Same GGX and tone curve as viewer/material.frag on a front-facing patch.
    color,xy,arm = np.split(x,[3,5],axis=-1)
    xy = xy*2-1
    normal = normalize(np.column_stack([xy,np.sqrt(np.maximum(0.,1.-(xy*xy).sum(1)))]))
    light = normalize(np.array([np.sin(angle),.62,np.cos(angle)],'f4'))
    half = normalize(light+[0.,0.,1.])
    nl,nv,nh = np.maximum(normal@light,0),np.maximum(normal[:,2],.001),np.maximum(normal@half,0)
    a2 = np.maximum(arm[:,1],.09)**4
    d = nh*nh*(a2-1)+1
    dist = a2/(np.pi*d*d)
    vis = .5/np.maximum(.0001,nl*np.sqrt(nv*nv*(1-a2)+a2)+nv*np.sqrt(nl*nl*(1-a2)+a2))
    c = np.where(color<.04045,color/12.92,((color+.055)/1.055)**2.4)
    metal = arm[:,2:]
    f0 = .04*(1-metal)+metal*c
    f = f0+(1-f0)*(1-half[2])**5
    direct = ((1-f)*c*(1-metal)/np.pi+f*(dist*vis)[:,None])*nl[:,None]*4.4
    fill = (arm[:,0]*(.22+.16*normal[:,1]))[:,None]*c+(1-nv[:,None])**3*[.14,.18,.23]
    y = np.maximum(0,(direct+fill)*2**.4)
    return (y/(1+y))**(1/2.2)


def weights(maps):
    # Diagonal finite-difference approximation of display-space J^T J.
    w = len(maps[0])
    stride = max(1,w//96)
    x = np.concatenate([a[::stride,::stride,:c].reshape(-1,c)
                        for a,c in zip(maps,(3,2,3))],axis=1).astype('f4')/255
    delta = np.eye(8,dtype='f4')*(3/255)
    values = []
    for step in delta:
        plus,minus = np.minimum(x+step,1),np.maximum(x-step,0)
        gap = (plus-minus).sum(1)
        errors = []
        for angle in (-1.25,-.52,.38,1.12):
            g = (shade(plus,angle)-shade(minus,angle))/gap[:,None]
            errors.append((g*g).mean(1))
        values.append(np.minimum(errors,np.quantile(errors,.98)).mean())
    rms = np.sqrt(np.maximum(values,1e-7))
    scale = np.clip(rms/rms.mean(),.25,3.)
    return (scale/scale.mean()).round(5).tolist()


def prepare(n,folder,maps=None):
    maps = source(n) if maps is None else maps
    if len({a.shape for a in maps})!=1:
        raise ValueError(n)
    h,w,_ = maps[0].shape
    side = max(w,h)
    folder.mkdir(parents=True)
    padded = [np.pad(a,((0,side-h),(0,side-w),(0,0)),mode='edge') for a in maps]
    scales = weights(padded)
    textures = []
    for k,a,c in zip(KEYS,padded,('RGB','RG','RGB')):
        path = folder/(k+'.png')
        Image.fromarray(a).save(path,compress_level=1)
        textures.append(dict(name=k,fileName=path.name,isSRGB=k=='Diffuse',channelSwizzle=c))
    save(folder/'plain.json',dict(textures=textures))
    # CLI validates source RGB before reducing normal to RG. Z is dropped.
    for t,loss in zip(textures,(scales[:3],scales[3:5]+[1.],scales[5:])):
        t['lossFunctionScale'] = loss
    save(folder/'weighted.json',dict(textures=textures))
    save(folder/'meta.json',dict(source=n,w=w,h=h,side=side,weights=scales,
         hashes={p.name:digest(p) for p in sorted(folder.iterdir())}))


def invoke(args,log):
    start = time.perf_counter()
    proc = subprocess.run([str(CLI),*map(str,args)],stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT,encoding='utf8',errors='replace')
    log.write_text(proc.stdout,encoding='utf8')
    if proc.returncode:
        raise RuntimeError(proc.stdout[-1000:])
    return proc.stdout,time.perf_counter()-start


def run(folder,arm,steps,rate=None):
    d = folder/arm
    rate = RATES.get(arm,RATES['mid']) if rate is None else rate
    if (d/'stats.json').exists():
        old = json.loads((d/'stats.json').read_text())
        if old['steps']!=steps or old['rate']!=rate or digest(d/'material.ntc')!=old['sha256']:
            raise ValueError(d)
        return
    d.mkdir(exist_ok=True)
    src = folder/(arm+'.json' if arm in ('weighted','fixed') else 'plain.json')
    ntc = d/'material.ntc'
    args = [src,'-c','-g','-b',rate,'-S',steps,'--randomSeed',43,
            '--stepsPerIteration',steps,'--gdeflate','none','-o',ntc]
    log,encode_s = invoke(args,d/'encode.log')
    log,decode_s = invoke([ntc,'-d','--vk','-D','--benchmark',20,'--no-dithering',
                           '-i',d/'decoded','-F','PNG'],d/'decode.log')
    if 'CoopVec [Y]' not in log or '8 channels' not in log:
        raise ValueError(log)
    ms = float(re.search(r'20 iterations: ([0-9.]+) ms',log)[1])
    stats = dict(bytes=ntc.stat().st_size,sha256=digest(ntc),steps=steps,seconds=encode_s,
                 decode_process_s=decode_s,vk_ms=ms,rate=rate,
                 decoded={p.name:digest(p) for p in sorted((d/'decoded').glob('*.png'))})
    save(d/'stats.json',stats)
    print(folder.name,arm,stats['bytes'],round(encode_s,2),ms,flush=True)


def fixed_manifest(out,folder):
    scales = np.mean([json.loads((out/'dev'/n/'meta.json').read_text())['weights']
                      for n in DEV],axis=0).round(5).tolist()
    manifest = json.loads((folder/'plain.json').read_text())
    for t,w in zip(manifest['textures'],(scales[:3],scales[3:5]+[1.],scales[5:])):
        t['lossFunctionScale'] = w
    target = folder/'fixed.json'
    if not target.exists():
        save(target,manifest)
    elif json.loads(target.read_text())!=manifest:
        raise ValueError(target)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    p.add_argument('--groups',nargs='+',choices=GROUPS,default=list(GROUPS))
    p.add_argument('--fixed',action='store_true')
    a = p.parse_args()
    if digest(CLI)!='cb2353fc7e14a42d27399c700915d4cb303a2396ac90fdc800a5fd2d5cbfdb49':
        raise ValueError('Expected official RTXNTC 0.10.1 Windows x64 release')
    for g in a.groups:
        if a.fixed and g=='dev':
            continue
        for n in GROUPS[g]:
            folder = a.out/g/n
            if not (folder/'meta.json').exists():
                prepare(n,folder)
            meta = json.loads((folder/'meta.json').read_text())
            if any(digest(folder/k)!=v for k,v in meta['hashes'].items()):
                raise ValueError(folder)
            if a.fixed:
                fixed_manifest(a.out,folder)
                run(folder,'fixed',4000*meta['side']//1024)
                continue
            for arm in RATES:
                run(folder,arm,4000*meta['side']//1024)
