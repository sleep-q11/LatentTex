"""Prepare 256px lossless maps, independent fits and cached hardware candidates."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import subprocess
import sys

import numpy as np
from PIL import Image
import yaml

from scripts.bistro_data import PANEL, asset
from src.bistro import DATA, OUT, ROOT, SPEC, Bistro

PBR = ROOT/'data/processed/pbr'


def name(i):
    return f'bistro_{i:03d}'


def linear(x):
    return np.where(x<.04045,x/12.92,((x+.055)/1.055)**2.4)


def srgb(x):
    x = np.clip(x,0,1)
    return np.where(x<.0031308,x*12.92,1.055*x**(1/2.4)-.055)


def convert(diff,spec):
    # Approximate specular-glossiness inversion using the Khronos quadratic.
    def brightness(x):
        return np.sqrt((x*x) @ np.array([.299,.587,.114]))
    d = .04
    strength = 1-spec.max(-1)
    b = brightness(diff)*strength/(1-d)+brightness(spec)-2*d
    c = d-brightness(spec)
    m = np.where(c>0,0,np.clip((-b+np.sqrt(np.maximum(0,b*b-4*d*c)))/(2*d),0,1))
    base_d = diff*(strength/(1-d)/np.maximum(1-m,1e-6))[...,None]
    base_s = (spec-d*(1-m[...,None]))/np.maximum(m[...,None],1e-6)
    return srgb(base_d*(1-m[...,None]**2)+base_s*m[...,None]**2),m


def prepare():
    from viewer.profile import digest
    b = Bistro()
    records = {}
    used = set()
    for i in PANEL:
        maps = b.maps(i)
        if maps['base'] in used or b.materials[i]['alphaMode']!='OPAQUE':
            raise ValueError(i)
        used.add(maps['base'])
        cfg = b.materials[i]['extensions'][SPEC]
        def load(k):
            with Image.open(asset(maps[k])) as im:
                return np.asarray(im.convert('RGBA').resize((256,256),Image.Resampling.LANCZOS))/255
        base = linear(load('base')[...,:3])*cfg['diffuseFactor'][:3]
        normal = load('normal')[...,:3]*2-1
        normal /= np.maximum(1e-7,np.linalg.norm(normal,axis=-1,keepdims=True))
        block = load('spec') if 'spec' in maps else np.ones((256,256,4))
        spec = linear(block[...,:3])*cfg['specularFactor']
        color,metal = convert(base,spec)
        arm = np.stack([np.ones_like(metal),1-block[...,3]*cfg['glossinessFactor'],metal],axis=-1)
        folder = PBR/name(i)
        folder.mkdir(exist_ok=True)
        record = {}
        for k,t in [('Diffuse',color),('nor_gl',normal*.5+.5),('arm',arm)]:
            img = Image.fromarray(np.rint(t.clip(0,1)*255).astype('u1'))
            p = folder/(k+'.png')
            if p.exists():
                if not np.array_equal(np.asarray(img),np.asarray(Image.open(p))):
                    raise ValueError('Existing map differs '+str(p))
            else:
                img.save(p)
            record[k] = digest(p)
        records[name(i)] = dict(index=i,source=maps['base'],maps=record)
    return dict(materials=records,geometry=digest(DATA/'mesh.bin'),scene=digest(DATA/'scene.gltf'),
                dds={p.relative_to(DATA).as_posix():digest(p) for p in sorted((DATA/'dds').rglob('*.dds'))})


def blocks(args):
    from src.material import load_maps
    from src.allocation import SIDES
    from src.bcn import encode
    import torch
    torch.set_num_threads(1)
    folder,n = args
    tex = load_maps(PBR/n,256)
    for side in SIDES:
        encode(tex,side,folder/'cache'/n/str(side))
    return n


def run(folder):
    folder.mkdir(parents=True)
    source = prepare()
    names = list(source['materials'])
    (folder/'sources.json').write_text(json.dumps(source,indent=2))
    print('Prepared',len(names),flush=True)
    with ProcessPoolExecutor(3) as pool:
        jobs = [pool.submit(blocks,(folder,n)) for n in names]
        for mode in ('qat','bcf'):
            cfg = yaml.safe_load((ROOT/f'configs/{mode}.yaml').read_text())
            cfg.update(seeds=[43],materials=names,run_dir=str((folder/mode).relative_to(ROOT)))
            p = folder/f'{mode}.yaml'
            p.write_text(yaml.safe_dump(cfg,sort_keys=False))
            extra = ['--control',str(folder/'qat')] if mode=='bcf' else []
            subprocess.run([sys.executable,'-m','scripts.fit_'+mode,'--config',str(p),*extra],
                           cwd=ROOT,check=True)
        for job in jobs:
            print(job.result(),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=OUT)
    run(parser.parse_args().out.resolve())
