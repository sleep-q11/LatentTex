"""Conventional full-size BC7, BC5, BC7 LOD0 baseline for 2N."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

import numpy as np

from scripts.native4k import encode
from scripts.ntc_fit import GROUPS,KEYS,OUT,source,digest,save


def build(args):
    out,g,n = args
    d = out/'bc'/g/n
    if (d/'stats.json').exists():
        return
    d.mkdir(parents=True,exist_ok=True)
    t0 = perf_counter()
    inputs = {}
    for k,a in zip(KEYS,source(n)):
        h,w = a.shape[:2]
        side = max(h,w)
        data = np.pad(a,((0,side-h),(0,side-w),(0,0)),mode='edge')
        if k=='nor_gl':
            data = data[...,:2]
        import hashlib
        inputs[k] = hashlib.sha256(data.tobytes()).hexdigest()
        (d/(k+'.bc')).write_bytes(encode(data))
    paths = sorted(d.glob('*.bc'))
    stats = dict(bytes=sum(f.stat().st_size for f in paths),seconds=perf_counter()-t0,
                 inputs=inputs,hashes={f.name:digest(f) for f in paths})
    save(d/'stats.json',stats)
    print(n,stats['bytes'],round(stats['seconds'],2),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    args = p.parse_args()
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(build,[(args.out,g,k) for g,group in GROUPS.items() for k in group]))
