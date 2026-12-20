"""Compare independent vs format/size-layered binding on the frozen 2H panel."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import moderngl as gl
import numpy as np
import torch

from src.utils import write_json
from viewer.allocate import ROOT, OUT, verify
from viewer.bench_wall import readback, measure, memory
from viewer.profile import csv_out, digest, SIZES
from viewer.wall import Wall, prepare, paths

DEST = OUT.parent/'layout36'
CODECS = ('adaptive','auto','hybrid','bc128')
MODES = ('single','array')
LABELS = [f'{k}_{mode}' for k in CODECS for mode in MODES]


def check_source(out):
    verify()
    archive = ROOT/'research/2h/measurements'
    for p,h in json.loads((archive/'run.json').read_text())['hashes'].items():
        if digest(out/p)!=h:
            raise ValueError(p)
    if (out/'hybrid.csv').read_text()!=(archive/'hybrid.csv').read_text():
        raise ValueError('Hybrid picks changed')


def compare(ctx,scenes):
    rows = []
    for k in CODECS:
        pair = [scenes[k+'_'+mode] for mode in MODES]
        for size,angle in [((1536,1536),a) for a in (-1.15,1.15,.45)]+[((1920,1080),.45)]:
            for s in pair:
                for batch in s.batches:
                    batch.p['lightAngle'] = angle
            left,right = [readback(ctx,s,size) for s in pair]
            diff = np.abs(left.astype(np.int16)-right)
            w,h = size
            if not np.ptp(left) or ctx.error!='GL_NO_ERROR':
                raise ValueError('Invalid render')
            tiles = diff.reshape(6,h//6,6,w//6,3).transpose(0,2,1,3,4).reshape(36,-1)
            for i,t in enumerate(tiles):
                rows.append(dict(codec=k,width=w,height=h,light=angle,tile=i,
                                 max_error=t.max(),changed_channels=np.count_nonzero(t)))
    return rows


def bench(out,dest):
    check_source(out)
    dest.mkdir(parents=True,exist_ok=False)
    ctx = gl.create_standalone_context(require=450)
    scenes,resources,buckets = {},[],[]
    for k in CODECS:
        groups = prepare(out,k)
        disk = sum(f.stat().st_size for _,_,p in paths(out,k) for f in p.iterdir())
        for mode in MODES:
            label = k+'_'+mode
            scene = Wall(ctx,groups,layered=mode=='array')
            scenes[label] = scene
            for family,b in zip(scene.families,scene.batches):
                for fmt,width,count,nbytes in b.buckets:
                    buckets.append(dict(label=label,family=family,fmt=hex(fmt),width=width,
                                        layers=count if fmt else 3*count,bytes=nbytes))
            maps = [r for r in buckets if r['label']==label]
            resources.append(dict(label=label,objects=len(maps),disk=disk,texture=sum(r['bytes'] for r in maps),
                                  table=sum(b.table.size for b in scene.batches),payload=scene.bytes))
    csv_out(dest/'resources.csv',resources)
    csv_out(dest/'buckets.csv',buckets)
    rows = compare(ctx,scenes)
    csv_out(dest/'validation.csv',rows)
    if any(r['max_error'] for r in rows):
        raise ValueError('Layout changed shading, see validation.csv')
    print('Exact tiles',len(rows),flush=True)
    raw = []
    for size in SIZES:
        raw.extend(measure(ctx,scenes,size))
    csv_out(dest/'gpu.csv',raw)
    write_json(dest/'run.json',dict(git=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
               renderer=ctx.info['GL_RENDERER'],driver=ctx.info['GL_VERSION'],
               limit=ctx.info['GL_MAX_ARRAY_TEXTURE_LAYERS'],time_seed=2026,seed=43,
               warm_s=1.5,rounds=60,repeats=4,source=digest(out/'run.json'),
               scripts={p:digest(ROOT/'viewer'/p) for p in
                        ('bench_layout.py','bench_wall.py','wall.py','material.frag','dxgi.py')}))
    for s in scenes.values():
        s.release()
    ctx.release()


def collect(out,dest):
    for trial,order in enumerate([LABELS,LABELS[::-1]]):
        for index,label in enumerate(order):
            target = dest/f'mem_{trial}_{label}.csv'
            if target.exists():
                raise FileExistsError(target)
            raw = subprocess.check_output([sys.executable,'-m','viewer.bench_layout','--source',str(out),
                                           '--memory',label],text=True,cwd=ROOT)
            rows = [dict(trial=trial,position=index,**r) for r in json.loads(raw)]
            csv_out(target,rows)
            print(trial,label,(rows[-1]['usage']-rows[1]['usage'])/32/2**20,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--source',type=Path,default=OUT)
    p.add_argument('--out',type=Path,default=DEST)
    p.add_argument('--memory',choices=LABELS)
    args = p.parse_args()
    torch.set_num_threads(2)
    if args.memory:
        k,mode = args.memory.split('_')
        memory(args.source,args.memory,prepare(args.source,k),layered=mode=='array')
    else:
        bench(args.source,args.out)
        collect(args.source.resolve(),args.out)
