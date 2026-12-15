"""Aggregate 2I by material. Keep paired views and seeds inside each material."""
import argparse
import itertools
import math
from pathlib import Path
from statistics import mean

import numpy as np

from scripts.views_data import OUT,PANEL,names
from src.view_policy import CANDIDATES,policies
from viewer.allocate import read
from viewer.profile import csv_out
from viewer.views import VIEWS,SHAPES

METHODS = (*CANDIDATES,'bc128','bc256')
METRICS = ('psnr','ssim','flip')


def records(folder):
    chosen = read(folder/'preview/choices.csv')
    preview = read(folder/'preview/views.csv')
    attr = read(folder/'preview/attributes.csv')
    rows = read(folder/'test/views.csv')
    if [r['material'] for r in chosen]!=names(PANEL):
        raise ValueError('Material list changed')
    expected = {(n,m,s,i,v[0]) for n in names(PANEL) for m in METHODS
                for s in ((43,44) if m in ('qat4','bcf') else (0,))
                for i,v in enumerate(VIEWS['test'])}
    for r in rows:
        key = r['material'],r['method'],int(r['seed']),int(r['index']),r['shape']
        if (key not in expected or r['split']!='test' or not all(math.isfinite(float(r[k])) for k in METRICS)
                or r['method'] in CANDIDATES and int(r['bytes'])>50463):
            raise ValueError(f'Unexpected test record {key}')
        expected.remove(key)
    if expected:
        raise ValueError('Incomplete validation')
    by_asset, ranks = [],[]
    for c in chosen:
        n = c['material']
        def subset(data):
            return [r for r in data if r['material']==n]
        picks = policies(subset(preview),subset(attr))
        if c!=dict(material=n,**picks):
            raise ValueError('Choices changed')
        for shape in ('all',*SHAPES):
            data = [r for r in subset(rows) if shape in ('all',r['shape'])]
            stats = {}
            for m in METHODS:
                cells = [r for r in data if r['method']==m]
                sizes = {int(r['bytes']) for r in cells}
                if len(sizes)!=1:
                    raise ValueError('Inconsistent package sizes')
                stats[m] = dict(bytes=sizes.pop(),**{k:mean(float(r[k]) for r in cells) for k in METRICS})
            best = max(CANDIDATES,key=lambda m:stats[m]['psnr'])
            gain = max(stats[m]['psnr'] for m in CANDIDATES[1:])-stats['adaptive']['psnr']
            for policy,m in {**{k:k for k in METHODS},**picks,'oracle':best}.items():
                by_asset.append(dict(material=n,shape=shape,policy=policy,method=m,**stats[m],
                   regret=stats[best]['psnr']-stats[m]['psnr'] if m in CANDIDATES else '',
                   optimal=best,neural_gain=gain))
            if shape=='all':
                losses = {r['method']:float(r['loss']) for r in subset(attr)}
                for a,b in itertools.combinations(CANDIDATES,2):
                    d = stats[a]['psnr']-stats[b]['psnr']
                    ranks.append(dict(material=n,a=a,b=b,loss_diff=losses[a]-losses[b],
                                      psnr_diff=d,agree=int((losses[a]-losses[b])*d<0)))
    return by_asset,ranks


def summarize(rows):
    summary = []
    for (shape,policy) in dict.fromkeys((r['shape'],r['policy']) for r in rows):
        sub = [r for r in rows if r['shape']==shape and r['policy']==policy]
        regular = policy not in ('bc128','bc256')
        reg = [r['regret'] for r in sub]
        counts = {}
        if policy in ('cost1','cost8'):
            for label,y,b in [('tp',1,1),('fp',0,1),('fn',1,0),('tn',0,0)]:
                counts[label] = sum((r['neural_gain']>1.)==y and (r['method']!='adaptive')==b for r in sub)
            tp,fp,fn,tn = counts.values()
            counts.update(accuracy=(tp+tn)/len(sub),precision=tp/(tp+fp) if tp+fp else '',
                          recall=tp/(tp+fn) if tp+fn else '')
        summary.append(dict(shape=shape,policy=policy,**{k:mean(r[k] for r in sub) for k in (*METRICS,'bytes')},
                     neural=sum(r['method'] in CANDIDATES[1:] for r in sub),
                     hits=reg.count(0.) if regular else '',regret=mean(reg) if regular else '',
                     worst=max(reg) if regular else '',**{k:counts.get(k,'') for k in
                     ('tp','fp','fn','tn','accuracy','precision','recall')}))
    return summary


def paired(rows):
    out = []
    for shape in ('all',*SHAPES):
        for a,b in [('view1','view8'),('cost1','cost8'),('attribute','view8')]:
            def reg(k):
                return {r['material']:r['regret'] for r in rows if r['shape']==shape and r['policy']==k}
            x,y = reg(a),reg(b)
            delta = np.array([x[n]-y[n] for n in x])
            boot = np.random.default_rng(2026).choice(delta,(10000,len(x))).mean(1)
            lo,hi = np.percentile(boot,[2.5,97.5])
            out.append(dict(shape=shape,a=a,b=b,saved_db=delta.mean(),low=lo,high=hi,
                            wins=int((delta>0).sum()),losses=int((delta<0).sum())))
    return out


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=OUT)
    root = p.parse_args().root
    rows,ranks = records(root)
    for name,values in [('assets',rows),('ranks',ranks),('summary',summarize(rows)),('paired',paired(rows))]:
        csv_out(root/(name+'.csv'),values)
    print(paired(rows)[0])
