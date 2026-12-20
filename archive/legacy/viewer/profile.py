"""Paired GPU timings. Run python -m viewer.profile --out <new folder>."""
import argparse
import csv
import hashlib
import subprocess
import time
from pathlib import Path

import moderngl as gl
import numpy as np
import torch

from src.utils import write_json
from viewer.render import HD, ROOT, Renderer, VARIANTS

SIZES = [(1280,720), (1920,1080), (2560,1440)]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def time_draw(scene, size, label, repeat):
    # Submit state outside the timer. One identical pass also warms texture caches.
    scene.draw(size, model=0, view=1, bc=label.startswith('bc') and label[2:].isdigit())
    query = scene.ctx.query(time=True)
    with query:
        for _ in range(repeat):
            scene.vao.render(vertices=3)
    return query


def measure(ctx, scenes, size, seed, count=60, repeat=4):
    rng = np.random.default_rng(seed)
    fb = ctx.simple_framebuffer(size)
    fb.use()
    for name, scene in scenes.items():
        scene.draw(size, model=0, view=1, bc=name.startswith('bc') and name[2:].isdigit())
        if np.ptp(np.frombuffer(fb.read(), np.uint8)) == 0:
            raise RuntimeError(name)
    ctx.finish()
    end = time.perf_counter()+1.5
    rows = []
    while time.perf_counter() < end or len(rows) < count:
        warm = time.perf_counter() < end
        queries = {k:time_draw(scenes[k],size,k,repeat) for k in rng.permutation(list(scenes))}
        times = {k:q.elapsed/repeat/1e6 for k,q in queries.items()}
        if not warm:
            rows.append(dict(width=size[0], height=size[1], trial=len(rows),
                             order=' '.join(queries), **times))
    if ctx.error != 'GL_NO_ERROR' or any(min(r[k] for r in rows)<=0 for k in scenes):
        raise RuntimeError('Invalid GL time query or draw')
    fb.release()
    return rows


def summary(rows, labels, baseline='bc512'):
    out = []
    for width, height in SIZES:
        a = [r for r in rows if r['width']==width]
        bc = np.array([r[baseline] for r in a])
        for label in labels:
            ms = np.array([r[label] for r in a])
            out.append(dict(width=width, height=height, method=label, p50=np.median(ms),
                            p95=np.percentile(ms,95), delta_bc=np.median(ms-bc),
                            first10=np.median(ms[:10]), last10=np.median(ms[-10:])))
    return out


def csv_out(path, rows):
    with path.open('x',newline='',encoding='utf8') as f:
        writer = csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def profile(out):
    torch.set_num_threads(2)
    ctx = gl.create_standalone_context(require=330)
    out.mkdir(parents=True,exist_ok=False)
    folder = HD/'42/red_brick/qat4'
    blocks = HD/'bc/red_brick/512'
    scenes = {}
    for name in ['bc512',*VARIANTS]:
        r = Renderer(ctx,'original' if name=='bc512' else name)
        r.load(folder)
        if name=='bc512':
            r.load_bc(blocks,512)
        scenes[name] = r
    files = [ROOT/'viewer'/p for p in ['render.py','material.frag','profile.py']]
    files.extend(p for d in (folder,blocks) for p in d.iterdir() if p.is_file())
    write_json(out/'config.json',dict(
        git=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        hashes={p.relative_to(ROOT).as_posix():digest(p) for p in files},
        renderer=ctx.info['GL_RENDERER'],version=ctx.info['GL_VERSION'],seed=42,
        query_draws=4, warm_seconds=1.5, rounds=60,
        payload={k:(s.bc_bytes if k=='bc512' else s.bytes) for k,s in scenes.items()}))
    rows = []
    for size in SIZES:
        rows.extend(measure(ctx,scenes,size,42))
    csv_out(out/'raw.csv',rows)
    stats = summary(rows,scenes)
    csv_out(out/'summary.csv',stats)
    for item in stats:
        print('{height} {method:10s} {p50:.4f} {p95:.4f} +{delta_bc:.4f}  {first10:.3f} -> {last10:.3f}'.format(**item))
    for r in scenes.values():
        r.release()
    ctx.release()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',required=True,type=Path)
    profile(p.parse_args().out)
