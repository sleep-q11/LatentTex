"""Run the real fragment shader on an offscreen GPU framebuffer."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean

import moderngl as gl
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont

from src.material import centers, restore
from src.utils import write_json
from viewer.render import Renderer, RUN, ROOT


def check(ctx, renderer, folder):
    model, side = restore(folder, 'cpu')
    worst = worst64 = 0.
    for n, delta in [(side, (0., 0.)), (64, (-.5/64, .25/64)),
                     (128, (1.+.375/side, -.625/side))]:
        fb = ctx.simple_framebuffer((n, n), components=4, dtype='f4')
        fb.use()
        values = []
        for plane in (1, 2, 3):
            renderer.draw((n,n), probe=plane, offset=delta)
            values.append(np.frombuffer(fb.read(components=3, dtype='f4'), np.float32).reshape(-1,3))
        fb.release()
        with torch.no_grad():
            uv = centers(n, 'cpu') + torch.tensor(delta)
            ref = torch.cat([model.float()(x) for x in uv.split(65536)]).numpy()
            accurate = torch.cat([model.double()(x.double()) for x in uv.split(65536)]).numpy()
        diff = np.abs(np.concatenate(values, -1)-ref)
        fp64_diff = np.abs(np.concatenate(values, -1)-accurate)
        # FP32 grid_sample rescales coordinates for circular padding. Use double
        # as the accuracy gate and report the actual FP32 drift separately.
        if not np.isfinite(diff).all() or not np.isfinite(fp64_diff).all() or fp64_diff.max() > 2e-5:
            raise AssertionError((folder, n, diff.max(), fp64_diff.max()))
        worst = max(worst, float(diff.max()))
        worst64 = max(worst64, float(fp64_diff.max()))
    return worst, worst64


def benchmark(ctx, folder, name, seed, side):
    """Interleave methods to limit bias from clock changes between blocks."""
    size = (1280, 720)
    fb = ctx.simple_framebuffer(size)
    fb.use()
    scenes = {}
    for label in ('qat4','ptq4','ptq8',f'bc{side//2}',f'bc{side}'):
        renderer = Renderer(ctx)
        bc = label.startswith('bc')
        renderer.load(folder/str(seed)/name/('qat4' if bc else label))
        if bc:
            renderer.load_bc(folder/'bc'/name/label[2:],int(label[2:]))
        scenes[label] = renderer
    times = {k:[] for k in scenes}
    rng = np.random.default_rng(42)
    for i in range(80):
        queries = {}
        for label in rng.permutation(list(scenes)):
            renderer = scenes[label]
            renderer.bind()
            q = ctx.query(time=True)
            with q:
                renderer.draw(size, model=0, view=1, bc=label.startswith('bc'))
            queries[label] = q
        for label,q in queries.items():
            ms = q.elapsed/1e6
            if i >= 30:
                times[label].append(ms)
    for renderer in scenes.values():
        renderer.release()
    fb.release()
    return times


def montage(renderer, folder, names, seed, width):
    out = Image.new('RGB', (1380, 1320), '#141921')
    draw = ImageDraw.Draw(out)
    def font(n):
        path = Path('C:/Windows/Fonts/segoeui.ttf')
        return ImageFont.truetype(str(path), n) if path.exists() else ImageFont.load_default(n)
    def label(x,y,s,n=20,color='#e5edf4'):
        draw.text((x,y),s,font=font(n),fill=color)
    label(36,20,'LatentTex    /    Material study',34)
    label(990,35,'GPU    /    LOD 0      +      SEED 42',18,'#6be5c6')
    for j, text in enumerate(['Reference', 'BC7 + BC5 + BC7', 'Neural  /  QAT 4-bit', 'Neural error  x10']):
        label(36+334*j,90,text)
    for i, name in enumerate(names):
        renderer.load(folder/str(seed)/name/'qat4', name)
        renderer.load_bc(folder/'bc'/name/str(width),width)
        for j, (view, bc) in enumerate([(0,False),(1,True),(1,False),(3,False)]):
            img = renderer.image((324,250), view=view, bc=bc, zoom=.92)
            out.paste(img,(36+334*j,130+290*i))
        label(42,382+290*i,name.replace('_',' ').title(),17,'#9eafc6')
    label(365,1280,f'{renderer.bc_bytes:,} B',17)
    disk = sum(p.stat().st_size for p in (folder/str(seed)/name/'qat4').iterdir() if p.is_file())
    label(700,1280,f'{disk:,} B',17,'#6be5c6')
    label(1038,1280,'Max RGB difference',17)
    out.save(folder/'gallery.png')


def run(folder):
    if not (folder/'scores.csv').is_file():
        raise ValueError('Wait for scripts.score_qat to finish before verifying.')
    folder = folder.resolve()
    torch.set_num_threads(2)
    ctx = gl.create_standalone_context(require=330)
    r = Renderer(ctx)
    cfg = json.loads((folder/'manifest.json').read_text())['config']
    rows, times = [], {}
    lights = [-1.15, -.45, .45, 1.15]
    side = cfg['size']
    for name in cfg['materials']:
        for method in ['ptq4','qat4','ptq8',f'bc{side//2}',f'bc{side}']:
            bc = method.startswith('bc')
            for seed in cfg['seeds'][:1] if bc else cfg['seeds']:
                path = folder/str(seed)/name/('qat4' if bc else method)
                r.load(path)
                error, fp64 = (None,None) if bc else check(ctx,r,path)
                r.load(path, name)
                if bc:
                    width = int(method[2:])
                    r.load_bc(folder/'bc'/name/str(width), width)
                payload = r.bc_bytes if bc else r.bytes
                for angle in lights:
                    def plane(view):
                        return np.asarray(r.image((2*side,2*side), model=0, view=view, zoom=1.,
                                                  light=angle, bc=bc), np.float32)/255
                    mse = float(np.mean((plane(0) - plane(1))**2))
                    rows.append(dict(name=name, seed='' if bc else seed, method=method,
                                     light=angle, payload=payload, max_abs=error, max_abs64=fp64,
                                     mse=mse, psnr=-10*np.log10(max(1e-15,mse))))
    with (folder/'render.csv').open('w', newline='') as f:
        out = csv.DictWriter(f, fieldnames=rows[0])
        out.writeheader()
        out.writerows(rows)
    times = benchmark(ctx,folder,cfg['materials'][0],cfg['seeds'][0],side)
    hashes = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in [*sorted((ROOT/'viewer').glob('*.py')),ROOT/'viewer/material.frag',
                        ROOT/'src/bcn.py',ROOT/'scripts/score_qat.py']}
    write_json(folder/'timings.json', dict(gpu=ctx.info['GL_RENDERER'],version=ctx.info['GL_VERSION'],
                                          ms=times, sources=hashes))
    print(ctx.info['GL_RENDERER'], 'max errors',max(row['max_abs'] or 0 for row in rows),
          max(row['max_abs64'] or 0 for row in rows))
    for method, values in times.items():
        subset = [row for row in rows if row['method']==method]
        print(method, 'bytes',subset[0]['payload'],'render dB',mean(row['psnr'] for row in subset),
              'ms p50/p95', np.percentile(values,[50,95]))
    montage(r, folder, cfg['materials'],cfg['seeds'][0],side//2)
    r.release()
    ctx.release()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--run', type=Path, default=RUN)
    run(p.parse_args().run)
