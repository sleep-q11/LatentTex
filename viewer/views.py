"""2I. The preview pass must complete and freeze before the separate test pass."""
import argparse
import json
from pathlib import Path
import subprocess

import moderngl as gl
import numpy as np
import torch
import yaml

from scripts.views_data import OUT, PANEL, ROOT, DATA, names, verify
from src.allocation import CAP
from src.material import metrics, load_maps
from src.utils import write_json
from src.view_metrics import mask_for, quality
from src.view_policy import CANDIDATES, policies
from viewer.allocate import package, read
from viewer.profile import csv_out, digest
from viewer.render import Renderer
from viewer.study_bcf import attributes

VIEWS = yaml.safe_load((ROOT/'configs/views.yaml').read_text())
SHAPES = ('plane','sphere','tilt','wave')
SIDE = 512


def render(scene, view, ref=False, bc=False):
    shape,angle,zoom,u,v,key,fill,tilt = view
    return scene.image((SIDE,SIDE),model=SHAPES.index(shape),view=0 if ref else 1,
                       zoom=zoom,light=angle,pan=(u,v),lighting=(key,fill,tilt),bc=bc)


def load(ctx,root,n,method,seed,reference=False):
    folder = root/n/'adaptive' if method=='adaptive' else package(root,n,method,seed)
    bc = method not in ('qat4','bcf')
    r = Renderer(ctx,'bcf' if method=='bcf' else 'fast')
    if reference and method!='qat4':
        raise ValueError('Reference pass uses QAT4 shader')
    if bc:
        r.load_bc(folder)
    elif method=='bcf':
        r.load_bcf(folder,256)
    else:
        r.load(folder,n if reference else None)
    return r,folder,bc


def freeze_check(root):
    path = root/'preview'
    data = json.loads((path/'run.json').read_text())
    if any(digest(path/k)!=h for k,h in data['records'].items()):
        raise ValueError('Preview data changed')
    if data['views']!=VIEWS or any(digest(root/k)!=h for k,h in data['files'].items()):
        raise ValueError('Conditions or preview packages changed')


def run(root,split):
    verify()
    torch.set_num_threads(2)
    test = split=='test'
    if test:
        freeze_check(root)
    views = VIEWS[split]
    dest = root/split
    dest.mkdir(exist_ok=False)
    ctx = gl.create_standalone_context()
    rows,attr,choices,files = [],[],[],{}
    masks = [mask_for(v,SIDE) for v in views]
    for n in names(PANEL):
        s,_,_ = load(ctx,root,n,'qat4',42,True)
        refs = [render(s,v,ref=True) for v in views]
        s.release()
        target = load_maps(DATA/n,256)[0].permute(1,2,0).reshape(-1,9)
        if test:
            (dest/n).mkdir()
            for i,im in enumerate(refs):
                im.save(dest/n/f'{i}_ref.png')
        methods = (*CANDIDATES,'bc128','bc256') if test else CANDIDATES
        for m in methods:
            seeds = (43,44) if test and m in ('qat4','bcf') else ((0,) if test else (42,))
            for seed in seeds:
                r,path,bc = load(ctx,root,n,m,seed)
                size = sum(f.stat().st_size for f in path.iterdir())
                if (m!='bc256' and size>CAP) or (bc and size!=r.bc_bytes):
                    raise ValueError(f'Unexpected size {path}')
                for f in path.iterdir():
                    files[f.relative_to(root).as_posix()] = digest(f)
                attr.append(dict(material=n,method=m,seed=seed,bytes=size,
                                 **metrics(attributes(r,256,bc),target)))
                for i,v in enumerate(views):
                    img = render(r,v,bc=bc)
                    if test and seed!=44:
                        img.save(dest/n/f'{i}_{m}.png',compress_level=1)
                    rows.append(dict(material=n,split=split,method=m,seed=seed,index=i,
                                shape=v[0],bytes=size,**quality(np.asarray(refs[i]),np.asarray(img),
                                masks[i],device='cuda',perceptual=test)))
                r.release()
        if not test:
            selected = policies([r for r in rows if r['material']==n],
                                [r for r in attr if r['material']==n])
            choices.append(dict(material=n,**selected))
        if ctx.error!='GL_NO_ERROR':
            raise RuntimeError(n)
        print(n,flush=True)
    csv_out(dest/'views.csv',rows)
    csv_out(dest/'attributes.csv',attr)
    if not test:
        for pick in read(root/'picks.csv'):
            first, = [r for r in rows if r['material']==pick['material']
                      and r['method']=='adaptive' and r['index']==0]
            if not np.isclose(first['mse'],float(pick['mse']),atol=1e-12,rtol=1e-5):
                raise ValueError('BC search and preview differ')
        csv_out(dest/'choices.csv',choices)
    write_json(dest/'run.json',dict(
        git=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        gl=ctx.info['GL_VERSION'],renderer=ctx.info['GL_RENDERER'],views=VIEWS,side=SIDE,files=files,
        records={f.name:digest(f) for f in dest.glob('*.csv')},
        code={p:digest(ROOT/p) for p in ('viewer/views.py','viewer/material.frag','viewer/render.py',
                                         'src/view_metrics.py','src/view_policy.py')}))
    ctx.release()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('split',choices=tuple(VIEWS))
    p.add_argument('--root',type=Path,default=OUT)
    args = p.parse_args()
    run(args.root.resolve(),args.split)
