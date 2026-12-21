"""Fit a small pixel-dependent trajectory decoder on frozen NVIDIA RTXNTC codes."""
import argparse
import json
from pathlib import Path
import shutil
from time import perf_counter

import numpy as np

from scripts.local_time import load_package
from src.adaptive import VARIANTS, choose, features, fit_table, normalize, predictor
from src.ntc import CLI, SDK_HASH, decode, digest, save
from src.surfaces import read_source, split, write_surface


def restore(package, t, out):
    q = decode(package, out/'decoded')
    with np.load(package/'curves.npz') as meta:
        write_surface(predictor(q,meta)(t), str(meta['profile']), out)


def fit(source, base, run):
    info, data = read_source(source)
    pool, test, _ = split(info['times'])
    training = data[[info['times'].index(t) for t in pool]]
    config = json.loads((base/'split.json').read_text())
    if (config['info'] != info or config['pool'] != pool or config['test'] != test
            or config['cli'] != SDK_HASH):
        raise ValueError('Input mismatch')
    stats, original, q = load_package(base/'full', verify=True)
    np.testing.assert_array_equal(original['frames'], pool)
    run.mkdir(parents=True)
    save(run/'split.json', config)
    print(source.name, 'base', stats['bytes'], flush=True)
    for variant in VARIANTS:
        start = perf_counter()
        model = fit_table(q, training, variant)
        seconds = perf_counter()-start
        folder = run/variant
        package = folder/'package'
        package.mkdir(parents=True)
        shutil.copyfile(base/'full/package/material.ntc', package/'material.ntc')
        np.savez(package/'curves.npz', **model, frames=original['frames'],
                 profile=original['profile'], unit=original['unit'])
        size = sum(p.stat().st_size for p in package.iterdir())
        save(folder/'stats.json',dict(bytes=size, fit_seconds=seconds,
             sha256={p.name:digest(p) for p in package.iterdir()}))
        print(variant, size, round(seconds, 3), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    action = parser.add_subparsers(required=True, dest='action')
    p = action.add_parser('fit')
    p.add_argument('source', type=Path)
    p.add_argument('base', type=Path)
    p.add_argument('run', type=Path)
    p.add_argument('materials', nargs='+')
    p = action.add_parser('restore')
    p.add_argument('package', type=Path)
    p.add_argument('time', type=float)
    p.add_argument('out', type=Path)
    args = parser.parse_args()
    if digest(CLI) != SDK_HASH:
        raise ValueError('CLI version changed')
    if args.action == 'fit':
        for material in args.materials:
            fit(args.source/material, args.base/material, args.run/material)
    else:
        restore(args.package, args.time, args.out)
