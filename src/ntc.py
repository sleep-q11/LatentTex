"""File IO and command-line adapter for the pinned NVIDIA RTXNTC binary."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

import numpy as np
from PIL import Image

SDK = Path('outputs/runs/ntc_sdk/official')
CLI = SDK/'bin/windows-x64/ntc-cli.exe'


SDK_HASH = 'cb2353fc7e14a42d27399c700915d4cb303a2396ac90fdc800a5fd2d5cbfdb49'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path,obj):
    with path.open('x',encoding='utf8') as f:
        json.dump(obj,f,indent=2,allow_nan=False)
        f.write('\n')


def rgb(path):
    with Image.open(path) as im:
        return np.array(im.convert('RGB'))


def invoke(args,log):
    start = time.perf_counter()
    proc = subprocess.run([str(CLI),*map(str,args)],stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT,encoding='utf8',errors='replace')
    log.write_text(proc.stdout,encoding='utf8')
    if proc.returncode:
        raise RuntimeError(proc.stdout[-1000:])
    return proc.stdout,time.perf_counter()-start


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
