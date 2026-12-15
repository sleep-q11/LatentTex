"""Measure saved models vs BC blocks at reference centers and continuous UVs."""
import argparse
import csv
import hashlib
import json
from statistics import mean
from pathlib import Path

import torch

from models.material import sample, unit
from scripts.ablate_material import ROOT
from src.material import load_maps, restore, metrics, centers
from src import bcn


def filtered(tex, uv):
    x = sample(tex, uv)
    x[:, 3:6] = unit(x[:, 3:6])
    return x


@torch.no_grad()
def score(folder):
    manifest = json.loads((folder / 'manifest.json').read_text())
    cfg = manifest['config']
    torch.set_num_threads(2)
    size = cfg['size']
    uv = centers(size, 'cpu')
    probes = torch.rand(8192, 2, generator=torch.Generator().manual_seed(2026))
    rows = []
    for name in cfg['materials']:
        tex = load_maps(ROOT / 'data/processed/pbr' / name, size)
        if hashlib.sha256(tex.numpy().tobytes()).hexdigest() != manifest['inputs'][name]:
            raise ValueError(f'Changed source: {name}')
        ref = filtered(tex, uv)
        target = filtered(tex, probes)

        def evaluate(method, seed, nbytes, predict):
            rows.append(dict(material=name, method=method, seed=seed, bytes=nbytes,
                             **metrics(predict(uv), ref),
                             uv_loss=metrics(predict(probes), target)['loss']))

        for seed in cfg['seeds']:
            for method in ('ptq4', 'qat4', 'ptq8'):
                base = folder / str(seed) / name / method
                net, _ = restore(base, 'cpu')
                total = sum(p.stat().st_size for p in base.glob('*.ltx'))
                evaluate(method, seed, total+(base/'decoder.bin').stat().st_size, net)
        for width in (size//2, size):
            base = folder / 'bc' / name / str(width)
            bcn.encode(tex, width, base)
            dec = bcn.decode(base, width)
            total = sum((base/p).stat().st_size for p in bcn.MAPS)
            evaluate(f'bc{width}', '', total, lambda coords: filtered(dec, coords))

    with (folder/'scores.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    for method in dict.fromkeys(r['method'] for r in rows):
        subset = [r for r in rows if r['method'] == method]
        print(method, {k:round(mean(r[k] for r in subset), 8) for k in list(rows[0])[3:]})
    for key in ('loss', 'uv_loss', 'angle_deg', 'color_db'):
        a, b = [[r[key] for r in rows if r['method']==m] for m in ('ptq4', 'qat4')]
        print(key, 'QAT wins', sum(y>x if key=='color_db' else y<x for x,y in zip(a,b)), len(a))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--run', type=Path, default=ROOT/'outputs/runs/qat_v2')
    score(p.parse_args().run)
