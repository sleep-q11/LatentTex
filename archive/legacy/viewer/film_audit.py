"""Exploratory attribution by visible slot, using the primary hybrid's fixed assignment."""
import argparse
import json
from pathlib import Path

import moderngl as gl
import numpy as np
from PIL import Image

from viewer.bench_film import OUT, PAIR, SHOTS, SIZE, draw, setup
from viewer.profile import csv_out
from viewer.street import View


def audit(dest):
    info = json.loads((dest/'run.json').read_text())
    ctx,meter,usage,street,film,fb,_ = setup()
    view = View(street,'original')
    rows = []
    for i in range(len(SHOTS)):
        draw(view,film,fb,i)
        raw = np.frombuffer(fb.read(components=4),dtype='u1').reshape(SIZE[1],SIZE[0],4)[::-1]
        ids = raw[...,3]
        neural = np.isin(ids,info['ids'][PAIR[1]])
        def rgb(label):
            with Image.open(dest/f'{i}_{label}.png') as im:
                return np.asarray(im,dtype=np.float32)
        ref = rgb('original')
        if not np.array_equal(ref,raw[...,:3]) or ctx.error!='GL_NO_ERROR':
            raise ValueError('Reference replay mismatch')
        errors = [np.square(rgb(label)-ref).mean(2) for label in PAIR]
        for region,mask in [('neural',neural),('other_bc',(ids>0)&~neural)]:
            a,b = [float(e[mask].mean(dtype=np.float64)) for e in errors]
            rows.append(dict(view=i,region=region,pixels=int(mask.sum()),bc_mse=a,mix_mse=b,
                             delta_db=10*np.log10(a/b)))
        print(i,*(round(r['delta_db'],3) for r in rows[-2:]))
    csv_out(dest/'audit.csv',rows)
    meter.close()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    audit(p.parse_args().folder)
