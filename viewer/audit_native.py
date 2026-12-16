"""Replay the 4K BC path and query resolved hardware LOD on its visible test fragments."""
from pathlib import Path
import argparse
import numpy as np
from PIL import Image

from scripts.native4k import SLOTS,ROOT
from viewer.bench_film import SHOTS,setup,draw
from viewer.native import NativeView
from viewer.street import program
from viewer.profile import csv_out


def audit(root,dest):
    ctx,meter,usage,street,film,fb,_ = setup()
    shader = program(ctx,'native',film=True,audit_lod=True)
    content = [(street.vbo,'3f 3f 4f 2f 1f','xyz','normal','tangent','uv','slot')]
    street.programs['native'] = shader,ctx.vertex_array(shader,content,street.ibo,skip_errors=True)
    v = NativeView(street,'bc4k',root)
    rows = []
    for i in range(len(SHOTS)):
        v.highlight = 0
        draw(v,film,fb,i)
        with Image.open(dest/f'{i}_bc4k.png') as im:
            if not np.array_equal(np.asarray(im)[::-1],np.frombuffer(fb.read(),'u1').reshape(im.height,im.width,3)):
                raise ValueError('Replay mismatch')
        v.highlight = 2
        draw(v,film,fb,i)
        raw = np.frombuffer(film.fb.read(components=4,dtype='f2'),'f2').reshape(film.hdr.height,film.hdr.width,4)
        ids = np.rint(raw[...,3].astype('f4')*255)
        for slot in SLOTS:
            lod = raw[...,0][ids==slot+1]
            if len(lod):
                if not np.isfinite(lod).all() or lod.min()<0 or lod.max()>12:
                    raise ValueError(slot)
                rows.append(dict(view=i,slot=slot,visible=len(lod),uses_top=int((lod<1).sum()),
                                 top_only=int((lod==0).sum()),mean=float(lod.mean(dtype='f4'))))
        if ctx.error!='GL_NO_ERROR':
            raise RuntimeError(i)
    csv_out(dest/'lod.csv',rows)
    v.release()
    meter.close()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--dest',type=Path,default=ROOT/'scene')
    a = p.parse_args()
    audit(a.root,a.dest)
