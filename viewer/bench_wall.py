"""GPU time and Windows process-local memory with 36 simultaneous assets."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter, sleep

import moderngl as gl
import numpy as np
from PIL import Image
import torch

from src.utils import write_json
from viewer.allocate import OUT, ROOT, verify
from viewer.dxgi import Memory
from viewer.profile import csv_out, digest, SIZES
from viewer.render import Renderer
from viewer.wall import METHODS, Wall, paths, prepare


def readback(ctx, scene, size):
    fb = ctx.simple_framebuffer(size)
    fb.use()
    fb.clear()
    scene.draw()
    img = np.frombuffer(fb.read(),np.uint8).reshape(size[1],size[0],3)[::-1]
    fb.release()
    return img


def validate(ctx, out, scenes, dest):
    rows = []
    side = 256
    for key,wall in scenes.items():
        image = readback(ctx,wall,(6*side,6*side))
        Image.fromarray(image).save(dest/(key+'.png'))
        for i,family,path in paths(out,key):
            r = Renderer(ctx,'bcf' if family=='bcf' else 'fast')
            if family=='bc':
                r.load_bc(path)
            elif family=='bcf':
                r.load_bcf(path,256)
            else:
                r.load(path)
            ref = np.asarray(r.image((side,side),model=0,view=1,zoom=1.,light=.45,bc=family=='bc'))
            y,x = divmod(i,6)
            tile = image[y*side:(y+1)*side,x*side:(x+1)*side]
            error = np.abs(tile.astype(int)-ref)
            rows.append(dict(method=key,tile=i,max_error=error.max(),mae=error.mean()))
            r.release()
        print(key,'max',max(r['max_error'] for r in rows if r['method']==key),flush=True)
    csv_out(dest/'validation.csv',rows)
    if ctx.error!='GL_NO_ERROR' or max(r['max_error'] for r in rows)>1:
        raise ValueError('Batched render differs from single-material renderer')


def measure(ctx, scenes, size):
    fb = ctx.simple_framebuffer(size)
    fb.use()
    rng = np.random.default_rng(2026)
    rows = []
    start = perf_counter()
    while len(rows)<60:
        warm = perf_counter()-start<1.5
        queries = {}
        for k in rng.permutation(list(scenes)):
            scenes[k].draw()
            q = ctx.query(time=True)
            with q:
                for _ in range(4):
                    scenes[k].draw()
            queries[k] = q
        times = {k:q.elapsed/4e6 for k,q in queries.items()}
        if not warm:
            if min(times.values())<=0 or max(times.values())>=1000:
                raise RuntimeError('Invalid GPU timing')
            rows.append(dict(width=size[0],height=size[1],trial=len(rows),
                             order=' '.join(queries),**{k:times[k] for k in scenes}))
    fb.release()
    if ctx.error!='GL_NO_ERROR':
        raise RuntimeError(size)
    return rows


def memory(out,method,groups=None,*,layered=False):
    ctx = gl.create_standalone_context(require=450)
    meter = Memory(ctx.info['GL_RENDERER'])
    if groups is None:
        groups = prepare(out,method)
    fb = ctx.simple_framebuffer((768,768))
    fb.use()
    walls,rows = [],[]
    for count in range(34):
        if count:
            s = Wall(ctx,groups,walls[0] if walls else None,layered=layered)
            walls.append(s)
            s.draw()
        ctx.finish()
        if ctx.error!='GL_NO_ERROR':
            raise RuntimeError(method)
        if count in (0,1,2,5,9,17,33):
            sleep(.08)
            info = meter.read()
            rows.append(dict(method=method,copies=count,bytes=sum(w.bytes for w in walls),
                             usage=info.usage,budget=info.budget))
    for s in reversed(walls):
        s.release()
    fb.release()
    meter.close()
    ctx.release()
    print(json.dumps(rows))


def bench(out, dest):
    verify()
    for file,expected in json.loads((out/'run.json').read_text())['hashes'].items():
        if digest(out/file)!=expected:
            raise ValueError(file)
    dest.mkdir(parents=True,exist_ok=False)
    ctx = gl.create_standalone_context(require=450)
    scenes = {m:Wall(ctx,prepare(out,m)) for m in METHODS}
    validate(ctx,out,scenes,dest)
    write_json(dest/'config.json',dict(git=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        renderer=ctx.info['GL_RENDERER'],driver=ctx.info['GL_VERSION'],seed=43,
        bytes={m:s.bytes for m,s in scenes.items()},time_seed=2026,warmup=1.5,repeats=4,rounds=60))
    raw,stats = [],[]
    for size in SIZES:
        values = measure(ctx,scenes,size)
        raw.extend(values)
        base = np.array([r['adaptive'] for r in values])
        for k in METHODS:
            x = np.array([r[k] for r in values])
            stats.append(dict(width=size[0],height=size[1],method=k,p50=np.median(x),
                         p95=np.percentile(x,95),extra=np.median(x-base),
                         first10=np.median(x[:10]),last10=np.median(x[-10:])))
    csv_out(dest/'gpu_raw.csv',raw)
    csv_out(dest/'gpu.csv',stats)
    for s in scenes.values():
        s.release()
    ctx.release()


def collect(out,dest,methods):
    rows = []
    for trial in range(2):
        for k in methods[::1 if not trial else -1]:
            result = subprocess.check_output([sys.executable,'-m','viewer.bench_wall','--source',str(out),
                                             '--memory',k],cwd=ROOT,text=True)
            data = json.loads(result)
            rows.extend(dict(trial=trial,**r) for r in data)
            print(k,trial,(data[-1]['usage']-data[1]['usage'])/32/2**20,flush=True)
    csv_out(dest/'memory.csv',rows)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--source',type=Path,default=OUT)
    p.add_argument('--out',type=Path)
    p.add_argument('--memory',choices=METHODS)
    p.add_argument('--collect',action='store_true')
    p.add_argument('--methods',nargs='+',choices=METHODS,default=METHODS)
    args = p.parse_args()
    torch.set_num_threads(2)
    dest = args.out or args.source/'wall'
    if args.memory:
        memory(args.source,args.memory)
    elif args.collect:
        collect(args.source,dest,args.methods)
    else:
        bench(args.source,dest)
