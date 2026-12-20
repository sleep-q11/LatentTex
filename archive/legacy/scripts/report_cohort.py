"""Asset-level statistics. Repeated light directions and seeds are paired within a material."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean
import numpy as np

from scripts.cohort_data import groups
from scripts.fit_cohort import DEFAULT
from viewer.profile import csv_out

METHODS = ('bc128','qat4','bcf','bc256')
LIGHTS = (-1.15,-.45,.45,1.15)


def aggregate(rows, partitions):
    by_key = {}
    for row in rows:
        key = row['material'],row['method'],row['seed'],float(row['light'])
        score = float(row['psnr'])
        if key in by_key or not np.isfinite(score):
            raise ValueError(f'Invalid or duplicate observation: {key}')
        by_key[key] = score
    assets = []
    for group,items in partitions.items():
        for name in items:
            scores = {}
            for method in METHODS:
                seeds = ('42','43','44') if method in ('qat4','bcf') else ('',)
                try:
                    scores[method] = mean(by_key.pop((name,method,s,a)) for s in seeds for a in LIGHTS)
                except KeyError as e:
                    raise ValueError(f'Missing observation {e}') from e
            assets.append(dict(material=name,group=group,**scores,
                delta=scores['bcf']-scores['qat4'], q_vs_bc=scores['qat4']-scores['bc128'],
                f_vs_bc=scores['bcf']-scores['bc128']))
    if by_key:
        raise ValueError('Unexpected observations')
    return assets


def summarize(assets, label):
    row = dict(group=label,n=len(assets))
    for k in (*METHODS,'delta','q_vs_bc','f_vs_bc'):
        x = np.array([r[k] for r in assets])
        row[k] = mean(x)
        if k in ('delta','q_vs_bc','f_vs_bc'):
            rng = np.random.default_rng(2026)
            est = rng.choice(x,size=(10000,len(x))).mean(1)
            row[k+'_wins'] = int((x>0).sum())
            row[k+'_low'],row[k+'_high'] = np.percentile(est,[2.5,97.5])
    return row


def report(folder):
    partitions = groups()
    with (folder/'lights.csv').open() as f:
        assets = aggregate(csv.DictReader(f),partitions)
    summary = [summarize([r for r in assets if r['group']!='pilot'],'new'),
               summarize(assets,'all')]
    for group in partitions:
        summary.append(summarize([r for r in assets if r['group']==group],group))
    for filename,records in [('assets.csv',assets),('groups.csv',summary)]:
        path = folder/filename
        if path.exists():
            with path.open() as f:
                if list(csv.DictReader(f))!=[{k:str(v) for k,v in row.items()} for row in records]:
                    raise ValueError(f'Conflicting results: {path}')
        else:
            csv_out(path,records)
    for r in summary:
        print(r['group'], r['n'],*[round(r[k],3) for k in METHODS],
              'delta %.3f [%+.3f,%+.3f] wins %d' % tuple(r[k] for k in
                  ('delta','delta_low','delta_high','delta_wins')))
    for r in assets:
        print(r['material'],*[round(r[k],3) for k in ('delta','q_vs_bc','f_vs_bc')])
    template = Path(__file__).with_name('cohort.html').read_text(encoding='utf8')
    (folder/'index.html').write_text(template.replace('/*DATA*/',json.dumps(assets)),encoding='utf8')


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--folder',type=Path,default=DEFAULT/'results')
    report(p.parse_args().folder)
