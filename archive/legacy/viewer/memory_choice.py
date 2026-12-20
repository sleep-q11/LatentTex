"""Choose BCn dimensions from 2H previews and local DXGI calibration only."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import moderngl as gl
import numpy as np
import torch

from src.allocation import select_for_memory, widths, candidates
from src.bcn import encode, MAPS
from src.material import load_maps
from src.utils import write_json
from viewer.allocate import OUT, ROOT, DATA, read, assets, render, package, error, PREVIEW, LIGHTS, VIEWS
from viewer.bench_layout import DEST, check_source
from viewer.bench_wall import memory, measure
from viewer.profile import digest, csv_out
from viewer.render import Renderer
from viewer.wall import Wall, prepare, prepare_packages

ARCHIVE = ROOT/'research/2h/measurements'


def choices(folder):
    costs = {(r['format'],int(r['width'])):float(r['per_map']) for r in read(folder/'calibrate.csv')}
    hashes = json.loads((ARCHIVE/'run.json').read_text())['searches']
    picks = []
    for _,_,n,_ in assets():
        path = ARCHIVE/'search'/n/'search.csv'
        if digest(path)!=hashes[n]:
            raise ValueError(n)
        rows = [dict(r,mse=float(r['mse']),bytes=int(r['bytes'])) for r in read(path)]
        if [widths(r) for r in rows]!=candidates():
            raise ValueError('Incomplete search')
        a,b,m1,m2 = select_for_memory(rows,costs)
        picks.append(dict(**b,old='x'.join(map(str,widths(a))),changed=int(widths(a)!=widths(b)),
                          predicted_old=m1,predicted_new=m2,loss_db=10*np.log10(b['mse']/a['mse'])))
    return picks


def export(source,folder,picks):
    for row in picks:
        n = row['material']
        ref = source/n/'adaptive'
        dest = folder/'selected'/n
        dest.mkdir(parents=True)
        tex = load_maps(DATA/n,256)
        with TemporaryDirectory(dir=folder) as tmp:
            for w,k in zip(widths(row),MAPS):
                raw = ref/k
                if raw.stat().st_size!=w*w:
                    part = Path(tmp)/str(w)
                    if not part.exists():
                        encode(tex,w,part)
                    raw = part/k
                shutil.copyfile(raw,dest/k)
        if sum(f.stat().st_size for f in dest.iterdir())!=row['bytes']:
            raise ValueError('Stored size mismatch')


def selected(folder):
    return prepare_packages((i,'bc',folder/'selected'/n) for i,(_,_,n,_) in enumerate(assets()))


def run(source,folder):
    check_source(source)
    picks = choices(folder)
    csv_out(folder/'choice.csv',picks)
    print('Changes',sum(r['changed'] for r in picks),flush=True)
    export(source,folder,picks)
    ctx = gl.create_standalone_context(require=450)
    scene = Renderer(ctx,'fast')
    axis = ((np.arange(512)+.5)/512-.5)*2/.9
    mask = axis[:,None]**2+axis[None,:]**2<1
    views = [('plane',a,0.,0.) for a in LIGHTS]+[('sphere',*v) for v in VIEWS]
    rows = []
    for (_,root,n,_),pick in zip(assets(),picks,strict=True):
        scene.load(package(root,n,'qat4'),n)
        refs = {v:render(scene,*v,ref=True) for v in views}
        results = {}
        for k,path in [('baseline',source/n/'adaptive'),('selected',folder/'selected'/n)]:
            scene.load_bc(path)
            for v in views:
                mse = error(render(scene,*v),refs[v],mask if v[0]=='sphere' else None)
                if k=='selected' and v[1]==PREVIEW and abs(mse-pick['mse'])>1e-10:
                    raise ValueError('Readback differs '+n)
                results.setdefault(v,{})[k] = -10*np.log10(mse)
        for (shape,a,u,v),scores in results.items():
            rows.append(dict(material=n,shape=shape,angle=a,u=u,v=v,**scores,
                             loss=scores['baseline']-scores['selected']))
    csv_out(folder/'quality.csv',rows)
    scene.release()
    if ctx.error!='GL_NO_ERROR':
        raise RuntimeError('GL readback error')
    scenes = dict(baseline=Wall(ctx,prepare(source,'adaptive')),selected=Wall(ctx,selected(folder)))
    csv_out(folder/'choice_gpu.csv',measure(ctx,scenes,(1920,1080)))
    for wall in scenes.values():
        wall.release()
    write_json(folder/'choice_run.json',dict(git=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        renderer=ctx.info['GL_RENDERER'],driver=ctx.info['GL_VERSION'],
        hashes={p.relative_to(folder).as_posix():digest(p) for p in (folder/'selected').glob('*/*')}))
    ctx.release()
    mem = []
    for t in (0,1):
        data = subprocess.check_output([sys.executable,'-m','viewer.memory_choice','--out',str(folder),
                                        '--memory'],cwd=ROOT,text=True)
        mem.extend(dict(trial=t,**r) for r in json.loads(data))
    csv_out(folder/'choice_memory.csv',mem)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--source',type=Path,default=OUT)
    p.add_argument('--out',type=Path,default=DEST)
    p.add_argument('--memory',action='store_true')
    args = p.parse_args()
    torch.set_num_threads(2)
    if args.memory:
        memory(args.out,'selected',selected(args.out))
    else:
        run(args.source,args.out.resolve())
