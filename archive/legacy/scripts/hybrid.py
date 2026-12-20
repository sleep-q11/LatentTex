"""Post-hoc 2H preview rule. Score only after freezing the choice."""
import argparse
from pathlib import Path

import numpy as np

from viewer.allocate import OUT, PANELS, PREVIEW, ROOT, read
from viewer.profile import csv_out


def decide(auto, neural_db, bc_db):
    if auto not in ('qat4','bcf') or not np.isfinite([neural_db,bc_db]).all():
        raise ValueError('Invalid preview')
    return auto if neural_db-bc_db>1. else 'adaptive'


def choices(out):
    picks = {r['material']:r for r in read(out/'picks.csv') if r['method']=='adaptive'}
    rows = []
    for tag,_,names in PANELS:
        lights = read(ROOT/'research'/tag/'measurements/lights.csv')
        for name in names:
            p = picks[name]
            auto = p['auto']
            neural, = [float(r['psnr']) for r in lights if r['material']==name and r['seed']=='42'
                       and r['method']==auto and float(r['light'])==PREVIEW]
            bc = -10*np.log10(float(p['mse']))
            rows.append(dict(material=name,auto=auto,neural_db=neural,bc_db=bc,
                             selected=decide(auto,neural,bc)))
    return rows


def results(rows, selected):
    by_name = {r['material']:r['selected'] for r in selected}
    for r in rows:
        m = by_name[r['material']]
        r['hybrid'] = r[m]
        r['hybrid_bytes'] = r[m+'_bytes']
    stats = []
    for shape in ('plane','sphere'):
        data = [r for r in rows if r['shape']==shape]
        for baseline in ('auto','adaptive'):
            a = np.array([float(r['hybrid']) for r in data])
            delta = a - [float(r[baseline]) for r in data]
            boot = np.random.default_rng(2026).choice(delta,(10000,len(a))).mean(1)
            lo,hi = np.percentile(boot,[2.5,97.5])
            stats.append(dict(shape=shape,baseline=baseline,psnr=a.mean(),delta=delta.mean(),
                              low=lo,high=hi,wins=int((delta>0).sum()),losses=int((delta<0).sum()),
                              bytes=np.mean([int(r['hybrid_bytes']) for r in data])))
    return stats


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    out = p.parse_args().out
    picks = choices(out)
    csv_out(out/'hybrid.csv',picks)
    rows = read(out/'quality.csv')
    stats = results(rows,picks)
    csv_out(out/'hybrid_stats.csv',stats)
    print((out/'hybrid_stats.csv').read_text())
