"""Evaluate locked encoders on new in-between times and unseen lighting."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean

import numpy as np
from PIL import Image

from scripts.eval_rust import GGX, SIDE, VIEWS, load, mask_for, metrics, quality
from scripts.rust_pca import (FRAMES, MID, ROOT, TRAIN, digest, interpolate, maps, read_frame,
                              save, synthesize)
from scripts.rust_weights import BASE, EXTRA_SEEDS, inputs

TEST = ROOT/'ucl_rust_quarters'
TIMES = [3, 9, 15, 22, 27, 33, 38, 41, 45, 48, 53, 61, 67, 71, 79, 93]
EXTRA = [('wave', -.95, 1, 0, 0, 2, .65, 0), ('sphere', .91, .94, -.18, -.16, 2, .65, 0)]
MAIN = ('uniform', 'impact', 'uniform8', 'uniform32', 'uniform36', 'impact32')
REPEATS = [f'{k}_{seed}' for seed in EXTRA_SEEDS for k in ('uniform', 'impact')]


def check_bakes():
    def info(path):
        return json.loads((path/'bake.json').read_text())
    baked = info(TEST)
    if (set(TIMES) & set(FRAMES + MID) or [r['frame'] for r in baked['frames']] != TIMES
            or info(TRAIN)['source_sha256'] != baked['source_sha256'] or baked['size'] != 1024):
        raise ValueError('Mismatched bakes or split')
    return {f'{t:03d}/{name}.png':digest(TEST/f'{t:03d}/{name}.png')
            for t in TIMES for name in ('Diffuse', 'nor_gl', 'arm')}


def methods(root, run):
    meta, q, _ = inputs(root)
    sizes, models, records = {}, {}, {}
    for k in [*MAIN, *REPEATS]:
        path = root/BASE if k == 'uniform' else run/k
        sizes[k], models[k] = load(path)
        record = json.loads((path/'stats.json').read_text())
        if record['sha256']['curves.npz'] != records.get('uniform', record)['sha256']['curves.npz']:
            raise ValueError('Unexpected change of PCA basis')
        records[k] = dict(dict(steps=4000, seed=43), **record)
    samples = [load(root/f'f{f:03d}') for f in FRAMES]
    files, decoded = zip(*samples)
    sizes.update(independent=sum(files), ends=files[0]+files[-1])
    models['independent'] = lambda t:interpolate(FRAMES, decoded, t)
    models['ends'] = lambda t:interpolate([FRAMES[0],FRAMES[-1]], [decoded[0],decoded[-1]], t)
    data = np.concatenate([read_frame(TRAIN, f) for f in FRAMES], 2)
    projection = (data-meta['mean']) @ meta['basis'].T
    quantized = q*meta['step'] + meta['lo']
    models['float8'] = lambda t:synthesize(projection, meta, t)
    models['u8'] = lambda t:synthesize(quantized, meta, t)
    return models, sizes, records


def change_mse(previous_error, current_error, mask):
    # (prediction_t - prediction_s) - (reference_t - reference_s) in 8-bit display units.
    delta = current_error.astype('f4') - previous_error
    return float(np.mean(delta[mask]**2, dtype='f8'))


def summary(rows, names, group, extra):
    out = {}
    for name in names:
        subset = [r for r in rows if r['method']==name and r['group']==group
                  and (r['view']>=len(VIEWS))==extra]
        if subset:
            out[name] = {k:mean(r[k] for r in subset)
                         for k in ('psnr','ssim','flip','color_db','angle_deg','rough_mae')
                         if subset[0].get(k) is not None}
    return out


def write_csv(path, rows):
    with path.open('x', newline='', encoding='utf8') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def evaluate(root, run, dest):
    hashes = check_bakes()
    models, sizes, records = methods(root, run)
    dest.mkdir(parents=True)
    ggx = GGX()
    views = VIEWS + EXTRA
    masks = [mask_for(v, SIDE) for v in views]
    rows, changes, last = [], [], {}
    previous = None
    for f in sorted(FRAMES + TIMES):
        folder = dest/f'{f:03d}'
        folder.mkdir()
        group = 'fit' if f in FRAMES else 'test'
        target = maps(read_frame(TRAIN if group=='fit' else TEST, f))
        refs = ggx.render(target, views)
        for i, img in enumerate(refs):
            if i < len(VIEWS):
                Image.fromarray(img).save(folder/f'ref_{i}.png', compress_level=1)
        for key, predict in models.items():
            mat = maps(predict(f))
            repeat = key in REPEATS
            attrs = {} if repeat else metrics(target, mat)
            for i, img in enumerate(ggx.render(mat, VIEWS if repeat else views)):
                primary = i < len(VIEWS)
                scores = quality(refs[i], img, masks[i], device='cuda', perceptual=primary and not repeat)
                rows.append(dict(group=group, frame=f, method=key, view=i, **scores, **attrs))
                if not primary or repeat:
                    continue
                if key in sizes:
                    Image.fromarray(img).save(folder/f'{key}_{i}.png', compress_level=1)
                err = img.astype('i2') - refs[i]
                if previous is not None:
                    changes.append(dict(start=previous, end=f, method=key, view=i,
                                        mse=change_mse(last[key,i], err, masks[i])))
                last[key,i] = err
        previous = f
        print(group, f, flush=True)
    write_csv(dest/'scores.csv', rows)
    write_csv(dest/'changes.csv', changes)
    change_rmse = {k:np.sqrt(mean(r['mse'] for r in changes if r['method']==k))
                   for k in models if k not in REPEATS}
    report = dict(bytes=sizes, encodes=records, views=views, hashes=hashes,
                  renderer=ggx.ctx.info['GL_RENDERER'], change_rmse=change_rmse,
                  fit=summary(rows, models, 'fit', False), test=summary(rows, models, 'test', False),
                  relit=summary(rows, models, 'test', True))
    save(dest/'summary.json', report)
    for key, stats in report['test'].items():
        print(key, '%.3f' % stats['psnr'], stats.get('flip',''))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path)
    p.add_argument('run', type=Path)
    p.add_argument('dest', type=Path)
    args = p.parse_args()
    evaluate(args.root, args.run, args.dest)
