"""Measure the same interpolation problem before and after spatial compression."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean

import numpy as np
from PIL import Image

from scripts.local_time import BLOCK, designs, load_package, predictor, trajectory, unpack
from scripts.rust_pca import SDK_HASH, interpolate
from scripts.weather_eval import ANGLES, SHADER, Renderer, compare
from scripts.weather_fit import read_source, split
from src.ntc import CLI, digest, save


def diagnostic(error):
    # Measure squared jumps of the *error*, not of the material's natural texture.
    # Use the two immediate neighboring edges for the interior comparison.
    values = []
    for x in (error, error.swapaxes(1, 2)):
        i = np.arange(BLOCK, x.shape[1]-1, BLOCK)
        values.append([np.mean((x[:, i+j]-x[:, i+j-1])**2, dtype='f8') for j in (-1, 0, 1)])
    left, edge, right = np.mean(values, axis=0)
    return dict(edge_mse=edge, nearby_mse=(left+right)/2)


def evaluate(renderer, source, run):
    config = json.loads((run/'split.json').read_text())
    info, data = read_source(source)
    pool, test, _ = split(info['times'])
    if config != dict(info=info, pool=pool, test=test, cli=SDK_HASH, block=BLOCK):
        raise ValueError('Source or experiment changed')
    refs = dict(zip(info['times'], data))
    training = np.stack([refs[t] for t in pool])
    methods = {'raw_ends': lambda t:interpolate([pool[0],pool[-1]], [training[0],training[-1]], t),
               'raw_full': lambda t:interpolate(pool, training, t)}
    files = {}
    for name, x, temporal in designs(pool, training):
        folder = run/name
        stats, meta, decoded = load_package(folder, verify=True)
        if stats['rate'] != 7.5:
            raise ValueError('Incorrect rate for peak experiment')
        if str(meta['profile']) != info['model']+'-v1':
            raise ValueError('Shading model changed')
        for key, val in temporal.items():
            np.testing.assert_array_equal(meta[key], val)
        files[name] = dict(bytes=stats['bytes'], ntc=(folder/'package/material.ntc').stat().st_size,
                           seconds=stats['seconds'], sha256=stats['sha256'])
        if name != 'full':
            methods['raw_'+name] = trajectory(x, temporal['span'], temporal['peaks'])
            grid, block = unpack(meta['peaks'], decoded.shape)
            files[name].update(block=block, histogram=np.bincount(grid.ravel(),minlength=16)[1:].tolist(),
                               peak_bytes=meta['peaks'].nbytes)
        q = np.dstack([np.asarray(Image.open(folder/f'map{i:02d}.png')) for i in (0, 4)])
        methods['q8_'+name] = predictor(q, meta)
        methods[name] = predictor(decoded, meta)
    rows, scores = compare(renderer, info, refs, test, source.name, methods, diagnostic)
    for name in methods:
        subset = [r for r in rows if r['method']==name and r['group']=='test']
        for metric in ('edge','nearby'):
            scores[name][metric+'_rmse'] = np.sqrt(mean(r[metric+'_mse'] for r in subset))
    return rows, dict(source=info['source'], sha256=info['array_hash'], size=info['size'],
                      pool=pool, test=test, packages=files, scores=scores)


def report(source, run, dest, materials):
    if digest(CLI) != SDK_HASH:
        raise ValueError('CLI version changed')
    renderer = Renderer()
    records, rows = {}, []
    for name in materials:
        batch, records[name] = evaluate(renderer, source/name, run/name)
        rows.extend(batch)
    dest.mkdir(parents=True, exist_ok=True)
    save(dest/'summary.json',dict(angles=ANGLES, shader=digest(SHADER), cli=SDK_HASH, steps=20000,
         seed=43, rate=7.5, renderer=renderer.ctx.info['GL_RENDERER'], materials=records))
    with (dest/'scores.csv').open('x',newline='',encoding='utf8') as stream:
        writer = csv.DictWriter(stream,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('run', type=Path)
    parser.add_argument('dest', type=Path)
    parser.add_argument('materials', nargs='+')
    args = parser.parse_args()
    report(args.source, args.run, args.dest, args.materials)
