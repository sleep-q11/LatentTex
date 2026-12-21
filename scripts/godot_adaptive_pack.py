"""Build paired Godot packages, sharing NTC payloads within each rate."""
import argparse
import json
from pathlib import Path
import shutil

import numpy as np

from scripts.eval_time_gates import table
from scripts.godot_pack import cooked_channels, package, pca_table
from scripts.local_time import load_package
from scripts.rust_pca import SDK_HASH
from scripts.weather_fit import read_source, split
from src.ntc import CLI, digest, save


MATERIALS = ('wood','rock','sand','brick','paint','cement','agedwood','leather')
MODES = ('base_hi','gate_hi','base_lo','gate_lo')


def gate_table(meta):
    """Store FP16 normalization, eight spatial projections and 26 vec4s per knot."""
    norm, gates, frames = meta['norm'], meta['gates'], meta['frames']
    weights = meta['table']
    if (norm.shape != (2,8) or gates.shape != (8,9) or weights.shape != (len(frames),6,17)
            or frames[0] != 0 or np.any(np.diff(frames)<=0) or (norm[1]<=0).any()
            or not all(np.isfinite(x).all() for x in (weights,norm,gates))):
        raise ValueError('Unexpected time decoder')
    params = np.concatenate([norm.ravel(), gates[:,:8].ravel(), gates[:,8]]).astype('<f2')
    rows = np.column_stack((weights[:,:,1:].reshape(len(frames),96),
                            np.pad(weights[:,:,0], ((0,0),(0,2))))).astype('<f2')
    chunks = [np.float32(t/frames[-1]).tobytes()+row.tobytes()
              for t,row in zip(frames,rows,strict=True)]
    return params.tobytes(), b''.join(chunks)


def build(root, out):
    if digest(CLI)!=SDK_HASH:
        raise ValueError('Unexpected RTXNTC SDK')
    out.mkdir(parents=True)
    assets, tests = [], {}
    for name in MATERIALS:
        info, x = read_source(root/'weather_sources'/name)
        ts = info['model']=='TS'
        times = info['times']
        pool,test,_ = split(times)
        tests[name] = [times[0], *test, times[-1]]
        assets.append(dict(id=name,size=info['size'],ts=ts,duration=times[-1]))
        ref = out/'reference'/name
        ref.mkdir(parents=True)
        for t in tests[name]:
            a,b = cooked_channels(x[times.index(t)],ts)
            (ref/f'{t}.bin').write_bytes(a.tobytes()+b.tobytes())
        for suffix, tag, rate in [('v1','hi',7.5),('low','lo',3.75)]:
            base = root/('local_time_'+suffix)/name
            if json.loads((base/'split.json').read_text())['info']!=info:
                raise ValueError('Changed source')
            stats, original, _ = load_package(base/'full')
            if (stats['rate']!=rate or original['frames'].tolist()!=pool or
                    original['profile']!=info['model']+'-v1'):
                raise ValueError('Wrong base model')
            _, motion = table(root/('time_gates_'+suffix)/name/'motion',
                              stats['sha256']['material.ntc'],pool,info['model'])
            params, curves = gate_table(motion)
            for kind in ['base','gate']:
                dest = out/'bundles'/(kind+'_'+tag)/name
                dest.mkdir(parents=True)
                shutil.copyfile(base/'full/package/material.ntc',dest/'material.ntc')
                if kind=='gate':
                    (dest/'gates.bin').write_bytes(params)
                (dest/'curve.bin').write_bytes(curves if kind=='gate' else pca_table(original))
    save(out/'reference/test.json',tests)
    sizes = {k:package(out,k,assets) for k in MODES}
    save(out/'sizes.json',sizes)
    print({k:v['bytes'] for k,v in sizes.items()})


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('--root',type=Path,default=Path('outputs/runs'))
    args = p.parse_args()
    build(args.root, args.out)
