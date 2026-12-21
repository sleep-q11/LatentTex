"""Compress wet-to-dry material trajectories with the pinned RTXNTC CLI."""
import argparse
from pathlib import Path

import numpy as np

from src.ntc import CLI, SDK_HASH, digest, encode, save
from src.surfaces import read_source, split
from src.trajectory import interpolate, pca, quantize


def adaptive(training, count=5):
    pool = sorted(training)
    knots = [pool[0],pool[-1]]
    while len(knots)<count:
        def error(t):
            x = interpolate(knots,[training[k] for k in knots],t)
            return np.mean((x.astype('f4')-training[t])**2, dtype='f8')
        knots.append(max([t for t in pool if t not in knots],key=error))
        knots.sort()
    return knots


def fit(source, out):
    info, data = read_source(source)
    times = info['times']
    pool,test,even = split(times)
    training = {t:data[times.index(t)] for t in pool}
    anchors = dict(ends=[times[0],times[-1]], five=even,
                   adaptive=adaptive(training), full=pool)
    out.mkdir(parents=True)
    print(source.name, anchors, flush=True)
    save(out/'split.json',dict(info=info, test=test, anchors=anchors, cli=digest(CLI)))
    for key in ('full','five','adaptive'):
        ts = anchors[key]
        mean, basis, scores, energy = pca(np.concatenate([training[t] for t in ts], axis=2),8)
        q,lo,step = quantize(scores)
        meta = dict(frames=np.array(ts,'i4'), mean=mean, basis=basis, lo=lo, step=step,
                    profile=np.array(info['model']+'-v1'), unit=np.array(info.get('unit','frame')))
        encode(out/key, q, 7.5, meta, steps=20000)
        save(out/key/'energy.json', energy[:8].tolist())
    for t in even:
        encode(out/f't{t}',training[t],3.75)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('materials',nargs='+')
    args = p.parse_args()
    if digest(CLI)!=SDK_HASH:
        raise ValueError('CLI version changed')
    for name in args.materials:
        fit(args.source/name,args.out/name)
