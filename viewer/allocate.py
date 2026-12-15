"""Fit the BCn resolution triplet from one preview, then render unseen views."""
import argparse
import csv
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import moderngl as gl
import numpy as np
import torch

from scripts.cohort_data import DATA, ROOT, audit, names
from scripts.fit_cohort import DEFAULT as DEV
from scripts.holdout import DEFAULT as TEST, PANEL, PIN
from src.allocation import CAP, SIDES, candidates, save_selected, select, widths
from src.bcn import MAPS, encode
from src.material import load_maps
from src.utils import write_json
from viewer.cohort import LIGHTS
from viewer.orbit_check import VIEWS
from viewer.profile import csv_out, digest
from viewer.render import Renderer

OUT = ROOT/'outputs/runs/allocation36'
PANELS = [('2f',DEV,names()),('2g',TEST,names(PANEL))]
PREVIEW = -.45


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def assets():
    for tag,root,items in PANELS:
        folder = ROOT/'research'/tag/'measurements'
        choices = {r['material']:r['choice'] for r in read(folder/'diagnostics.csv')}
        for n in items:
            yield tag,root,n,choices[n]


def package(root,n,method,seed=43):
    if method=='qat4':
        return root/'qat'/str(seed)/n/'qat4'
    if method=='bcf':
        return root/'bcf'/str(seed)/n
    if method not in ('bc128','bc256'):
        raise ValueError(method)
    return root/'qat/bc'/n/method[2:]


def verify():
    audit()
    audit(PANEL,PIN)
    for tag,root,_ in PANELS:
        hashes = json.loads((ROOT/'research'/tag/'measurements/inputs.json').read_text())
        for file,expected in hashes.items():
            if digest(root/file)!=expected:
                raise ValueError('Changed 2F/2G package '+file)


def render(scene, shape, angle, u=0., v=0., ref=False):
    sphere = shape=='sphere'
    img = scene.image((512,512), model=int(sphere), view=0 if ref else 1,
                      light=angle, pan=(u,v), zoom=.9 if sphere else 1., bc=not ref)
    return np.asarray(img,dtype=np.int16)


def error(x, y, mask=None):
    diff = x-y
    if mask is not None:
        diff = diff[mask]
    return float(np.square(diff,dtype=np.int32).mean() / 255**2)


def search(scene, tex, ref, n, folder):
    start = perf_counter()
    with TemporaryDirectory(dir=folder) as tmp:
        cache = {}
        for w in SIDES:
            part = Path(tmp)/str(w)
            encode(tex,w,part)
            for k in MAPS:
                cache[w,k] = (part/k).read_bytes()
    enc = perf_counter()-start
    rows = []
    for dims in candidates():
        parts = [cache[w,k] for w,k in zip(dims,MAPS)]
        size = sum(map(len,parts))
        scene.upload_bc(parts,dims)
        if size!=scene.bc_bytes:
            raise ValueError('GPU upload differs')
        mse = error(render(scene,'plane',PREVIEW), ref)
        rows.append(dict(material=n,color=dims[0],xy=dims[1],arm=dims[2],bytes=size,mse=mse))
    return rows,cache,enc,perf_counter()-start


def run(out):
    verify()
    torch.set_num_threads(2)
    out.mkdir(parents=True,exist_ok=False)
    ctx = gl.create_standalone_context()
    scene = Renderer(ctx,'fast')
    scores, summary, hashes = [], [], {}
    axis = ((np.arange(512)+.5)/512-.5)*2/.90
    inside = axis[:,None]**2+axis[None,:]**2<1
    views = [('plane',a,0.,0.) for a in LIGHTS]+[('sphere',*v) for v in VIEWS]
    for tag,root,n,choice in assets():
        folder = out/n
        folder.mkdir()
        scene.load(package(root,n,'qat4'),n)
        refs = {v:render(scene,*v,ref=True) for v in views}
        preview = refs['plane',PREVIEW,0.,0.]
        rows,cache,enc,total = search(scene,load_maps(DATA/n,256),preview,n,folder)
        csv_out(folder/'search.csv',rows)
        cap = sum(p.stat().st_size for p in package(root,n,choice).iterdir())
        for label,budget in [('adaptive',CAP),('matched',cap)]:
            best = select(rows,budget)
            save_selected(cache,best,folder/label)
            summary.append(dict(panel=tag,method=label,auto=choice,cap=budget,
                                encode_s=enc,search_total_s=total,**best))
        if any(cache[128,k]!=(package(root,n,'bc128')/k).read_bytes() for k in MAPS):
            raise ValueError('BC128 baseline changed')
        for method in ('bc128','bc256','adaptive','matched'):
            path = folder/method if method in ('adaptive','matched') else package(root,n,method)
            scene.load_bc(path)
            if method in ('adaptive','matched'):
                for k in MAPS:
                    hashes[f'{n}/{method}/{k}'] = digest(path/k)
            for v,ref in refs.items():
                shape,a,u,t = v
                mse = error(render(scene,*v),ref,inside if shape=='sphere' else None)
                if not 0<mse<=1:
                    raise ValueError('Invalid render')
                scores.append(dict(material=n,method=method,shape=shape,angle=a,u=u,v=t,
                                   bytes=scene.bc_bytes,mse=mse,psnr=-10*np.log10(mse)))
        if ctx.error!='GL_NO_ERROR':
            raise RuntimeError(n)
        print(n,widths(summary[-2]),round(total,2),flush=True)
    csv_out(out/'picks.csv',summary)
    csv_out(out/'renders.csv',scores)
    write_json(out/'run.json',dict(git=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
               gpu=ctx.info['GL_RENDERER'],driver=ctx.info['GL_VERSION'],hashes=hashes,
               searches={n:digest(out/n/'search.csv') for _,_,n,_ in assets()}))
    scene.release()
    ctx.release()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    run(p.parse_args().out)
