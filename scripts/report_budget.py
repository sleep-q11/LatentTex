"""Reproduce the 2K figures from the frozen choices and test measurements."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np

from viewer.budget import DEST, TEST, NEURAL, read, csv_out
from viewer.plan_budget import PLANS, catalog, choose, verify_files

METRICS = ('psnr','ssim','flip')


def summarize(folder):
    manifest = json.loads((folder/'freeze.json').read_text())['files']
    verify_files(folder,{k:h for k,h in manifest.items() if k.endswith(('.csv','.json'))
                         and (not k.startswith('plans/') or k.endswith('/plan.json'))})
    data = catalog(read(folder/'preview.csv'))
    plans = read(folder/'plans.csv')
    mem = read(folder/'memory.csv')
    dst = folder/'test'
    payload = json.loads((dst/'run.json').read_text())['payload']
    gpu = read(dst/'gpu.csv')
    valid = read(dst/'check.csv')
    if ([r['label'] for r in plans]!=list(PLANS) or len(valid)!=36*len(plans)
            or [int(r['trial']) for r in gpu]!=list(range(60))
            or any(sorted(r['order'].split())!=sorted(PLANS) or (r['width'],r['height'])!=('1920','1080')
                   for r in gpu)):
        raise ValueError('Missing plans or unpaired GPU sample')
    views = defaultdict(list)
    for r in read(dst/'views.csv'):
        views[r['material'],r['key']].append(r)
    for rows in views.values():
        if [(int(r['view']),r['shape']) for r in rows]!=[(i,v[0]) for i,v in enumerate(TEST)]:
            raise ValueError('View coverage mismatch')
    summary,details = [],[]
    per_asset = {}
    for plan in plans:
        label,name = plan['label'],plan['name']
        cap,limit,_ = PLANS[label]
        picks = json.loads((folder/'plans'/name/'plan.json').read_text())
        if picks!=choose(data,label,int(plan['target'])):
            raise ValueError('Allocation replay failed '+label)
        checks = [r for r in valid if r['label']==label]
        if ([(r['material'],r['key']) for r in checks]!=list(picks.items()) or
                any(int(r['max_error'])>1 for r in checks)):
            raise ValueError('Incorrect deployment '+label)
        for t,key in enumerate(('actual','repeat')):
            rows = [r for r in mem if r['method']==name and int(r['pass_id'])==t]
            u = [int(r['usage']) for r in rows]
            if ([int(r['copies']) for r in rows]!=[0,1,2,5,9,17,33] or
                    any(int(r['bytes'])!=payload[label]*int(r['copies']) for r in rows) or
                    (u[-1]-u[1])/32768!=float(plan[key])):
                raise ValueError('Memory accounting mismatch')
        cost = sum(int(data[n][k]['kib']) for n,k in picks.items())
        size = sum(int(data[n][k]['bytes']) for n,k in picks.items())
        count = sum(k in NEURAL for k in picks.values())
        passed = not cap or max(float(plan[t]) for t in ('actual','repeat'))<=cap
        if ((cost,size,count,cap,int(passed))!=tuple(int(plan[k]) for k in
                ('estimate','bytes','neural','cap','pass_cap')) or count>limit or
                (cap and cost>int(plan['target']))):
            raise ValueError('Invalid plan totals')
        samples = np.array([float(r[label]) for r in gpu])
        if not np.isfinite(samples).all() or samples.min()<=0:
            raise ValueError('Invalid timing')
        per_asset[label] = []
        for n,k in picks.items():
            scores = views[n,k]
            if not scores:
                raise ValueError('Missing scores')
            values = {m:np.mean([float(r[m]) for r in scores]) for m in METRICS}
            per_asset[label].append(values['psnr'])
            details.append(dict(label=label,material=n,key=k,**values))
        means = {m:np.mean([r[m] for r in details if r['label']==label]) for m in METRICS}
        summary.append(dict(**plan,**means,median=np.median(samples),p95=np.percentile(samples,95)))
    paired = []
    draw = np.random.default_rng(2026).integers(0,36,size=(10000,36))
    for label in PLANS:
        if label.startswith(('mix_','open_')):
            base = 'bc_'+label.split('_')[1]
        elif label=='single':
            base = 'mix_2048'
        else:
            continue
        diff = np.subtract(per_asset[label],per_asset[base])
        lo,hi = np.percentile(diff[draw].mean(1),[2.5,97.5])
        paired.append(dict(label=label,baseline=base,delta=diff.mean(),lo=lo,hi=hi,
                    wins=int((diff>0).sum()),ties=int((diff==0).sum()),losses=int((diff<0).sum()),
                    worst=diff.min(),worst_name=list(data)[diff.argmin()],
                    best=diff.max(),best_name=list(data)[diff.argmax()]))
    return summary,details,paired


def report(folder,out):
    summary,details,paired = summarize(folder)
    out.mkdir(parents=True,exist_ok=True)
    for name,rows in [('summary',summary),('assets',details),('paired',paired)]:
        csv_out(out/(name+'.csv'),rows)
    for r in summary:
        print(r['label'],r['neural'],r['repeat'],*(round(r[k],6) for k in (*METRICS,'median','p95')))
    page = Path(__file__).with_name('budget.html')
    dataset = dict(summary=summary,details=details,paired=paired,views=TEST)
    with (out/'index.html').open('x',encoding='utf8') as f:
        f.write(page.read_text(encoding='utf8').replace('/*DATA*/',json.dumps(dataset,allow_nan=False)))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--input',type=Path,default=DEST)
    p.add_argument('--out',type=Path)
    args = p.parse_args()
    report(args.input,args.out or args.input)
