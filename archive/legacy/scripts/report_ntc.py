"""Recompute comparisons from archived scores without the SDK or GPU."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean,median

import numpy as np

from src.ntc_select import choose

PANELS = ('poly1k','ambient2k','poly4k')
FIELDS = ('psnr','ssim','flip','color_db','angle_deg','ao_mae','rough_mae','metal_mae')


def read(p):
    with p.open(encoding='utf8') as f:
        return list(csv.DictReader(f))


def load(p):
    return json.loads(p.read_text(encoding='utf8'))


def paired(x,y):
    d = np.subtract(x,y)
    rng = np.random.default_rng(2026)
    lo,hi = np.quantile(rng.choice(d,(10000,len(d))).mean(1),[.025,.975])
    return [float(d.mean()),float(lo),float(hi),int((d>0).sum()),int((d<0).sum())]


def panel(path):
    frozen = load(path/'freeze.json')
    sources = frozen['sources']
    plans = frozen['plans']
    bc,fixed = load(path/'bc.json'),load(path/'fixed.json')
    preview,tests,attributes = [read(path/(k+'.csv')) for k in ('preview','test','attributes')]
    data,options = [],{}
    for n,src in sources.items():
        packages = dict(src['arms'],bc=bc[n],fixed=fixed[n]['stats'])
        options[n] = {}
        keys = {k:p['choices'][n] for k,p in plans.items()}
        keys.update(fixed='fixed',high='high',low='low',bc='bc')
        stats = {}
        for k,info in packages.items():
            def match(r):
                return r['material']==n and r['arm']==k
            scores = [r for r in tests if match(r)]
            attr, = [r for r in attributes if match(r)]
            if [int(r['view']) for r in scores]!=list(range(4)):
                raise ValueError(n)
            avgs = {m:mean(float(r[m]) for r in scores) if m in scores[0] else float(attr[m])
                    for m in FIELDS}
            stats[k] = dict(**avgs,bytes=info['bytes'],seconds=info['seconds'],
                            views=[{m:float(r[m]) for m in FIELDS[:3]} for r in scores])
            if k in src['arms']:
                options[n][k] = (info['bytes'],mean(float(r['psnr']) for r in preview if match(r)))
        data.append(dict(material=n,group=path.name,stats=stats,pick=keys,weights=src['meta']['weights']))
    if choose(options)!=dict(cap=frozen['cap'],plans=plans):
        raise ValueError('Preview-only replay mismatch')
    return data


def summarize(data):
    results = {}
    for label in data[0]['pick']:
        rows = [d['stats'][d['pick'][label]] for d in data]
        base = [d['stats']['mid'] for d in data]
        delta = {k:paired([r[k] for r in rows],[r[k] for r in base]) for k in ('psnr','ssim','flip')}
        results[label] = dict(bytes=sum(r['bytes'] for r in rows),delta=delta,
                              **{k:mean(r[k] for r in rows) for k in FIELDS})
    return results


def long_check(path):
    scores = read(path/'test.csv')
    results = {}
    for p in load(path/'packages.json'):
        n,arm = p['material'],p['arm']
        views = [v for v in scores if (v['material'],v['arm'])==(n,arm)]
        if [int(v['view']) for v in views]!=list(range(4)) or (p['steps'],p['seed'])!=(100000,2026):
            raise ValueError(n)
        values = {k:mean(float(v[k]) for v in views) for k in ('psnr','flip')}
        results.setdefault(n,{})[arm] = dict(bytes=p['bytes'],**values)
    for n,r in results.items():
        if r['mid']['bytes']!=r['weighted']['bytes']:
            raise ValueError(n)
    return results


def report(path):
    data = [d for g in PANELS for d in panel(path/g)]
    result = dict(data=data,summary=summarize(data),
                  groups={g:summarize([r for r in data if r['group']==g]) for g in PANELS})
    result['adaptive_vs_fixed'] = {k:paired([r['stats']['weighted'][k] for r in data],
                                        [r['stats']['fixed'][k] for r in data]) for k in ('psnr','flip')}
    if (path/'long/test.csv').exists():
        result['long'] = long_check(path/'long')
    if (path/'timing.csv').exists():
        rows = read(path/'timing.csv')
        result['timing'] = {}
        for g in PANELS:
            times = {}
            for label,arm,c in [('mid','mid','1'),('weighted','weighted','1'),('fallback','weighted','0')]:
                values = [float(r['vk_ms']) for r in rows if (r['group'],r['arm'],r['coop'])==(g,arm,c)]
                times[label] = median(values)
            result['timing'][g] = times
    return result


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('path',type=Path)
    p.add_argument('--html',action='store_true')
    args = p.parse_args()
    data = report(args.path)
    if args.html:
        template = Path(__file__).with_name('ntc.html').read_text(encoding='utf8')
        (args.path/'index.html').write_text(template.replace('/*RESULTS*/',json.dumps(data,allow_nan=False)),
                                            encoding='utf8')
    for k,v in data['summary'].items():
        print(k,v['bytes'],*[round(v[m],6) for m in FIELDS])
        if k in ('compact','combined','rates'):
            print(v['delta'])
    print('adaptive_vs_fixed',data['adaptive_vs_fixed'])
    print('timing',data.get('timing'))
    for n,r in data.get('long',{}).items():
        print(n,'100k',r)
