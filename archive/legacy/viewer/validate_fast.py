"""Compare the optimized paths to FP64 and the legacy four-light experiment."""
import argparse
import csv
from pathlib import Path

import moderngl as gl
import numpy as np
import torch

from viewer.render import HD, Renderer
from viewer.verify import check
from viewer.profile import csv_out


def validate(out):
    torch.set_num_threads(2)
    ctx = gl.create_standalone_context()
    out.mkdir(parents=True,exist_ok=False)
    with (HD/'render.csv').open() as f:
        reference = {(r['name'],float(r['light'])):float(r['psnr'])
                     for r in csv.DictReader(f) if r['method']=='qat4'}
    original = Renderer(ctx)
    rows = []
    for variant in ('fast','vector'):
        opt = Renderer(ctx,variant)
        for name in sorted({key[0] for key in reference}):
            for method in ('ptq4','qat4'):
                folder = HD/'42'/name/method
                opt.load(folder)
                fp32, fp64 = check(ctx,opt,folder)
                print(variant,name,method,fp64,flush=True)
                if method=='ptq4':
                    rows.append(dict(variant=variant,name=name,method=method,
                                     fp32=fp32,fp64=fp64,light='',max_rgb='',psnr='',delta_db=''))
                    continue
                original.load(folder,name)
                for angle in (-1.15,-.45,.45,1.15):
                    def plane(scene, view):
                        img = scene.image((2048,2048),model=0,view=view,zoom=1.,light=angle)
                        return np.asarray(img,np.float32)
                    x = plane(opt,1)
                    error = np.max(np.abs(plane(original,1)-x))
                    psnr = -10*np.log10(np.mean(((x-plane(original,0))/255)**2,dtype=np.float64))
                    diff = psnr-reference[name,angle]
                    if error>1 or not abs(diff)<.001:
                        raise AssertionError((variant,name,angle,error,diff))
                    rows.append(dict(variant=variant,name=name,method=method,
                                     fp32=fp32,fp64=fp64,light=angle,max_rgb=error,
                                     psnr=psnr,delta_db=diff))
        opt.release()
    original.release()
    if ctx.error != 'GL_NO_ERROR':
        raise RuntimeError('GL validation failed')
    ctx.release()
    csv_out(out/'quality.csv',rows)
    print('Worst FP64',max(r['fp64'] for r in rows),
          'max dB drift',max(abs(r['delta_db'] or 0) for r in rows))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,required=True)
    validate(p.parse_args().out)
