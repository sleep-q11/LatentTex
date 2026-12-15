"""Fit a single 256px LOD0 neural material. See research/2g for scope."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import torch

from scripts.cohort_data import ROOT
from scripts.fit_bcf import fit
from scripts.fit_qat import train
from src.material import load_maps
from src.prefit import describe, predict
from src.utils import load_yaml, select_device, write_json

MODEL = ROOT/'research/2g/ridge.json'


def encode(maps, out, method='prefit', seed=42, steps=None):
    """One source in memory, one fit and one decoder payload on disk."""
    start = perf_counter()
    delta = None
    if method == 'prefit':
        delta, method = predict(json.loads(MODEL.read_text()), describe(maps))
    if method not in ('qat4', 'bcf') or maps.shape != (1, 9, 256, 256):
        raise ValueError('Invalid codec or material')
    choose_s = perf_counter() - start
    cfg = load_yaml(ROOT/'configs'/('qat.yaml' if method=='qat4' else 'bcf.yaml'))
    cfg['materials'] = ['material']
    if steps is not None:  # benchmark warmup
        cfg.update(steps=steps, warmup=steps//2)
    device = select_device(cfg['device'])
    out.mkdir(parents=True, exist_ok=False)
    folder = out/str(seed)/'material'
    if method == 'qat4':
        train(cfg, [maps], seed, out, device, paired=False)
        folder = folder/'qat4'
    else:
        fit(cfg, maps.to(device), seed, out)
    torch.cuda.synchronize()
    elapsed = perf_counter() - start
    train_info = json.loads((out/str(seed)/'training.json').read_text())
    record = dict(method=method, seed=seed, predicted_delta=delta, choose_s=choose_s,
                  encode_s=elapsed, peak_mib=train_info['peak_mib'], steps=cfg['steps'],
                  payload=folder.relative_to(out).as_posix(),
                  bytes=sum(p.stat().st_size for p in folder.iterdir()))
    write_json(out/'encoding.json', record)
    return record


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('source', type=Path, help='Folder with Diffuse.jpg, nor_gl.jpg and arm.jpg')
    p.add_argument('out', type=Path, help='New output directory')
    p.add_argument('--method', choices=('prefit','qat4','bcf'), default='prefit')
    p.add_argument('--seed', type=int, default=42)
    args = p.parse_args()
    torch.set_num_threads(2)
    print(encode(load_maps(args.source, 256), args.out, args.method, args.seed))
