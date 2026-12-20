"""Capture once per plan, time paired draws, and score the same displayed pixels."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from time import sleep

import moderngl as gl
import numpy as np
from PIL import Image

from src.utils import write_json
from src.view_metrics import quality
from viewer.bench_street import SIZE, metrics, neural_ids
from viewer.dxgi import Memory
from viewer.film import Film, SHOTS
from viewer.profile import csv_out, digest
from viewer.street import OUT, PANEL, PBR, Street, View, name, read

PLANS = [f'{k}_{cap}' for cap in (1792,2048,2304) for k in ('bc','mix','open')]
PAIR = ('bc_2048','mix_1792')
SEED = 2026


def setup():
    ctx = gl.create_standalone_context(require=450)
    meter = Memory(ctx.info['GL_RENDERER'])
    def usage():
        ctx.finish()
        sleep(.15)
        return meter.read().usage
    before = usage()
    street = Street(ctx,OUT,film=True)
    film = Film(ctx,SIZE)
    fb = ctx.framebuffer(ctx.texture(SIZE,4))
    fb.use()
    fb.clear()
    film.hdr.build_mipmaps(0,7)
    return ctx,meter,usage,street,film,fb,dict(before=before,shared=usage())


def draw(v,film,fb,index):
    v.cam = SHOTS[index]
    film.night = index%2==0
    film.draw(v,fb)


def resident(label):
    ctx,meter,usage,street,film,fb,counts = setup()
    v = View(street,label)
    counts['loaded'] = usage()
    for i in range(len(SHOTS)):
        draw(v,film,fb,i)
    counts['rendered'] = usage()
    if ctx.error!='GL_NO_ERROR':
        raise RuntimeError(label)
    print(json.dumps(counts))
    meter.close()


def extremes(delta,side=120):
    """Centers of extrema of BC minus selected RGB MSE on disjoint tiles."""
    h,w = delta.shape
    grid = delta.reshape(h//side,side,w//side,side).mean(axis=(1,3))
    def center(i):
        y,x = np.unravel_index(i,grid.shape)
        return [int(x*side+side//2),int(y*side+side//2),float(grid[y,x])]
    return [center(grid.argmax()),center(grid.argmin())]


def run(dest):
    dest.mkdir(parents=True)
    sources = json.loads((OUT/'sources.json').read_text())['materials']
    for i in PANEL:
        for k,h in sources[name(i)]['maps'].items():
            if digest(PBR/name(i)/(k+'.png'))!=h:
                raise ValueError(i)
    plans = [r for r in read(OUT/'plans.csv') if r['label'] in PLANS]
    if plans!=[r for r in read(Path('research/2l/measurements/plans.csv')) if r['label'] in PLANS]:
        raise ValueError('Mismatch with 2L memory measurements')
    ctx,meter,usage,street,film,fb,counts = setup()
    views = {k:View(street,k) for k in ['original',*PLANS]}
    ids = {k:neural_ids(OUT,k) for k in views}
    data = dict(git=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                shots=SHOTS,size=SIZE,seed=SEED,renderer=ctx.info['GL_RENDERER'],
                driver=ctx.info['GL_VERSION'],counts=counts,plans=plans,ids=ids,
                hashes={p.name:digest(p) for p in [*list((OUT/'street').iterdir()),
                        OUT/'plans.csv',OUT/'freeze.json',OUT/'sources.json']})
    times,rows,regions = [],[],{}
    rng = np.random.default_rng(SEED)
    for i in range(len(SHOTS)):
        for v in views.values():
            draw(v,film,fb,i)
        ctx.finish()
        for trial in range(15):
            qs = {}
            for label in rng.permutation(list(views)):
                q = ctx.query(time=True)
                with q:
                    draw(views[label],film,fb,i)
                qs[label] = q
            values = {k:q.elapsed/1e6 for k,q in qs.items()}
            if min(values.values())<=0 or max(values.values())>1000 or ctx.error!='GL_NO_ERROR':
                raise RuntimeError(values)
            times.append(dict(view=i,trial=trial,order=' '.join(qs),**values))
        print('timed',i,flush=True)
    csv_out(dest/'gpu.csv',times)
    counts['all_rendered'] = usage()
    write_json(dest/'run.json',data)
    meter.close()
    for i in range(len(SHOTS)):
        errors = {}
        for k,v in views.items():
            draw(v,film,fb,i)
            buf = fb.read(components=4)
            img = np.frombuffer(buf,dtype='u1').reshape(SIZE[1],SIZE[0],4)[::-1]
            rgb = img[...,:3]
            Image.fromarray(rgb).save(dest/f'{i}_{k}.png',compress_level=2)
            if k=='original':
                ref = img
                continue
            row = metrics(ref,img,ids[k])
            # Same tolerance as 2L for coplanar ties across material draw batches.
            if row['different_id']>SIZE[0]*SIZE[1]*.0001 or ctx.error!='GL_NO_ERROR':
                raise RuntimeError(row)
            scores = quality(ref[...,:3],rgb,ref[...,3]>0,device='cuda')
            if abs(scores['psnr']-row['visible'])>.001:
                raise ValueError(scores)
            rows.append(dict(view=i,label=k,**row,ssim=scores['ssim'],flip=scores['flip'],
                             ms=float(np.median([t[k] for t in times if t['view']==i]))))
            errors[k] = np.square(rgb.astype('f4')-ref[...,:3]).mean(2)
        for b in PLANS[::3]:
            for k in PLANS:
                if not k.startswith('bc'):
                    regions[f'{i}_{b}_{k}'] = extremes(errors[b]-errors[k])
        print('scored',i,flush=True)
    csv_out(dest/'scores.csv',rows)
    write_json(dest/'regions.json',regions)
    for k in PLANS:
        print(k,*[round(np.mean([r[m] for r in rows if r['label']==k]),6)
                  for m in ('visible','ssim','flip','ms')],flush=True)
    for v in views.values():
        v.release()
    film.release()
    street.release()
    ctx.release()


def isolated(dest):
    rows = []
    for t in range(2):
        for label in PAIR[::1 if t==0 else -1]:
            raw = subprocess.check_output([sys.executable,'-m','viewer.bench_film','--resident',label])
            rows.append(dict(trial=t,label=label,**json.loads(raw)))
            print(rows[-1],flush=True)
    csv_out(dest/'resident.csv',rows)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--dest',type=Path,default=OUT/'film')
    p.add_argument('--resident',choices=PLANS)
    p.add_argument('--isolated',action='store_true')
    a = p.parse_args()
    if a.resident:
        resident(a.resident)
    elif a.isolated:
        isolated(a.dest)
    else:
        run(a.dest)
