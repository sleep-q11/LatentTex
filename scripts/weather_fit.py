"""Compress wet-to-dry material trajectories with the pinned RTXNTC CLI."""
import argparse
from itertools import combinations
import json
from pathlib import Path

import numpy as np

from scripts.rust_pca import SDK_HASH, encode, interpolate, pca, quantize
from src.ntc import CLI, digest, save


def read_source(folder):
    info = json.loads((folder/'info.json').read_text())
    if info['model']=='TS':
        src = folder/'linear.npy'
        # Fixed ranges across captures. Keep the published lobe exponent,
        # never reinterpret a fitted Sigma as GGX perceptual roughness.
        linear = np.load(src)
        kd, ks, sigma = linear[:,:,:,:3], linear[:,:,:,3], linear[:,:,:,4]
        info['out_of_range'] = {key:float(((a<0)|(a>cap)).mean()) for key,a,cap in
                                [('Kd',kd,1), ('Ks',ks,4), ('Sigma',sigma,1024)]}
        x = np.zeros((*kd.shape[:3],6),'f4')
        c = np.clip(kd,0,1)
        x[:,:,:,:3] = np.where(c<=.0031308,12.92*c,1.055*c**(1/2.4)-.055)
        x[:,:,:,3] = np.sqrt(ks.clip(0,4)/4)
        x[:,:,:,4] = np.log1p(sigma.clip(0,1024))/np.log(1025)
        data = np.rint(x*255).astype('u1')
    elif info['model']=='ggx':
        src = folder/'maps.npy'
        data = np.load(src)
    else:
        raise ValueError(info['model'])
    info['array_hash'] = digest(src)
    if data.dtype!=np.uint8 or data.shape!=(len(info['times']),info['size'],info['size'],6):
        raise ValueError(data.shape)
    return info, data


def split(times):
    if len(times)<9 or min(np.diff(times))<=0:
        raise ValueError('Need nine or more ordered times')
    pool = sorted(set(times[::2]) | {times[-1]})
    test = sorted(set(times)-set(pool))
    targets = np.linspace(times[0],times[-1],5)[1:-1]
    near = min(combinations(pool[1:-1],3), key=lambda v:sum((t-u)**2 for t,u in zip(v,targets)))
    return pool, test, [times[0],*near,times[-1]]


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
