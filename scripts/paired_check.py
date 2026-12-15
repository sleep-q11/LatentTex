"""Post-hoc policy check. Use only seed 42 and one light to choose a representation."""
import argparse
import csv
from pathlib import Path
from statistics import mean

import numpy as np
from PIL import Image

from scripts.cohort_data import DATA, groups
from scripts.fit_cohort import DEFAULT
from scripts.report_cohort import LIGHTS, aggregate
from viewer.profile import csv_out


def diagnostics(rows, partitions):
    # Validate complete cell coverage before looking at a subset.
    assets = aggregate(rows,partitions)
    scores = {(r['material'],r['seed'],float(r['light']),r['method']):float(r['psnr']) for r in rows}
    result = []
    for asset in assets:
        n = asset['material']
        def delta(seed,angle):
            return scores[n,seed,angle,'bcf']-scores[n,seed,angle,'qat4']
        diffs = [delta(seed,light) for seed in ('42','43','44') for light in LIGHTS]
        # Freeze one candidate using the preview view, score only other lights AND seeds.
        choice = 'bcf' if delta('42',-.45)>0 else 'qat4'
        test = {m:mean(scores[n,s,a,m] for s in ('43','44') for a in LIGHTS if a!=-.45)
                for m in ('qat4','bcf')}
        with Image.open(DATA/n/'arm.jpg') as im:
            metal = np.asarray(im.convert('RGB'))[...,2]
        result.append(dict(material=n,group=asset['group'],metal_mean=metal.mean()/255,
                           fraction_metal_ge_half=(metal>=128).mean(),positive=sum(d>0 for d in diffs),
                           min_delta=min(diffs),max_delta=max(diffs),choice=choice,
                           validation_delta=delta('42',-.45),**test,chosen=test[choice],
                           best=max(test.values())))
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--folder',type=Path,default=DEFAULT/'results')
    folder = parser.parse_args().folder
    with (folder/'lights.csv').open() as f:
        rows = diagnostics(list(csv.DictReader(f)),groups())
    csv_out(folder/'diagnostics.csv',rows)
    new = [r for r in rows if r['group']!='pilot']
    print('New',len(new),'choose BC1',sum(r['choice']=='bcf' for r in new),
          'better on held-out renders',sum(r['chosen']==r['best'] for r in new))
    for key in ('qat4','bcf','chosen','best'):
        print(key,mean(r[key] for r in new))
    for key in ('qat4','bcf'):
        gap = np.array([r['chosen']-r[key] for r in new])
        boot = np.random.default_rng(2026).choice(gap,size=(10000,len(new))).mean(1)
        print('vs',key, np.percentile(boot,[2.5,97.5]))
