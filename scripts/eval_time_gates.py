"""Same decoded pixels, five different time-dependent reconstruction tables."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from scripts.local_time import load_package, predictor as full_predictor
from scripts.time_gates import VARIANTS, predictor
from scripts.weather_eval import ANGLES, SHADER, Renderer, compare
from scripts.weather_fit import read_source, split
from src.ntc import digest, save


def table(folder, ntc_hash, frames, model):
    stats = json.loads((folder/'stats.json').read_text())
    files = list((folder/'package').iterdir())
    if (stats['sha256'] != {p.name:digest(p) for p in files}
            or stats['sha256']['material.ntc'] != ntc_hash
            or stats['bytes'] != sum(p.stat().st_size for p in files)):
        raise ValueError('Mismatched package')
    with np.load(folder/'package/curves.npz') as archive:
        meta = dict(archive)
    np.testing.assert_array_equal(meta['frames'], frames)
    if meta['profile'] != model+'-v1':
        raise ValueError('Mismatched material')
    return stats, meta


def evaluate(renderer, source, base, run):
    info, data = read_source(source)
    pool, test, _ = split(info['times'])
    config = json.loads((run/'split.json').read_text())
    if info != config['info'] or pool != config['pool'] or test != config['test']:
        raise ValueError('Source changed')
    stats, original, q = load_package(base/'full', verify=True)
    files = {'full':stats}
    methods = {'full':full_predictor(q, original)}
    for variant in VARIANTS:
        files[variant], model = table(run/variant, stats['sha256']['material.ntc'], pool, info['model'])
        methods[variant] = predictor(q, model)
    refs = dict(zip(info['times'], data))
    rows, scores = compare(renderer, info, refs, test, source.name, methods)
    return rows, dict(source=info['source'], sha256=info['array_hash'], size=info['size'],
                      pool=pool, test=test, packages=files, scores=scores)


def report(source, base, run, dest, materials):
    renderer = Renderer()
    records, rows = {}, []
    for name in materials:
        batch, records[name] = evaluate(renderer, source/name, base/name, run/name)
        rows.extend(batch)
    dest.mkdir(parents=True, exist_ok=True)
    save(dest/'summary.json',dict(angles=ANGLES, shader=digest(SHADER),
         renderer=renderer.ctx.info['GL_RENDERER'], materials=records))
    with (dest/'scores.csv').open('x',newline='',encoding='utf8') as stream:
        writer = csv.DictWriter(stream,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('base', type=Path)
    parser.add_argument('run', type=Path)
    parser.add_argument('dest', type=Path)
    parser.add_argument('materials', nargs='+')
    args = parser.parse_args()
    report(args.source, args.base, args.run, args.dest, args.materials)
