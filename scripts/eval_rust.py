"""Evaluate saved PBR sequences. No hidden frames participate in choosing ranks."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean

import numpy as np
from PIL import Image

from scripts.rust_pca import (FRAMES, MID, RANKS, RATES, TEST, TRAIN, digest,
                              interpolate, load_decoded, maps, read_frame, save, synthesize)
from src.view_metrics import mask_for, quality
from src.ggx import GGX, SIDE, metrics

VIEWS = [('plane', .14, 1, 0, 0, 1.5, 1, 0), ('sphere', -.6, .97, .2, .1, 1.5, 1, 0),
         ('plane', 1.25, 1, 0, 0, 1.5, 1, 0)]


def load(root):
    stats = json.loads((root/'stats.json').read_text())
    package = root/'package'
    if stats['sha256'] != {f.name:digest(f) for f in package.iterdir()}:
        raise ValueError(package)
    if (package/'curves.npz').exists():
        with np.load(package/'curves.npz') as archive:
            meta = dict(archive)
        q = load_decoded(root/'decoded', 4)
        x = q*meta['step'] + meta['lo']
        return stats['bytes'], lambda t: synthesize(x, meta, t)
    return stats['bytes'], load_decoded(root/'decoded', 3).astype('f4')


def evaluate(root, dest):
    dest.mkdir(parents=True)
    setup = json.loads((root/'setup.json').read_text())
    if setup['frames'] != FRAMES or any(digest(TRAIN/f)!=v for f,v in setup['inputs'].items()):
        raise ValueError('Training data changed')
    samples = [load(root/f'f{f:03d}') for f in FRAMES]
    files, decoded = zip(*samples)
    # Timeline for independent packages is implicit in their numeric filenames.
    sizes = {'independent':sum(files), 'ends':files[0]+files[-1]}
    methods = {'independent':lambda t:interpolate(FRAMES, decoded, t),
               'ends':lambda t:interpolate([FRAMES[0],FRAMES[-1]], [decoded[0],decoded[-1]], t)}
    for rate in RATES:
        for k in RANKS:
            key = f'k{k}_{rate}'
            sizes[key], methods[key] = load(root/key)
    with np.load(root/f'k{max(RANKS)}_{RATES[0]}'/'package'/'curves.npz') as archive:
        params = dict(archive)
    reference = {f:read_frame(TRAIN, f) for f in FRAMES}
    trajectories = np.concatenate(list(reference.values()), axis=-1).astype('f4')
    projection = (trajectories - params['mean']) @ params['basis'].T
    del trajectories
    for k in RANKS:
        methods[f'float{k}'] = lambda t,k=k:synthesize(
            projection[:, :, :k], dict(params, basis=params['basis'][:k]), t)
    ggx = GGX()
    masks = [mask_for(v, SIDE) for v in VIEWS]
    rows = []
    summary = {}
    for group, times in [('fit', FRAMES), ('test', MID)]:
        results = {}
        for f in times:
            target = maps(reference[f] if group=='fit' else read_frame(TEST, f))
            actual = ggx.render(target, VIEWS)
            folder = dest/f'{f:03d}'
            folder.mkdir()
            for i,img in enumerate(actual):
                Image.fromarray(img).save(folder/f'ref_{i}.png', compress_level=1)
            for name, predict in methods.items():
                mat = maps(predict(f))
                attrs = metrics(target, mat)
                for i,img in enumerate(ggx.render(mat, VIEWS)):
                    scores = quality(actual[i], img, masks[i], device='cuda')
                    rows.append(dict(group=group,frame=f,method=name,view=i,**scores,**attrs))
                    if name in sizes:
                        Image.fromarray(img).save(folder/f'{name}_{i}.png', compress_level=1)
            print(group, f, flush=True)
        for name in methods:
            subset = [r for r in rows if r['group']==group and r['method']==name]
            results[name] = {k:mean(r[k] for r in subset)
                             for k in ['psnr','ssim','flip','color_db','angle_deg','rough_mae']}
        summary[group] = results
        if group=='fit':
            chosen = [max([f'k{k}_{r}' for k in RANKS], key=lambda key:results[key]['psnr']) for r in RATES]
            save(dest/'selection.json', dict(chosen=chosen, scores=results))
            print('Selected', chosen, flush=True)
    with (dest/'scores.csv').open('x',newline='',encoding='utf8') as stream:
        writer = csv.DictWriter(stream,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    save(dest/'summary.json', dict(bytes=sizes, chosen=chosen, views=VIEWS,
         raw_bytes=setup['raw_bytes'], renderer=ggx.ctx.info['GL_RENDERER'], **summary))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('--dest',type=Path)
    args=parser.parse_args()
    evaluate(args.root,args.dest or args.root/'eval')
