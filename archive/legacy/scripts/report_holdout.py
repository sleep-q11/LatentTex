"""Paired, asset-level comparisons with a frozen source-only selector."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean

import numpy as np

from scripts.cohort_data import names
from scripts.holdout import DEFAULT, PANEL, STUDY
from scripts.paired_check import diagnostics
from scripts.report_cohort import LIGHTS
from viewer.orbit_check import VIEWS
from viewer.profile import csv_out


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def collapse(lights, sphere, picks):
    diag = diagnostics(lights, PANEL)
    remaining = {(n, seed, *v) for n in names(PANEL) for seed in ('43','44') for v in VIEWS}
    for r in sphere:
        key = r['material'], r['seed'], float(r['angle']), float(r['u']), float(r['v'])
        if key not in remaining or not all(np.isfinite(float(r[m])) for m in ('qat4','bcf')):
            raise ValueError(f'Invalid sphere observation {key}')
        remaining.remove(key)
    if remaining or set(picks) != set(names(PANEL)):
        raise ValueError('Incomplete panel')
    rows = []
    for d in diag:
        n = d['material']
        for shape in ('plane', 'sphere'):
            scores = {}
            if shape == 'plane':
                for m in ('bc128','bc256'):
                    scores[m] = mean(float(r['psnr']) for r in lights if r['material']==n
                                     and r['method']==m and float(r['light']) in LIGHTS
                                     and float(r['light'])!=-.45)
            for m in ('qat4','bcf'):
                scores[m] = (d[m] if shape=='plane' else
                             mean(float(r[m]) for r in sphere if r['material']==n))
            top = max(scores['qat4'],scores['bcf'])
            rows.append(dict(material=n,shape=shape,choice=picks[n],preview=d['choice'],
                             **scores,prefit=scores[picks[n]],auto=scores[d['choice']],
                             oracle=top,regret=top-scores[picks[n]]))
    return rows


def summarize(rows):
    summary = []
    for shape in ('plane','sphere'):
        sub = [r for r in rows if r['shape']==shape]
        for m in ('qat4','bcf','auto','prefit','oracle','bc128','bc256'):
            if m not in sub[0]:
                continue
            a = np.array([r[m] for r in sub])
            gap = np.array([r['prefit'] for r in sub])-a
            samples = np.random.default_rng(2026).choice(gap,(10000,len(gap))).mean(1)
            lo,hi = np.percentile(samples,[2.5,97.5])
            summary.append(dict(shape=shape,method=m,psnr=a.mean(),prefit_minus=gap.mean(),
                                low=lo,high=hi,wins=int((gap>0).sum()),
                                optimal=sum(r[m]==r['oracle'] for r in sub) if m in ('auto','prefit') else ''))
    return summary


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, default=DEFAULT)
    folder = p.parse_args().root/'results'
    picks = json.loads((STUDY/'picks.json').read_text())
    rows = collapse(read(folder/'lights.csv'), read(folder/'sphere.csv'), picks)
    table = summarize(rows)
    for filename, records in [('selection.csv',rows), ('summary.csv',table)]:
        path = folder/filename
        if not path.exists():
            csv_out(path,records)
        elif read(path)!=[{k:str(row.get(k,'')) for k in records[0]} for row in records]:
            raise ValueError(f'Conflicting metrics in {path}')
    template = Path(__file__).with_name('cohort.html').read_text(encoding='utf8')
    page = [dict(r, group=g, delta=r['bcf']-r['qat4']) for r in rows if r['shape']=='plane'
            for g, members in PANEL.items() if r['material'] in members]
    html = template.replace('/*DATA*/',json.dumps(page))
    index = folder/'index.html'
    if index.exists():
        if index.read_text(encoding='utf8') != html:
            raise ValueError(f'Conflicting report in {index}')
    else:
        with index.open('x',encoding='utf8') as f:
            f.write(html)
    print((folder/'summary.csv').read_text())
