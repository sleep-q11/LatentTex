"""Fit a small pixel-dependent trajectory decoder on frozen NVIDIA RTXNTC codes."""
import argparse
import json
from pathlib import Path
import shutil
from time import perf_counter

import numpy as np

from scripts.local_time import load_package
from scripts.rust_pca import SDK_HASH, decode, interpolate, write_surface
from scripts.weather_fit import read_source, split
from src.ntc import CLI, digest, save

VARIANTS = ('linear', 'fixed', 'absolute', 'motion')


def normalize(q, norm):
    return (q.reshape(-1, 8).astype('f4')-norm[0].astype('f4'))/norm[1].astype('f4')


def features(z, gates):
    g = gates.astype('f4')
    h = np.maximum(0, z @ g[:, :8].T + g[:, 8])
    return np.column_stack([np.ones(len(z), 'f4'), z, h])


def choose(z, target, variant):
    """Greedy least-squares reduction after projecting out linear features."""
    if variant == 'linear':
        return np.zeros((0, 9), 'f2')
    fixed = np.eye(8, 9, dtype='f2')
    if variant == 'fixed':
        return fixed
    if variant not in ('absolute', 'motion'):
        raise ValueError(variant)
    y = target.astype('f8')
    if variant == 'motion':
        y -= y.mean(axis=1, keepdims=True)
    y = y.reshape(len(y), -1)
    y -= y.mean(0)
    z = z.astype('f8')
    axes = np.linalg.svd((z-z.mean(0)).T @ y, full_matrices=False)[0]
    axes = np.column_stack([np.eye(8), axes])
    cuts = np.percentile(z @ axes, np.arange(10, 100, 10), axis=0)
    candidates = np.column_stack([np.tile(axes.T, (9, 1)), -cuts.ravel()]).astype('f2')
    x = features(z, candidates)
    # Schur complement on a small Gram matrix avoids storing many residual images.
    gram = x.T @ x
    cross = x.T @ y
    def project(i):
        v = gram[:, i].copy()
        if v[i] > 1e-9:
            v /= v[i]
            cross[:] -= np.outer(v, cross[i])
            gram[:] -= np.outer(v, gram[i])
        gram[:, i] = gram[i] = 0
        cross[i] = 0
    for i in range(9):
        project(i)
    selected = np.zeros_like(fixed)
    for j in range(8):
        norms = np.diag(gram)
        gain = np.sum(cross**2, axis=1)/np.maximum(norms, 1e-8)
        gain[norms < 1e-7*len(z)] = 0
        best = int(np.argmax(gain))
        if gain[best] < 1e-8:
            break
        selected[j] = candidates[best-9]
        project(best)
    return selected


def fit_table(q, training, variant):
    """Use only the training pool. Fit using already rounded normalization and gates."""
    if (training.ndim != 4 or training.shape[1:] != (*q.shape[:2], 6)
            or q.shape[-1] != 8 or len(training) < 2):
        raise ValueError('Expected eight latent channels and six material channels')
    norm = np.stack([q.mean((0, 1)), q.std((0, 1)).clip(min=1)]).astype('f2')
    z = normalize(q, norm)
    target = training.reshape(len(training), -1, 6).transpose(1, 0, 2)
    idx = np.random.default_rng(43).choice(len(z), min(16384,len(z)), replace=False)
    gates = choose(z[idx], target[idx], variant)
    x = features(z, gates).astype('f8')
    gram = x.T @ x
    gram[1:, 1:] += np.eye(x.shape[1]-1)*len(x)*1e-5
    cross = np.zeros((x.shape[1], len(training)*6))
    for i in range(0, len(x), 8192):
        block = target[i:i+8192].reshape(-1, len(training)*6)
        cross += x[i:i+8192].T @ block
    table = np.linalg.solve(gram, cross).T.reshape(len(training), 6, -1).astype('f2')
    if not np.isfinite(table).all():
        raise ValueError('Nonfinite trajectory weights')
    return dict(norm=norm, gates=gates, table=table)


def predictor(q, meta):
    frames = meta['frames']
    weights = meta['table'].astype('f4')
    x = features(normalize(q, meta['norm']), meta['gates'])
    def predict(t):
        w = interpolate(frames, weights, t)
        return (x @ w.T).reshape(*q.shape[:2], 6)
    return predict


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
