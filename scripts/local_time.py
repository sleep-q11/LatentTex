"""A locally timed, signed residual from the endpoint ramp, with RTXNTC backing."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from scripts.rust_pca import SDK_HASH, decode, encode, load_decoded, pca, quantize, synthesize, write_surface
from scripts.weather_fit import read_source, split
from src.ntc import CLI, digest, save

BLOCK = 16


def tent(u, p):
    return np.minimum(u/p, (1-u)/(1-p))


def expand(grid, block, shape):
    if block == 0:
        return grid.item()
    return grid.repeat(block, axis=0).repeat(block, axis=1)[:shape[0], :shape[1]]


def pack(grid, block):
    """Block width byte (0 for one shared peak), two 1..15 peak codes per byte."""
    g = np.asarray(grid).ravel()
    if (not 0 <= block <= 255 or (block == 0 and g.size != 1)
            or not np.issubdtype(g.dtype, np.integer) or not np.all((1 <= g) & (g <= 15))):
        raise ValueError('Invalid block size or peak index')
    v = np.pad(g.astype('u1'), (0, g.size % 2))
    return np.r_[np.uint8(block), v[::2] | (v[1::2] << 4)]


def unpack(payload, shape):
    block = int(payload[0])
    h, w = ((s+block-1)//block for s in shape[:2]) if block else (1, 1)
    v = payload[1:]
    if len(v) != (h*w+1)//2:
        raise ValueError('Wrong number of peaks')
    codes = np.stack((v & 15, v >> 4), 1).ravel()[:h*w].reshape(h, w)
    if (codes == 0).any():
        raise ValueError('Zero peak')
    return codes, block


def phase_map(payload, shape):
    grid, block = unpack(payload, shape)
    return expand(grid.astype('f4')[:, :, None]/16, block, shape)


def fit_peaks(times, data, block=BLOCK):
    """Maximize projection energy. Each candidate eliminates D analytically."""
    if len(data) != len(times) or len(times) < 3 or min(np.diff(times)) <= 0 or block <= 0:
        raise ValueError('Need ordered times, matching data and a positive block size')
    u = np.asarray(times, dtype='f4')
    u = (u[1:-1]-u[0])/(u[-1]-u[0])
    a, b = data[0].astype('f4'), data[-1].astype('f4')
    r = data[1:-1] - (a + (b-a)*u[:, None, None, None])
    hats = tent(u[None, :], np.arange(1, 16, dtype='f4')[:, None]/16)
    norms = (hats**2).sum(1)
    h, w = a.shape[:2]
    gains = []
    for basis, norm in zip(hats, norms):
        proj = np.einsum('t,thwc->hwc', basis, r)
        gain = (proj*proj).sum(2)/norm
        rows = np.add.reduceat(gain, np.arange(0, h, block), axis=0, dtype='f8')
        gains.append(np.add.reduceat(rows, np.arange(0, w, block), axis=1))
    gains = np.asarray(gains)
    choices = {'fixed': pack([8], 0), 'global': pack([gains.sum((1, 2)).argmax()+1], 0),
               'local': pack(gains.argmax(axis=0)+1, block)}
    for method, payload in choices.items():
        # Refit per pixel, with only the time of the peak shared within a block.
        p = phase_map(payload, a.shape)
        d = np.zeros_like(a)
        denom = 0
        for t, err in zip(u, r):
            y = tent(t, p)
            d += y*err
            denom += y*y
        yield method, np.dstack((a, b, d/denom)).astype('f4'), payload


def trajectory(planes, span, payload):
    a, b, d = np.split(planes, 3, axis=2)
    p = phase_map(payload, a.shape)
    lo, hi = map(float, span)
    def predict(t):
        if not lo <= t <= hi:
            raise ValueError('Time out of range')
        u = (t-lo)/(hi-lo)
        return a + (b-a)*u + d*tent(u, p)
    return predict


def predictor(q, meta):
    x = q*meta['step'] + meta['lo']
    if 'peaks' not in meta:
        return lambda t: synthesize(x, meta, t)
    planes = x @ meta['basis'] + meta['mean']
    return trajectory(planes, meta['span'], meta['peaks'])


def designs(times, data, full_only=False):
    if not full_only:
        for name, x, payload in fit_peaks(times, data):
            yield name, x, dict(span=np.array([times[0], times[-1]], 'i4'), peaks=payload)
    yield 'full', np.concatenate(list(data), axis=2), dict(frames=np.array(times, 'i4'))


def fit(source, run, full_only=False, rate=7.5):
    info, data = read_source(source)
    pool, test, _ = split(info['times'])
    training = data[[info['times'].index(t) for t in pool]]
    run.mkdir(parents=True)
    save(run/'split.json', dict(info=info, pool=pool, test=test, cli=digest(CLI), block=BLOCK))
    print(source.name, pool, flush=True)
    for name, x, temporal in designs(pool, training, full_only):
        mu, basis, scores, energy = pca(x, 8)
        q, lo, step = quantize(scores)
        meta = dict(**temporal, mean=mu, basis=basis, lo=lo, step=step,
                    profile=np.array(info['model']+'-v1'), unit=np.array(info.get('unit','frame')))
        encode(run/name, q, rate, meta, steps=20000, seed=43)
        save(run/name/'energy.json', energy[:8].tolist())


def load_package(folder, verify=False):
    package = folder/'package'
    stats = json.loads((folder/'stats.json').read_text())
    if (stats['sha256'] != {p.name:digest(p) for p in package.iterdir()}
            or stats['bytes'] != sum(p.stat().st_size for p in package.iterdir())
            or (stats['steps'], stats['seed']) != (20000, 43)
            or stats['rate'] not in (7.5, 3.75)):
        raise ValueError(folder)
    with np.load(package/'curves.npz') as archive:
        meta = dict(archive)
    q = load_decoded(folder/'decoded', 4)
    if verify:
        with TemporaryDirectory(dir=folder) as temp:
            replay = decode(package, Path(temp)/'check')
            np.testing.assert_array_equal(q, replay)
    return stats, meta, q


def restore(package, time, out):
    with np.load(package/'curves.npz') as meta:
        q = decode(package, out/'decoded')
        x = predictor(q, meta)(time)
        write_surface(x, str(meta['profile']), out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    action = parser.add_subparsers(required=True, dest='action')
    fit_parser = action.add_parser('fit')
    fit_parser.add_argument('source', type=Path)
    fit_parser.add_argument('run', type=Path)
    fit_parser.add_argument('materials', nargs='+')
    fit_parser.add_argument('--full-only', action='store_true')
    fit_parser.add_argument('--rate', type=float, choices=(7.5, 3.75), default=7.5)
    restore_parser = action.add_parser('restore')
    restore_parser.add_argument('package', type=Path)
    restore_parser.add_argument('time', type=float)
    restore_parser.add_argument('out', type=Path)
    args = parser.parse_args()
    if digest(CLI) != SDK_HASH:
        raise ValueError('CLI version changed')
    if args.action == 'fit':
        for material in args.materials:
            fit(args.source/material, args.run/material, args.full_only, args.rate)
    else:
        restore(args.package, args.time, args.out)
