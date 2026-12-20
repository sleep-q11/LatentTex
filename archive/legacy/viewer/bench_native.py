"""Paired GPU draws, native 4K visibility masks and isolated process residency."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image
import torch

from scripts.native4k import ROOT,SLOTS,digest
from src.utils import write_json
from src.view_metrics import quality
from viewer.bench_film import setup,draw,SHOTS,SEED,SIZE
from viewer.native import NativeView,LABELS
from viewer.profile import csv_out


def memory(root,label):
    ctx,meter,usage,street,film,fb,row = setup()
    v = NativeView(street,label,root)
    row.update(label=label,payload=v.bytes,loaded=usage())
    for i in range(len(SHOTS)):
        draw(v,film,fb,i)
    row.update(rendered=usage())
    if ctx.error!='GL_NO_ERROR':
        raise RuntimeError('GL error')
    print(json.dumps(row))
    meter.close()


def isolated(root,dest):
    rows = []
    for trial,order in enumerate([LABELS[1:],LABELS[:0:-1]]):
        for k in order:
            cmd = [sys.executable,'-m','viewer.bench_native','--root',str(root),'--resident',k]
            row = dict(trial=trial,**json.loads(subprocess.check_output(cmd)))
            print(row,flush=True)
            rows.append(row)
    csv_out(dest/'memory.csv',rows)


def inputs(root):
    sources = {}
    for i in SLOTS:
        folder = root/str(i)
        row = json.loads((folder/'source.json').read_text())
        for file,h in row['outputs'].items():
            if digest(folder/file)!=h:
                raise ValueError(file)
        if i!=2:
            for model in ('neural','head'):
                stats = json.loads((folder/model/'training.json').read_text())
                for file,h in stats['hashes'].items():
                    if digest(folder/model/file)!=h:
                        raise ValueError(file)
                row[model] = stats
        sources[i] = row
    return sources


def measure(root,dest):
    sources = inputs(root)
    dest.mkdir(parents=True)
    ctx,meter,usage,street,film,fb,counts = setup()
    views = {k:NativeView(street,k,root) for k in LABELS}
    info = dict(git=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                sources=sources,shots=SHOTS,seed=SEED,size=SIZE,renderer=ctx.info['GL_RENDERER'],
                driver=ctx.info['GL_VERSION'],torch=str(torch.__version__),cuda=torch.version.cuda,
                payload={k:v.bytes for k,v in views.items()})
    write_json(dest/'run.json',info)
    meter.close()
    times,coverage,rows = [],[],[]
    rng = np.random.default_rng(SEED)
    for i in range(len(SHOTS)):
        for v in views.values():
            draw(v,film,fb,i)
        ctx.finish()
        for trial in range(15):
            qs = {}
            for k in rng.permutation(LABELS):
                qs[k] = ctx.query(time=True)
                with qs[k]:
                    draw(views[k],film,fb,i)
            ms = {k:q.elapsed/1e6 for k,q in qs.items()}
            if ctx.error!='GL_NO_ERROR' or min(ms.values())<=0 or max(ms.values())>=1000:
                raise RuntimeError(ms)
            times.append(dict(view=i,trial=trial,order=' '.join(qs),**ms))
        print('timed',i,flush=True)
    csv_out(dest/'gpu.csv',times)
    for i in range(len(SHOTS)):
        for k,v in views.items():
            draw(v,film,fb,i)
            img = np.frombuffer(fb.read(components=4),dtype='u1').reshape(SIZE[1],SIZE[0],4)[::-1]
            rgb = img[...,:3]
            Image.fromarray(rgb).save(dest/f'{i}_{k}.png',compress_level=2)
            if k=='ref':
                ref = img
                ids = ref[...,3]
                valid = np.isin(ids,np.add(SLOTS,1))
                neural = valid & (ids!=3)
                coverage.append(dict(view=i,**{str(s):int((ids==s+1).sum()) for s in SLOTS}))
                continue
            diff = int((ids!=img[...,3]).sum())
            if diff>SIZE[0]*SIZE[1]*.0001 or ctx.error!='GL_NO_ERROR':
                raise RuntimeError((i,k,diff))
            score = quality(ref[...,:3],rgb,valid,device='cuda')
            sub = quality(ref[...,:3],rgb,neural,perceptual=False)
            rows.append(dict(view=i,label=k,**score,neural_db=sub['psnr'],id_diff=diff,
                             ms=float(np.median([t[k] for t in times if t['view']==i]))))
        print('scored',i,[(r['label'],round(r['psnr'],3)) for r in rows[-5:]],flush=True)
    csv_out(dest/'scores.csv',rows)
    csv_out(dest/'coverage.csv',coverage)
    for v in views.values():
        v.release()
    film.release()
    street.release()
    ctx.release()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--dest',type=Path,default=ROOT/'scene')
    p.add_argument('--resident',choices=LABELS)
    p.add_argument('--isolated',action='store_true')
    args = p.parse_args()
    if args.resident:
        memory(args.root,args.resident)
    elif args.isolated:
        isolated(args.root,args.dest)
    else:
        measure(args.root,args.dest)
