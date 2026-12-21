"""Joint PCA of per-pixel PBR trajectories, compressed by the unmodified RTXNTC CLI."""
import argparse
import json
from pathlib import Path

import numpy as np

from src.trajectory import interpolate, pca, quantize, synthesize
from src.ntc import CLI, SDK_HASH, decode, digest, encode, load_decoded, rgb, save
from src.surfaces import maps, write_surface

ROOT = Path('outputs/runs')
TRAIN = ROOT / 'ucl_rust_1k'
TEST = ROOT / 'ucl_rust_midpoints'
FRAMES = [0, 12, 25, 36, 43, 50, 65, 73, 99]
MID = [6, 18, 30, 39, 46, 57, 69, 86]
RANKS = (4, 8, 12)
RATES = (3.75, 7.5)


def read_frame(root, f):
    d = root / f'{f:03d}'
    arm = rgb(d / 'arm.png')
    if not (arm[:, :, ::2] == 255).all():
        raise ValueError('This experiment assumes AO = metallic = 1')
    return np.dstack((rgb(d/'Diffuse.png'), rgb(d/'nor_gl.png')[:, :, :2], arm[:, :, 1]))


def fit(out):
    if digest(CLI) != SDK_HASH:
        raise ValueError('CLI version changed')
    out.mkdir(parents=True)
    data = np.concatenate([read_frame(TRAIN, f) for f in FRAMES], axis=2)
    mean, basis, scores, energy = pca(data, max(RANKS))
    q, lo, step = quantize(scores)
    print('PCA cumulative variance', energy[:12], flush=True)
    save(out/'setup.json', dict(frames=FRAMES, cli=digest(CLI), energy=energy.tolist(),
         raw_bytes=data.nbytes, inputs={p.relative_to(TRAIN).as_posix():digest(p)
         for f in FRAMES for p in (TRAIN/f'{f:03d}').glob('*.png') if p.stem in ('Diffuse','nor_gl','arm')}))
    for rate in RATES:
        for k in RANKS:
            meta = dict(frames=np.array(FRAMES, 'i4'), mean=mean, basis=basis[:k], lo=lo[:k], step=step[:k])
            encode(out/f'k{k}_{rate}', q[:, :, :k], rate, meta)
    for f, x in zip(FRAMES, np.split(data, len(FRAMES), axis=2)):
        encode(out/f'f{f:03d}', x, RATES[0])


def restore(package, frame, out):
    out.mkdir(parents=True)
    q = decode(package, out/'decoded')
    with np.load(package/'curves.npz') as meta:
        x = synthesize(q*meta['step'] + meta['lo'], meta, frame)
        write_surface(x, str(meta.get('profile','rust')), out)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--package', type=Path)
    parser.add_argument('--frame', type=float)
    args = parser.parse_args()
    if args.package and args.frame is not None:
        restore(args.package, args.frame, args.out)
    elif args.package or args.frame is not None:
        parser.error('Use --package and --frame together')
    else:
        fit(args.out)
