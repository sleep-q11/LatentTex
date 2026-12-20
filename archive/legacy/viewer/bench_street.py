"""Held-out 1080p street views. Alpha stores the visible test material ID + 1."""
import argparse
import json
from pathlib import Path
import subprocess
from time import perf_counter,sleep

import moderngl as gl
import numpy as np
from PIL import Image

from scripts.bistro_fit import OUT, PANEL, PBR, name
from src.utils import write_json
from viewer.dxgi import Memory
from viewer.profile import csv_out, digest
from viewer.street import CAMERAS, Street, View, read, packages
from viewer.budget import NEURAL

LABELS = ('original','bc_2048','mix_2048','open_2048')
SIZE = (1920,1080)


def neural_ids(folder,label):
    if label=='original':
        return []
    row, = [r for r in read(folder/'plans.csv') if r['label']==label]
    return [PANEL[i]+1 for i,f,_ in packages(folder/'plans'/row['name']) if f in NEURAL]


def metrics(ref,img,neural):
    ids = ref[...,3]
    valid = ids!=0
    delta = np.abs(ref[...,:3].astype(np.int16)-img[...,:3])
    energy = np.square(delta,dtype=np.float32).mean(2)
    def psnr(e):
        return float(10*np.log10(255**2/max(e.mean(dtype=np.float64),1e-12)))
    if not valid.any() or not set(np.unique(ids[valid])).issubset({i+1 for i in PANEL}):
        raise ValueError('Invalid ID mask')
    return dict(full=psnr(energy),visible=psnr(energy[valid]),pixels=int(valid.sum()),
                neural=int(np.isin(ids,neural).sum()),different_id=int((ids!=img[...,3]).sum()))


def run(folder,out):
    sources = json.loads((folder/'sources.json').read_text())['materials']
    for i in PANEL:
        for k,h in sources[name(i)]['maps'].items():
            if digest(PBR/name(i)/(k+'.png'))!=h:
                raise ValueError(i)
    ctx = gl.create_standalone_context(require=450)
    meter = Memory(ctx.info['GL_RENDERER'])
    def usage():
        ctx.finish()
        sleep(.1)
        return meter.read().usage
    before = usage()
    s = Street(ctx,folder)
    fb = ctx.simple_framebuffer(SIZE,components=4)
    fb.use()
    fb.clear()
    shared = usage()
    scenes = {k:View(s,k) for k in LABELS}
    ids = {k:neural_ids(folder,k) for k in scenes}
    out.mkdir(parents=True)
    info = dict(git=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                cameras=CAMERAS,size=SIZE,renderer=ctx.info['GL_RENDERER'],driver=ctx.info['GL_VERSION'],
                seed=2026,before=before,shared=shared,all_loaded=usage(),neural_ids=ids,
                vertices=s.vbo.size,indices=s.ibo.size,atlas_layers=s.fixed.layers,
                triangles=s.ibo.size//12,materials=len(s.ranges),
                hashes={p.name:digest(p) for p in (folder/'street').iterdir()})
    write_json(out/'run.json',info)
    rows,coverage,times = [],[],[]
    rng = np.random.default_rng(2026)
    def draw(v):
        fb.clear()
        v.draw()
    for i,cam in enumerate(CAMERAS):
        for label,v in scenes.items():
            v.cam = cam
            draw(v)
            img = np.frombuffer(fb.read(components=4),dtype=np.uint8).reshape(SIZE[1],SIZE[0],4)[::-1]
            rgb = img[...,:3]
            Image.fromarray(rgb).save(out/f'{i}_{label}.png',compress_level=1)
            if label=='original':
                ref = img
                hist = np.bincount(img[...,3].ravel(),minlength=256)
                coverage.extend(dict(view=i,material=name(j),pixels=int(hist[j+1])) for j in PANEL)
                continue
            row = metrics(ref,img,ids[label])
            rows.append(dict(view=i,label=label,**row))
            if row['different_id']>SIZE[0]*SIZE[1]*.0001:
                raise ValueError(row)
            err = np.abs(ref[...,:3].astype('i2')-rgb)
            Image.fromarray(np.minimum(err*8,255).astype('u1')).save(out/f'{i}_{label}_err.png',compress_level=1)
        if ctx.error!='GL_NO_ERROR':
            raise RuntimeError(i)
    csv_out(out/'scores.csv',rows)
    csv_out(out/'coverage.csv',coverage)
    start = perf_counter()
    while perf_counter()-start<1.5:
        for v in scenes.values():
            draw(v)
        ctx.finish()
    for i,cam in enumerate(CAMERAS):
        for v in scenes.values():
            v.cam = cam
            draw(v)
        for t in range(30):
            qs = {}
            for label in rng.permutation(LABELS):
                q = ctx.query(time=True)
                with q:
                    draw(scenes[label])
                qs[label] = q
            values = {k:q.elapsed/1e6 for k,q in qs.items()}
            if min(values.values())<=0 or max(values.values())>1000 or ctx.error!='GL_NO_ERROR':
                raise RuntimeError(values)
            times.append(dict(view=i,trial=t,order=' '.join(qs),**values))
    csv_out(out/'gpu.csv',times)
    for k,v in scenes.items():
        print(k,np.median([r[k] for r in times]),[round(r['visible'],3) for r in rows if r['label']==k])
        v.release()
    fb.release()
    s.release()
    meter.close()
    ctx.release()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    p.add_argument('--dest',type=Path)
    a = p.parse_args()
    run(a.out,a.dest or a.out/'scene')
