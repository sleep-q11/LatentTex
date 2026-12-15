"""Serial 1-material timing with both fixed encoders as independent controls."""
import argparse
import json
import subprocess
from pathlib import Path

import moderngl as gl
import numpy as np
import torch

from scripts.cohort_data import ROOT, DATA, audit, names
from scripts.encode_pbr import encode
from scripts.holdout import PANEL, PIN, STUDY
from src.material import load_maps
from src.utils import write_json
from viewer.cohort import LIGHTS, plane
from viewer.profile import csv_out
from viewer.render import Renderer


def bench(out):
    torch.set_num_threads(2)
    audit(PANEL, PIN)
    picks = json.loads((STUDY/'picks.json').read_text())
    out.mkdir(parents=True, exist_ok=False)
    order = ['prefit', 'qat4', 'bcf']
    maps = load_maps(DATA/names(PANEL)[0], 256)
    for m in order:
        encode(maps, out/'warmup'/m, m, steps=10)
    ctx = gl.create_standalone_context()
    scenes = {'qat4':Renderer(ctx,'fast'), 'bcf':Renderer(ctx,'bcf')}
    rows = []
    for n in names(PANEL):
        maps = load_maps(DATA/n, 256)
        for pos, mode in enumerate(order):
            folder = out/n/mode
            r = encode(maps, folder, mode, seed=43)
            if mode=='prefit' and picks[n]!=r['method']:
                raise ValueError(n)
            scene = scenes[r['method']]
            payload = folder/r['payload']
            if r['method']=='qat4':
                scene.load(payload, n)
            else:
                scene.load_bcf(payload, 256, n)
            scores = {}
            for a in LIGHTS:
                if a != -.45:
                    mse = ((plane(scene,a,0)-plane(scene,a))**2).mean(dtype=np.float64)
                    if not 0 < mse <= 1:
                        raise ValueError((mode,n,a,mse))
                    scores[str(a)] = -10*np.log10(mse)
            if ctx.error!='GL_NO_ERROR':
                raise RuntimeError(n)
            rows.append(dict(material=n,mode=mode,position=pos,**r,**scores,
                             psnr=np.mean(list(scores.values()))))
        order = order[1:]+order[:1]
    for s in scenes.values():
        s.release()
    ctx.release()
    csv_out(out/'timing.csv',rows)
    write_json(out/'environment.json',dict(gpu=torch.cuda.get_device_name(),torch=str(torch.__version__),
               git=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out', type=Path, default=ROOT/'outputs/runs/prefit_serial')
    bench(p.parse_args().out)
