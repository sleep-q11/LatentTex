"""Render both codecs and both BC resolutions from the same on-disk inputs."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import moderngl as gl
import numpy as np
import torch
from PIL import Image

from scripts.cohort_data import PIN, audit, names
from scripts.fit_cohort import DEFAULT
from src.material import load_maps, metrics
from src.utils import write_json
from viewer.profile import csv_out, digest
from viewer.render import ROOT, Renderer
from viewer.study_bcf import attributes, check_blocks

LIGHTS = (-1.15,-.45,.45,1.15)


def plane(scene, light, view=1, bc=False):
    return np.asarray(scene.image((512,512),model=0,view=view,zoom=1.,light=light,bc=bc),
                      dtype=np.float32)/255


def evaluate(root, out, partitions=None, pin=PIN):
    audit(partitions, pin)
    torch.set_num_threads(2)
    qat = root/'qat'
    bcf = root/'bcf'
    manifests = [json.loads((p/'manifest.json').read_text()) for p in (qat,bcf)]
    for m,grid in zip(manifests,(128,220)):
        cfg = m['config']
        if (cfg['materials']!=names(partitions) or cfg['size']!=256 or cfg['grid']!=grid
                or cfg['seeds']!=[42,43,44]):
            raise ValueError('Unexpected cohort configuration')
    out.mkdir(parents=True,exist_ok=False)
    ctx = gl.create_standalone_context()
    scalar = Renderer(ctx,'fast')
    feature = Renderer(ctx,'bcf')
    rows, renders, inputs = [], [], {}
    for name in names(partitions):
        preview = out/'previews'/name
        preview.mkdir(parents=True)
        tex = load_maps(ROOT/'data/processed/pbr'/name,256)
        key = hashlib.sha256(tex.numpy().tobytes()).hexdigest()
        if any(m['inputs'][name]!=key for m in manifests):
            raise ValueError('Input changed: '+name)
        target = tex[0].permute(1,2,0).reshape(-1,9)
        scalar.load(qat/'42'/name/'qat4',name)
        refs = {a:plane(scalar,a,0) for a in LIGHTS}
        def save_preview(img, method):
            Image.fromarray(np.rint(img*255).astype('uint8')).save(preview/(method+'.png'))
        save_preview(refs[-.45],'ref')

        def compare(scene,method,seed,folder,block_error=''):
            bc = method in ('bc128','bc256')
            disk = 0
            for p in sorted(folder.iterdir()):
                if p.is_file():
                    inputs[p.relative_to(root).as_posix()] = digest(p)
                    disk += p.stat().st_size
            if bc and disk!=scene.bc_bytes or method=='bcf' and disk!=scene.bytes:
                raise ValueError('GPU and file sizes differ')
            if not bc:
                rows.append(dict(material=name,seed=seed,method=method,bytes=disk,
                                 payload=scene.bytes,max_block_error=block_error,
                                 **metrics(attributes(scene,256),target)))
            for angle,ref in refs.items():
                image = plane(scene,angle,bc=bc)
                if angle==-.45 and seed in ('',42):
                    save_preview(image,method)
                mse = ((image-ref)**2).mean(dtype=np.float64)
                if not np.isfinite(mse) or mse<=0:
                    raise ValueError((name,method,mse))
                renders.append(dict(material=name,seed=seed,method=method,light=angle,
                                    bytes=disk,mse=mse,psnr=-10*np.log10(mse)))

        for width in (128,256):
            blocks = qat/'bc'/name/str(width)
            scalar.load_bc(blocks,width)
            compare(scalar,f'bc{width}','',blocks)
        for seed in cfg['seeds']:
            grid = qat/str(seed)/name/'qat4'
            scalar.load(grid)
            compare(scalar,'qat4',seed,grid)
            folder = bcf/str(seed)/name
            feature.load_bcf(folder,256)
            compare(feature,'bcf',seed,folder,check_blocks(feature,folder,220))
        if ctx.error!='GL_NO_ERROR':
            raise RuntimeError('OpenGL error on '+name)
        print(name,flush=True)
    csv_out(out/'attributes.csv',rows)
    csv_out(out/'lights.csv',renders)
    sources = [Path(__file__),ROOT/'viewer/render.py',ROOT/'viewer/material.frag',
               ROOT/'viewer/study_bcf.py',ROOT/'src/material.py',ROOT/'src/bcn.py']
    write_json(out/'run.json',dict(
        git=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        gpu=ctx.info['GL_RENDERER'],driver=ctx.info['GL_VERSION'],lights=LIGHTS,
        hashes={p.relative_to(ROOT).as_posix():digest(p) for p in sources},
        payload_sha256=hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest()))
    write_json(out/'inputs.json',inputs)
    scalar.release()
    feature.release()
    ctx.release()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=DEFAULT)
    p.add_argument('--out',type=Path)
    args = p.parse_args()
    evaluate(args.root,args.out or args.root/'results')
