"""Explore a frozen one-view selection rule in four new sphere views."""
import argparse
import csv
from pathlib import Path
from statistics import mean

import moderngl as gl
import numpy as np
import torch

from scripts.fit_cohort import DEFAULT
from scripts.cohort_data import names, groups
from viewer.profile import csv_out
from viewer.render import Renderer

VIEWS = ((-.90,.125,.125),(-.15,.375,-.125),(.65,.625,.25),(1.35,.875,-.25))


def check(root, partitions=None):
    torch.set_num_threads(2)
    folder = root/'results'
    with (folder/'diagnostics.csv').open() as f:
        picks = {r['material']:r['choice'] for r in csv.DictReader(f)}
    ctx = gl.create_standalone_context()
    qat = Renderer(ctx,'fast')
    bcf = Renderer(ctx,'bcf')
    axis = ((np.arange(512)+.5)/512-.5)*2/.90
    mask = axis[:,None]**2+axis[None,:]**2<1
    rows = []
    for n in names(partitions):
        for seed in (43,44):
            qat.load(root/'qat'/str(seed)/n/'qat4',n)
            bcf.load_bcf(root/'bcf'/str(seed)/n,256)
            for angle,u,v in VIEWS:
                def sphere(r,view=1):
                    img = r.image((512,512),model=1,view=view,zoom=.90,light=angle,pan=(u,v))
                    return np.asarray(img,np.float32)[mask]/255
                ref = sphere(qat,0)
                scores = {}
                for method,r in [('qat4',qat),('bcf',bcf)]:
                    mse = ((sphere(r)-ref)**2).mean(dtype=np.float64)
                    if not np.isfinite(mse) or mse<=0:
                        raise ValueError((n,seed,angle))
                    scores[method] = -10*np.log10(mse)
                rows.append(dict(material=n,seed=seed,angle=angle,u=u,v=v,pixels=int(mask.sum()),
                                 **scores,choice=picks[n],auto=scores[picks[n]]))
    if ctx.error!='GL_NO_ERROR':
        raise RuntimeError('OpenGL error')
    qat.release()
    bcf.release()
    ctx.release()
    csv_out(folder/'sphere.csv',rows)
    new = [n for n in names(partitions) if n not in groups()['pilot']]
    m = {k:np.array([mean(r[k] for r in rows if r['material']==n) for n in new])
         for k in ('qat4','bcf','auto')}
    best = np.maximum(m['qat4'],m['bcf'])
    print({k:v.mean() for k,v in m.items()},'hits',sum(m['auto']==best),'best',best.mean())
    for k in ('qat4','bcf'):
        diff = m['auto']-m[k]
        sims = np.random.default_rng(2026).choice(diff,(10000,len(diff))).mean(1)
        print(k,diff.mean(),np.percentile(sims,[2.5,97.5]))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=DEFAULT)
    check(p.parse_args().root)
