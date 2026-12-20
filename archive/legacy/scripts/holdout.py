"""Freeze source-only picks before fitting the two arms on a separate panel."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import torch
import yaml

from scripts.cohort_data import ROOT, DATA, audit, download, names
from src.material import load_maps
from src.prefit import FEATURES, describe, fit, predict
from viewer.profile import csv_out

STUDY = ROOT/'research/2g'
PIN = STUDY/'sources.json'
PANEL = yaml.safe_load((ROOT/'configs/holdout.yaml').read_text())
DEFAULT = ROOT/'outputs/runs/holdout12'


def freeze_or_check(path, value, freeze):
    if freeze:
        with path.open('x') as f:
            json.dump(value, f, indent=2, allow_nan=False)
    else:
        expected = json.loads(path.read_text())
        if value != expected:
            raise ValueError(f'Frozen data mismatch: {path}')


def prepare(freeze):
    torch.set_num_threads(2)
    old = audit()
    new = audit(PANEL, PIN)
    if set(old) & set(new):
        raise ValueError('Asset overlap')
    for key in ('Diffuse', 'nor_gl', 'arm'):
        if {v[key]['sha256'] for v in old.values()} & {v[key]['sha256'] for v in new.values()}:
            raise ValueError(f'Overlapping {key}')
    freeze_or_check(PIN, new, freeze)
    with (ROOT/'research/2f/measurements/assets.csv').open() as f:
        rows = list(csv.DictReader(f))
    if [r['material'] for r in rows] != names():
        raise ValueError('Unexpected training panel')
    feats = {n:describe(load_maps(DATA/n, 256)) for n in [*old, *new]}
    model = fit([feats[n] for n in old], [float(r['delta']) for r in rows])
    path = STUDY/'ridge.json'
    if freeze:
        freeze_or_check(path, model, True)
        csv_out(STUDY/'features.csv', [dict(material=n, **dict(zip(FEATURES, x)))
                                       for n,x in feats.items()])
    frozen = json.loads(path.read_text())
    for key in ('center', 'scale', 'beta', 'intercept'):
        np.testing.assert_allclose(model[key], frozen[key], atol=1e-7, rtol=1e-5)
    choices = {}
    for n in new:
        d, method = predict(frozen, feats[n])
        choices[n] = method
        print(n, method, round(d, 3))
    freeze_or_check(STUDY/'picks.json', choices, freeze)


def run(root):
    from scripts.fit_cohort import train
    from scripts.paired_check import diagnostics
    from viewer.cohort import evaluate
    from viewer.orbit_check import check
    train(root, PANEL, PIN)
    folder = root/'results'
    evaluate(root, folder, PANEL, PIN)
    with (folder/'lights.csv').open() as f:
        csv_out(folder/'diagnostics.csv', diagnostics(list(csv.DictReader(f)), PANEL))
    check(root, PANEL)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--fetch', action='store_true')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--freeze', action='store_true')
    mode.add_argument('--run', type=Path, nargs='?', const=DEFAULT)
    args = p.parse_args()
    if args.fetch:
        download(PANEL, 25)
    prepare(args.freeze)
    if args.run:
        run(args.run.resolve())
