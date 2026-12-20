"""2K offline candidate generation. Never read evaluation scores to make a choice."""
import argparse
from itertools import product
import json
from math import ceil, isqrt
from pathlib import Path
import shutil
import subprocess
from time import perf_counter

import moderngl as gl
import numpy as np
import torch
import yaml

from src.allocation import CAP
from src.bcn import MAPS, encode
from src.material import load_maps
from src.utils import write_json
from src.view_metrics import mask_for
from viewer.allocate import DATA, OUT, ROOT, assets, package, read
from viewer.bench_layout import DEST as LAYOUT, check_source
from viewer.profile import csv_out, digest
from viewer.render import Renderer
from viewer.views import VIEWS, SIDE, render

DEST = OUT.parent/'budget36'
H = ROOT/'research/2h/measurements'
J = ROOT/'research/2j/measurements'
SIDES = (32,64,96,128,160,192,216)
PREVIEW = VIEWS['preview'][:4]
TEST = yaml.safe_load((ROOT/'configs/budget_views.yaml').read_text())['test']
NEURAL = ('qat4','bcf')


def metadata(ctx):
    return dict(git=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                renderer=ctx.info['GL_RENDERER'],driver=ctx.info['GL_VERSION'],seed=43,
                preview=PREVIEW,test=TEST,side=SIDE,
                shader=digest(ROOT/'viewer/material.frag'))


def costs():
    bc = {(r['format'],int(r['width'])):int(float(r['per_map'])) for r in read(J/'calibrate.csv')}
    history = read(H/'wall/memory.csv')
    neural = {}
    for k in NEURAL:
        samples = []
        for t in ('0','1'):
            u = {int(r['copies']):int(r['usage']) for r in history if r['method']==k and r['trial']==t}
            samples.append((u[33]-u[1])/32/36/1024)
        neural[k] = ceil(np.mean(samples))
    return bc,neural


def inputs():
    check_source(OUT)
    for file,h in json.loads((J/'choice_run.json').read_text())['hashes'].items():
        if digest(LAYOUT/file)!=h:
            raise ValueError(file)


def pool(folder,root,n,*,extra=None):
    # Each BC width is compressed once. Reuse the three maps in every triplet.
    target = folder/'pool'/n
    cache = folder/'cache'/n
    if extra is None:
        tex = load_maps(DATA/n,256)
        for w in SIDES:
            if w==128:
                shutil.copytree(package(root,n,'bc128'),cache/str(w))
            else:
                encode(tex,w,cache/str(w))
        extra = (OUT/n/'adaptive',LAYOUT/'selected'/n)
    options = {dims:[cache/str(w)/k for w,k in zip(dims,MAPS)]
               for dims in product(SIDES,repeat=3) if 32768<=sum(w*w for w in dims)<=CAP}
    if len(options)!=70:
        raise ValueError('Unexpected grid')
    for path in extra:
        parts = [path/k for k in MAPS]
        dims = tuple(isqrt(f.stat().st_size) for f in parts)
        if dims in options and any(digest(a)!=digest(b) for a,b in zip(parts,options[dims])):
            raise ValueError('Conflicting BC payloads')
        options[dims] = parts
    for dims,parts in sorted(options.items()):
        path = target/('x'.join(map(str,dims)))
        path.mkdir(parents=True)
        for src in parts:
            shutil.copyfile(src,path/src.name)
        yield path,dims
    for k in NEURAL:
        path = target/k
        shutil.copytree(package(root,n,k),path)
        yield path,None


def scene(ctx,path,reference=None):
    k = path.name
    r = Renderer(ctx,'bcf' if k=='bcf' else 'fast')
    if k=='qat4':
        r.load(path,reference)
    elif k=='bcf':
        r.load_bcf(path,256)
    else:
        r.load_bc(path)
    return r


def preview(folder,*,panel=None,prepare=None):
    if panel is None:
        inputs()
        folder.mkdir(parents=True,exist_ok=False)
        panel = list(assets())
    torch.set_num_threads(2)
    ctx = gl.create_standalone_context(require=450)
    masks = [mask_for(v,SIDE) for v in PREVIEW]
    bc,neural = costs()
    saved = {r['material']:float(r['mse']) for r in read(J/'choice.csv')}
    rows,files = [],{}
    start = perf_counter()
    for _,root,n,auto in panel:
        r = scene(ctx,package(root,n,'qat4'),n)
        refs = [np.asarray(render(r,v,ref=True),dtype=np.int16) for v in PREVIEW]
        extra = None
        local = LAYOUT/'selected'/n
        if prepare is not None:
            extra,saved[n] = prepare(folder,r,n,refs[0],bc)
            local = extra[-1]
        selected = 'x'.join(str(isqrt((local/k).stat().st_size)) for k in MAPS)
        for path,dims in pool(folder,root,n,extra=extra):
            key = path.name
            size = sum(f.stat().st_size for f in path.iterdir())
            if not 32768<=size<=CAP:
                raise ValueError(path)
            for f in sorted(path.iterdir()):
                files[f.relative_to(folder).as_posix()] = digest(f)
            if dims:
                s = r
                s.load_bc(path)
                if s.bc_bytes!=size:
                    raise ValueError(path)
                cost = ceil(sum(bc[k,w] for k,w in zip(('bc7','bc5','bc7'),dims))/1024)
            else:
                s = scene(ctx,path)
                cost = neural[key]
            scores = {}
            for i,v in enumerate(PREVIEW):
                d = refs[i]-np.asarray(render(s,v,bc=bool(dims)))
                mse = np.square(d,dtype=np.int32).mean(axis=2)[masks[i]].mean()/255**2
                if not 0<mse<1 or (key==selected and i==0 and abs(mse-saved[n])>1e-10):
                    raise ValueError((n,key,i,mse))
                scores['p'+str(i)] = -10*np.log10(mse)
            rows.append(dict(material=n,key=key,kib=cost,bytes=size,auto=int(key==auto),
                             j=int(key==selected),**scores))
            if not dims:
                s.release()
        if auto is None:
            best = max(rows[-2:],key=lambda x:x['p0'])
            assert best['key'] in NEURAL
            best['auto'] = 1
        r.release()
        if ctx.error!='GL_NO_ERROR':
            raise RuntimeError(n)
        print(n,len(rows),round(perf_counter()-start,2),flush=True)
    csv_out(folder/'preview.csv',rows)
    write_json(folder/'preview.json',dict(**metadata(ctx),elapsed=perf_counter()-start,
               files=files,neural_kib=neural,sha=digest(folder/'preview.csv')))
    ctx.release()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=DEST)
    preview(p.parse_args().out.resolve())
