"""Export one fixed package per material and time offline policies with 2H's 6x6 wall."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

import moderngl as gl
import numpy as np
import torch

from scripts.views_data import OUT,PANEL,names
from src.utils import write_json
from viewer.allocate import package, read
from viewer.bench_wall import measure, memory, readback
from viewer.profile import csv_out, digest
from viewer.render import Renderer
from viewer.views import freeze_check
from viewer.wall import Wall, prepare_packages

LABELS = ('adaptive','qat4','bcf','view1','view8','cost1','cost8')


def export(root, dest):
    freeze_check(root)
    selection = read(root/'preview/choices.csv')
    hashes = json.loads((root/'test/run.json').read_text())['files']
    if [r['material'] for r in selection]!=names(PANEL):
        raise ValueError('Unexpected package order')
    for policy in LABELS:
        for r in selection:
            name = r['material']
            method = r.get(policy,policy)
            source = root/name/'adaptive' if method=='adaptive' else package(root,name,method,43)
            if any(digest(f)!=hashes[f.relative_to(root).as_posix()] for f in source.iterdir()):
                raise ValueError('Changed package')
            shutil.copytree(source,dest/policy/name/method)


def packages(dest,policy):
    for i,n in enumerate(names(PANEL)*3):
        path, = (dest/policy/n).iterdir()
        family = {'adaptive':'bc','qat4':'qat4','bcf':'bcf'}[path.name]
        yield i,family,path


def bench(root):
    folder = root/'deployment'
    export(root,folder)
    ctx = gl.create_standalone_context(require=450)
    scenes = {k:Wall(ctx,prepare_packages(packages(folder,k))) for k in LABELS}
    tile_rows = []
    for k,scene in scenes.items():
        img = readback(ctx,scene,(1536,1536))
        for i,family,path in packages(folder,k):
            r = Renderer(ctx,'bcf' if family=='bcf' else 'fast')
            if family=='bc':
                r.load_bc(path)
            elif family=='bcf':
                r.load_bcf(path,256)
            else:
                r.load(path)
            expected = np.asarray(r.image((256,256),model=0,view=1,zoom=1.,light=.45,bc=family=='bc'))
            y,x = divmod(i,6)
            actual = img[y*256:(y+1)*256,x*256:(x+1)*256]
            err = int(np.abs(actual.astype(int)-expected).max())
            if err>1:
                raise ValueError((k,i,err))
            tile_rows.append(dict(policy=k,slot=i,max_error=err))
            r.release()
    csv_out(folder/'check.csv',tile_rows)
    raw = measure(ctx,scenes,(1920,1080))
    csv_out(folder/'gpu.csv',raw)
    write_json(folder/'run.json',dict(git=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
               gpu=ctx.info['GL_RENDERER'],driver=ctx.info['GL_VERSION'],resolution=[1920,1080],seed=43,
               repeat_panel=3,bytes={k:s.bytes for k,s in scenes.items()}))
    for scene in scenes.values():
        scene.release()
    ctx.release()


def collect(root):
    folder = root/'deployment'
    rows = []
    for k in LABELS:
        raw = subprocess.check_output([sys.executable,'-m','viewer.bench_views','--root',str(root),
                                       '--memory',k],text=True)
        rows.extend(json.loads(raw))
        print(k,flush=True)
    csv_out(folder/'memory.csv',rows)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=OUT)
    p.add_argument('--memory',choices=LABELS)
    p.add_argument('--collect',action='store_true')
    args = p.parse_args()
    torch.set_num_threads(2)
    if args.memory:
        memory(args.root,args.memory,prepare_packages(packages(args.root/'deployment',args.memory)))
    elif args.collect:
        collect(args.root)
    else:
        bench(args.root)
