"""Joint PCA of per-pixel PBR trajectories, compressed by the unmodified RTXNTC CLI."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from src.ntc import CLI, digest, invoke, rgb, save

ROOT = Path('outputs/runs')
TRAIN = ROOT / 'ucl_rust_1k'
TEST = ROOT / 'ucl_rust_midpoints'
FRAMES = [0, 12, 25, 36, 43, 50, 65, 73, 99]
MID = [6, 18, 30, 39, 46, 57, 69, 86]
RANKS = (4, 8, 12)
RATES = (3.75, 7.5)
SDK_HASH = 'cb2353fc7e14a42d27399c700915d4cb303a2396ac90fdc800a5fd2d5cbfdb49'


def read_frame(root, f):
    d = root / f'{f:03d}'
    arm = rgb(d / 'arm.png')
    if not (arm[:, :, ::2] == 255).all():
        raise ValueError('This experiment assumes AO = metallic = 1')
    return np.dstack((rgb(d/'Diffuse.png'), rgb(d/'nor_gl.png')[:, :, :2], arm[:, :, 1]))


def maps(x):
    x = np.rint(np.clip(x, 0, 255)).astype('u1')
    arm = np.full_like(x[:, :, :3], 255)
    arm[:, :, 1] = x[:, :, 5]
    return [x[:, :, :3], x[:, :, 3:5], arm]


def pca(data, k):
    h, w, c = data.shape
    x = data.reshape(-1, c).astype('f4')
    mean = x.mean(0, dtype='f8').astype('f4')
    x -= mean
    # Only the small channel x time covariance needs an eigendecomposition.
    gram = sum(block.T @ block for block in np.array_split(x, 32))
    eig, vec = np.linalg.eigh(gram)
    basis = vec[:, ::-1][:, :k].T.copy()
    scores = (x @ basis.T).reshape(h, w, k)
    energies = eig[::-1].cumsum(dtype='f8')
    return mean, basis, scores, energies / energies[-1]


def quantize(scores):
    lo, hi = scores.min((0, 1)), scores.max((0, 1))
    step = np.maximum(hi - lo, 1e-7) / 255
    return np.rint((scores-lo)/step).clip(0, 255).astype('u1'), lo, step


def interpolate(frames, values, t):
    if not frames[0] <= t <= frames[-1]:
        raise ValueError('Time out of range')
    j = int(np.searchsorted(frames, t))
    if t == frames[j]:
        return values[j]
    u = float(t - frames[j-1]) / float(frames[j] - frames[j-1])
    return (1-u) * values[j-1] + u * values[j]


def synthesize(scores, meta, t):
    frames = meta['frames']
    mean = interpolate(frames, meta['mean'].reshape(-1, 6), t)
    curves = meta['basis'].reshape(scores.shape[2], len(frames), 6)
    basis = interpolate(frames, curves.transpose(1, 0, 2), t)
    return scores @ basis + mean


def decode(package, scratch):
    scratch.mkdir(parents=True, exist_ok=False)
    log, _ = invoke([package/'material.ntc', '-d', '--vk', '-D', '--no-dithering',
                     '-i', scratch/'maps', '-F', 'PNG'], scratch/'decode.log')
    if 'CoopVec [Y]' not in log:
        raise RuntimeError(log)
    channels = 4 if (package/'curves.npz').exists() else 3
    return load_decoded(scratch, channels)


def load_decoded(scratch, channels):
    files = sorted((scratch/'maps').glob('*.png'))
    # The CLI may use a palette PNG for a low-entropy image.
    return np.dstack([np.array(Image.open(p).convert('RGBA'))[:, :, :channels] for p in files])


def encode(path, x, rate, meta=None, *, weights=None, steps=4000, seed=43):
    if weights is not None:
        weights = np.asarray(weights, dtype=float)
        if weights.shape != (x.shape[2],) or not np.isfinite(weights).all() or (weights <= 0).any():
            raise ValueError('Need one positive loss scale per channel')
    path.mkdir(parents=True)
    textures = []
    group = 4 if meta is not None else 3
    for i in range(0, x.shape[2], group):
        name = f'map{i:02d}'
        Image.fromarray(x[:, :, i:i+group]).save(path/(name+'.png'), compress_level=1)
        textures.append(dict(name=name, fileName=name+'.png', isSRGB=meta is None and i==0,
                             channelSwizzle='RGBA'[:group]))
        if weights is not None:
            textures[-1]['lossFunctionScale'] = weights[i:i+group].tolist()
    save(path/'input.json', dict(textures=textures))
    package = path/'package'
    package.mkdir()
    if meta is not None:
        np.savez(package/'curves.npz', **meta)
    log, seconds = invoke([path/'input.json', '-c', '-g', '-b', rate, '-S', steps, '--randomSeed', seed,
                           '--stepsPerIteration', min(4000, steps), '--gdeflate', 'none', '-o', package/'material.ntc'],
                          path/'encode.log')
    decoded = decode(package, path/'decoded')
    if decoded.shape != x.shape:
        raise ValueError((x.shape, decoded.shape))
    stats = dict(bytes=sum(p.stat().st_size for p in package.iterdir()), seconds=seconds,
                 sha256={p.name:digest(p) for p in package.iterdir()}, rate=rate, steps=steps, seed=seed)
    save(path/'stats.json', stats)
    print(path.name, stats['bytes'], round(seconds, 2), flush=True)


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


def write_surface(x, profile, out):
    if profile == 'TS-v1':
        # Preserve the CAVE parameterization instead of fabricating a GGX normal map.
        codes = np.rint(x.clip(0, 255)).astype('f4') / 255
        rgb = codes[:, :, :3]
        kd = np.where(rgb<=.04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
        np.savez(out/'reflectance.npz', Kd=kd, Ks=4*codes[:, :, 3]**2,
                 Sigma=np.expm1(codes[:, :, 4]*np.float32(np.log(1025))))
        return
    if profile not in ('rust', 'ggx-v1'):
        raise ValueError(profile)
    base, xy, arm = maps(x)
    if profile == 'ggx-v1':
        arm[:, :, 2] = 0  # dielectric sand
    z = np.sqrt(np.maximum(0, 1 - ((xy/127.5 - 1)**2).sum(2)))
    normal = np.dstack((xy, np.rint(127.5*(1+z)).astype('u1')))
    for name, a in zip(('Diffuse', 'nor_gl', 'arm'), (base, normal, arm)):
        Image.fromarray(a).save(out/(name+'.png'))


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
