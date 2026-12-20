"""Estimate the rendered cost of each PCA channel from one RTXNTC round trip."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.eval_rust import GGX, SIDE, VIEWS, load, mask_for, quality
from scripts.rust_pca import (CLI, FRAMES, SDK_HASH, TRAIN, digest, encode, load_decoded,
                              maps, read_frame, save, synthesize)

BASE = 'k8_7.5'
RATE = 7.5
EXTRA_SEEDS = (17, 89)


def inputs(root):
    setup = json.loads((root/'setup.json').read_text())
    if digest(CLI) != SDK_HASH or setup['frames'] != FRAMES or any(
            digest(TRAIN/f) != v for f, v in setup['inputs'].items()):
        raise ValueError('Unexpected codec or training data')
    path = root/BASE
    load(path)  # verify package
    with np.load(path/'package/curves.npz') as z:
        meta = dict(z)
    q = np.dstack([np.array(Image.open(p).convert('RGBA')) for p in sorted(path.glob('map*.png'))])
    if q.shape != (1024, 1024, 8) or not np.array_equal(meta['frames'], FRAMES):
        raise ValueError('Expected the original eight PCA channels')
    return meta, q, load_decoded(path/'decoded', 4)


def rendered_cost(meta, q, decoded, ggx):
    """Inject one measured error map at a time, keeping other channels exact."""
    scores = q * meta['step'] + meta['lo']
    delta = decoded.astype('f4') - q
    masks = [mask_for(v, SIDE) for v in VIEWS]
    changes = []
    for j, f in enumerate(FRAMES):
        base = synthesize(scores, meta, f)
        exact = ggx.render(maps(base), VIEWS)
        from_source = ggx.render(maps(read_frame(TRAIN, f)), VIEWS)

        def mse(images):
            return [quality(r, im, m, perceptual=False)['mse']
                    for r, im, m in zip(exact, images, masks)]

        full = mse(ggx.render(maps(synthesize(scores + delta*meta['step'], meta, f)), VIEWS))
        frame = []
        for i, scale in enumerate(meta['step']):
            axis = meta['basis'][i, j*6:j*6+6] * scale
            frame.append(mse(ggx.render(maps(base + delta[:, :, i:i+1] * axis), VIEWS)))
        changes.append(dict(frame=f, isolated=frame, full=full, quantized_vs_source=mse(from_source)))
    return changes, np.mean(delta**2, axis=(0, 1), dtype='f8')


def scales(frames, code_mse):
    """Approximate the diagonal of relative image MSE per squared code error."""
    impact = np.array([r['isolated'] for r in frames])
    full = np.array([r['full'] for r in frames])
    share = (impact / np.maximum(full[:, None, :], 1e-12)).mean(axis=(0, 2))
    return share, share / np.maximum(code_mse, 1e-8)


def normalize(values):
    values = np.asarray(values, dtype='f8')
    w = np.clip(values / max(values.mean(), 1e-12), .1, 4.)
    return w / w.mean()


def screen(root, dest):
    meta, q, decoded = inputs(root)
    dest.mkdir(parents=True)
    ggx = GGX()
    changes, code_mse = rendered_cost(meta, q, decoded, ggx)
    share, cost = scales(changes, code_mse)
    candidates = dict(uniform=np.ones(len(cost)), pbr=normalize(meta['step']**2),
                      render=normalize(cost), soft=normalize(np.sqrt(cost)),
                      impact=normalize(share))
    print('isolated / full MSE', share.round(3), flush=True)
    save(dest/'probe.json', dict(views=VIEWS, code_mse=code_mse.tolist(), changes=changes,
         relative_cost=share.tolist(), weights={k:v.tolist() for k,v in candidates.items()}))
    for key, weights in candidates.items():
        if key != 'uniform':
            print(key, weights.round(3), flush=True)
            encode(dest/key, q, RATE, meta, weights=weights)
    masks = [mask_for(v, SIDE) for v in VIEWS]
    methods = {k:load(root/BASE if k == 'uniform' else dest/k)[1] for k in candidates}
    results = {k:[] for k in methods}
    for f in FRAMES:
        refs = ggx.render(maps(read_frame(TRAIN, f)), VIEWS)
        for name, fn in methods.items():
            outputs = ggx.render(maps(fn(f)), VIEWS)
            results[name].append([quality(r, a, m, perceptual=False)['psnr']
                                  for r, a, m in zip(refs, outputs, masks)])
    avg = {k:np.mean(v) for k,v in results.items()}
    print(avg, flush=True)
    save(dest/'screen.json', dict(frames=FRAMES, psnr=results, avg=avg, winner=max(avg, key=avg.get)))


def follow_up(root, dest):
    """Fit controls after locking weights. No evaluation frames are read."""
    meta, q, _ = inputs(root)
    selection = json.loads((dest/'screen.json').read_text())
    if selection['winner'] != 'impact':
        print('Replayed screen has a different winner. Keeping the published impact protocol.')
    weights = json.loads((dest/'probe.json').read_text())['weights']['impact']
    runs = [('uniform8', 8000, 43, None), ('impact32', 32000, 43, weights),
            ('uniform32', 32000, 43, None), ('uniform36', 36000, 43, None)]
    for seed in EXTRA_SEEDS:
        runs.extend([(f'uniform_{seed}', 4000, seed, None), (f'impact_{seed}', 4000, seed, weights)])
    for key, steps, seed, w in runs:
        encode(dest/key, q, RATE, meta, weights=w, steps=steps, seed=seed)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path)
    p.add_argument('dest', type=Path)
    p.add_argument('--controls', action='store_true')
    args = p.parse_args()
    (follow_up if args.controls else screen)(args.root, args.dest)
