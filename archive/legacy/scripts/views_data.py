"""Prepare, verify and fit the separate 2I panel using 2H's fixed BCn search."""
import argparse
import json
from pathlib import Path

import moderngl as gl
import torch
import yaml

from scripts.cohort_data import DATA, ROOT, KEYS, audit, download, names
from scripts.fit_cohort import train
from scripts.holdout import PANEL as OLD, PIN as OLD_PIN
from src.allocation import CAP, save_selected, select
from src.material import load_maps
from viewer.allocate import PREVIEW, package, render, search, error
from viewer.profile import csv_out
from viewer.render import Renderer

STUDY = ROOT/'research/2i'
PIN = STUDY/'sources.json'
PANEL = yaml.safe_load((ROOT/'configs/views_panel.yaml').read_text())
OUT = ROOT/'outputs/runs/views12_clean'


def verify(freeze=False):
    new = audit(PANEL,PIN)
    old = {**audit(),**audit(OLD,OLD_PIN)}
    def hashes(panel):
        return {r[k]['sha256'] for r in panel.values() for k in KEYS}
    if set(new)&set(old) or hashes(new)&hashes(old) or len(new)!=12:
        raise ValueError('Expected 12 independent materials')
    if freeze:
        with PIN.open('x') as f:
            json.dump(new,f,indent=2)
    if not PIN.is_file():
        raise ValueError('Missing source pin')


def allocate(root):
    ctx = gl.create_standalone_context()
    r = Renderer(ctx,'fast')
    picks = []
    for n in names(PANEL):
        path = root/n
        path.mkdir()
        r.load(package(root,n,'qat4',42),n)
        ref = render(r,'plane',PREVIEW,ref=True)
        rows,cache,enc,total = search(r,load_maps(DATA/n,256),ref,n,path)
        csv_out(path/'search.csv',rows)
        best = select(rows,CAP)
        if not 0<best['mse']<1 or len({r['mse'] for r in rows})<2:
            raise ValueError('Degenerate BC search: '+n)
        save_selected(cache,best,path/'adaptive')
        r.load_bc(path/'adaptive')
        if error(render(r,'plane',PREVIEW),ref)!=best['mse']:
            raise ValueError('BC package failed readback: '+n)
        picks.append(dict(encode_s=enc,total_s=total,**best))
        print(n,round(total,2),flush=True)
    if ctx.error!='GL_NO_ERROR':
        raise RuntimeError('Invalid BC search')
    csv_out(root/'picks.csv',picks)
    r.release()
    ctx.release()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--fetch',action='store_true')
    p.add_argument('--freeze',action='store_true')
    p.add_argument('--train',type=Path,nargs='?',const=OUT)
    args = p.parse_args()
    if args.fetch:
        download(PANEL,23)
    verify(args.freeze)
    if args.train:
        torch.set_num_threads(2)
        root = args.train.resolve()
        train(root,PANEL,PIN)
        allocate(root)
