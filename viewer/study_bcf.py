"""Compare raw BC1 features against packed scalar codes and hardware BC maps."""
import argparse
import json
import subprocess
from pathlib import Path
from statistics import mean

import moderngl as gl
import numpy as np
import texture2ddecoder
import torch
from OpenGL import GL
from PIL import Image, ImageDraw, ImageFont

from src.material import load_maps, metrics
from src.utils import write_json
from viewer.profile import SIZES, csv_out, digest, measure, summary
from viewer.render import ROOT, RUN, Renderer

BCF = ROOT/'outputs/runs/bcf_220'


def check_blocks(r, folder, width):
    error = 0
    for i,idx in enumerate(r.features):
        GL.glActiveTexture(GL.GL_TEXTURE0)
        GL.glBindTexture(GL.GL_TEXTURE_2D,idx)
        data = GL.glGetTexImage(GL.GL_TEXTURE_2D,0,GL.GL_RGB,GL.GL_UNSIGNED_BYTE)
        gpu = np.frombuffer(data,np.uint8).reshape(-1,3)
        raw = (folder/f'feat{i}.bc1').read_bytes()
        cpu = np.frombuffer(texture2ddecoder.decode_bc1(raw,width,width),np.uint8)
        cpu = cpu.reshape(-1,4)[:,[2,1,0]]
        error = max(error,int(np.max(np.abs(gpu.astype(int)-cpu))))
    if error>2:
        raise AssertionError((folder,error))
    r.bind()
    return error


def attributes(r, size, bc=False):
    fb = r.ctx.simple_framebuffer((size,size),components=4,dtype='f4')
    fb.use()
    x = []
    for i in [1,2,3]:
        r.draw((size,size),probe=i,bc=bc)
        x.append(np.frombuffer(fb.read(components=3,dtype='f4'),np.float32).reshape(-1,3))
    fb.release()
    result = torch.from_numpy(np.concatenate(x,1))
    if not torch.isfinite(result).all():
        raise ValueError('Invalid material attributes')
    return result


def setup(scenes,root,seed,name):
    base = RUN/str(seed)/name/'qat4'
    scenes['fast'].load(base,name)
    scenes['bc128'].load(base)
    scenes['bc128'].load_bc(RUN/'bc'/name/'128',128)
    folder = root/str(seed)/name
    scenes['bcf'].load_bcf(folder,256)
    return folder


def run(root,out):
    torch.set_num_threads(2)
    cfg = json.loads((root/'manifest.json').read_text())['config']
    if cfg['size']!=256:
        raise ValueError('This study uses the 256px control')
    out.mkdir(parents=True,exist_ok=False)
    ctx = gl.create_standalone_context()
    scenes = dict(bc128=Renderer(ctx),fast=Renderer(ctx,'fast'),bcf=Renderer(ctx,'bcf'))
    rows, renders, timings = [], [], []
    canvas = Image.new('RGB',(1240,1100),'#151c23')
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(18)
    for i,label in enumerate(('Reference','BC 128','Scalar QAT4','BC1 features')):
        draw.text((28+302*i,18),label,font=font,fill='#78ead2')
    for j,name in enumerate(cfg['materials']):
        ref = load_maps(ROOT/'data/processed/pbr'/name,256)[0].permute(1,2,0).reshape(-1,9)
        for seed in cfg['seeds']:
            folder = setup(scenes,root,seed,name)
            block_error = check_blocks(scenes['bcf'],folder,cfg['grid'])
            disk = sum((folder/p).stat().st_size for p in ('weights.f32','feat0.bc1','feat1.bc1'))
            if disk!=scenes['bcf'].bytes:
                raise ValueError('Unexpected payload')
            for key in ('fast','bcf'):
                rows.append(dict(material=name,seed=seed,method=key,
                    bytes=disk if key=='bcf' else sum(p.stat().st_size for p in
                      (RUN/str(seed)/name/'qat4').glob('*') if p.is_file()),
                    payload=scenes[key].bytes,max_block_error=block_error if key=='bcf' else '',
                    **metrics(attributes(scenes[key],256),ref)))
            for a in [-1.15,-.45,.45,1.15]:
                def render(key):
                    scene = scenes['fast' if key=='ref' else key]
                    image = scene.image((512,512),model=0,zoom=1.,view=int(key!='ref'),
                                        bc=key=='bc128',light=a)
                    if seed==42 and a==-.45:
                        idx = ['ref',*scenes].index(key)
                        canvas.paste(image.crop((110,136,402,376)),(20+302*idx,52+260*j))
                    return np.asarray(image,np.float32)/255
                original = render('ref')
                for key in scenes:
                    if key=='bc128' and seed!=42:
                        continue
                    mse = ((render(key)-original)**2).mean(dtype=np.float64)
                    renders.append(dict(material=name,seed=seed,method=key,light=a,
                                        mse=mse,psnr=-10*np.log10(mse)))
    canvas.save(out/'crops.png')
    csv_out(out/'attributes.csv',rows)
    csv_out(out/'lights.csv',renders)
    for key in scenes:
        print(key,'render',mean(r['psnr'] for r in renders if r['method']==key))
        group = [r for r in rows if r['method']==key]
        if group:
            print({k:mean(r[k] for r in group) for k in ('bytes','payload','angle_deg','color_db','loss')})
    setup(scenes,root,42,'red_brick')
    for size in SIZES:
        timings.extend(measure(ctx,scenes,size,42))
    csv_out(out/'raw.csv',timings)
    stats = summary(timings,scenes,'bc128')
    csv_out(out/'summary.csv',stats)
    for row in stats:
        print('{height} {method} {p50:.4f} {p95:.4f}'.format(**row))
    paths = [*root.glob('*/*/*.bc1'),*root.glob('*/*/*.f32'),*RUN.glob('*/**/qat4/*.ltx'),
             *RUN.glob('*/**/qat4/decoder.bin'), *RUN.glob('bc/*/128/*.bc*'),
             ROOT/'viewer/material.frag',ROOT/'viewer/profile.py',ROOT/'viewer/render.py',Path(__file__)]
    write_json(out/'run.json',dict(driver=ctx.info['GL_VERSION'],gpu=ctx.info['GL_RENDERER'],
        git=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        hashes={p.resolve().relative_to(ROOT).as_posix():digest(p) for p in paths}))
    for s in scenes.values():
        s.release()
    ctx.release()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=BCF)
    p.add_argument('--out',type=Path,required=True)
    args = p.parse_args()
    run(args.root,args.out)
