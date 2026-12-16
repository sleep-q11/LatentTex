"""Rebuild the Bistro scene comparison from measured 1080p readbacks."""
import argparse
import json
from pathlib import Path

import numpy as np

from scripts.report_budget import summarize
from viewer.bench_street import CAMERAS, LABELS, OUT, SIZE, PANEL, neural_ids, name, read, csv_out


def stats(folder):
    dst = folder/'scene'
    scores = read(dst/'scores.csv')
    raw = read(dst/'gpu.csv')
    cov = read(dst/'coverage.csv')
    info = json.loads((dst/'run.json').read_text())
    if info['cameras']!=json.loads(json.dumps(CAMERAS)) or tuple(info['size'])!=SIZE:
        raise ValueError('Unexpected camera setup')
    if len(scores)!=18 or len(cov)!=216 or len(raw)!=180:
        raise ValueError('Incomplete scene measurements')
    summary = []
    for i in range(6):
        times = [r for r in raw if int(r['view'])==i]
        if (sorted(int(r['trial']) for r in times)!=list(range(30))
                or any(sorted(r['order'].split())!=sorted(LABELS) for r in times)):
            raise ValueError('Incomplete GPU trials')
        coverage = {r['material']:int(r['pixels']) for r in cov if int(r['view'])==i}
        if set(coverage)!={name(k) for k in PANEL} or not 0<sum(coverage.values())<=np.prod(SIZE):
            raise ValueError('Bad coverage')
        for k in LABELS[1:]:
            r, = [r for r in scores if int(r['view'])==i and r['label']==k]
            area = sum(coverage[name(m-1)] for m in neural_ids(folder,k))
            if (area!=int(r['neural']) or int(r['pixels'])!=sum(coverage.values())
                    or int(r['different_id'])>np.prod(SIZE)*.0001):
                raise ValueError('Coverage mismatch')
            sample = [float(v[k]) for v in times]
            summary.append(dict(**r,ms=np.median(sample),p95=np.percentile(sample,95)))
    totals = []
    for k in LABELS[1:]:
        rows = [r for r in summary if r['label']==k]
        mean = {m:np.mean([float(r[m]) for r in rows]) for m in ('full','visible','pixels','neural')}
        sample = [float(v[k]) for v in raw]
        totals.append(dict(label=k,**mean,ms=np.median(sample),p95=np.percentile(sample,95)))
    return summary,totals


def report(folder,out):
    out.mkdir(parents=True,exist_ok=True)
    rows,totals = stats(folder)
    plans,details,paired = summarize(folder)
    csv_out(out/'street_summary.csv',totals)
    print(totals)
    page = Path(__file__).with_name('street.html').read_text(encoding='utf8')
    data = dict(rows=rows,totals=totals,plans=plans,paired=paired)
    with (out/'street.html').open('x',encoding='utf8') as f:
        f.write(page.replace('/*DATA*/',json.dumps(data,allow_nan=False)))
    page = Path(__file__).with_name('budget.html').read_text(encoding='utf8')
    page = page.replace('2K','2L Bistro').replace('2H 全神经 Auto','全神经 Auto').replace(
        '这些材质用于过先前实验。','Bistro 的 36 套新材质使用 2K 冻结规则。').replace(
        '未验证新材质和完整游戏场景。','场景结果见 <a style="color:#79e7c5" href="street.html">街角对照</a>。')
    from viewer.budget import TEST
    with (out/'materials.html').open('x',encoding='utf8') as f:
        f.write(page.replace('/*DATA*/',json.dumps(dict(summary=plans,details=details,paired=paired,views=TEST),
                                                   allow_nan=False)))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--input',type=Path,default=OUT)
    p.add_argument('--out',type=Path)
    a = p.parse_args()
    report(a.input,a.out or a.input)
