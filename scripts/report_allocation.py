"""Check raw records and compare eligible views at the material level."""
import argparse
import json
from pathlib import Path
from statistics import mean

import numpy as np

from src.allocation import CAP, candidates, select, widths
from viewer.allocate import OUT, PANELS, ROOT, LIGHTS, PREVIEW, VIEWS, read
from viewer.profile import csv_out, digest

BC = ('bc128','adaptive','matched','bc256')


def summary(rows):
    results = []
    for panel in ('all','2f','2g'):
        for shape in ('plane','sphere'):
            data = [r for r in rows if r['shape']==shape and panel in ('all',r['panel'])]
            for a,b in [('auto','adaptive'),('auto','matched'),('adaptive','bc128'),
                        ('auto','bc128'),('auto','bc256'),('qat4','adaptive'),('bcf','adaptive')]:
                delta = np.array([r[a]-r[b] for r in data])
                boot = np.random.default_rng(2026).choice(delta,(10000,len(delta))).mean(1)
                low,high = np.percentile(boot,[2.5,97.5])
                results.append(dict(panel=panel,shape=shape,a=a,b=b,n=len(data),
                                    psnr_a=mean(r[a] for r in data),psnr_b=mean(r[b] for r in data),
                                    delta=delta.mean(),low=low,high=high,wins=int((delta>0).sum())))
    return results


def aggregate(out):
    manifest = json.loads((out/'run.json').read_text())
    measured = read(out/'renders.csv')
    picks = read(out/'picks.csv')
    results = []
    for tag,_,names in PANELS:
        source = ROOT/'research'/tag/'measurements'
        lights,sphere = read(source/'lights.csv'),read(source/'sphere.csv')
        policy = {r['material']:r['choice'] for r in read(source/'diagnostics.csv')}
        for name in names:
            def only(rows):
                return [r for r in rows if r['material']==name]
            path = out/name/'search.csv'
            if not path.exists():
                path = out/'search'/name/'search.csv'
            if digest(path)!=manifest['searches'][name]:
                raise ValueError('Search file changed')
            search = [dict(r,bytes=int(r['bytes']),mse=float(r['mse'])) for r in read(path)]
            if [widths(r) for r in search]!=candidates():
                raise ValueError('Incomplete search')
            l,s,bc = only(lights),only(sphere),only(measured)
            auto = policy[name]
            size = {m:int(next(r['bytes'] for r in l if r['method']==m)) for m in ('qat4','bcf')}
            size['auto'] = size[auto]
            dims = {}
            for r in only(picks):
                m = r['method']
                cap = CAP if m=='adaptive' else size['auto']
                chosen = select(search,cap)
                if (widths(chosen)!=widths(r) or chosen['bytes']!=int(r['bytes'])
                        or r['auto']!=auto or int(r['cap'])!=cap):
                    raise ValueError(name)
                dims[m] = 'x'.join(map(str,widths(r)))
            for m in BC:
                observations = [r for r in bc if r['method']==m]
                keys = {(r['shape'],float(r['angle']),float(r['u']),float(r['v'])) for r in observations}
                expected = {('plane',a,0,0) for a in LIGHTS}|{('sphere',*v) for v in VIEWS}
                if keys!=expected or len(observations)!=len(keys):
                    raise ValueError('Incomplete views')
                size[m] = int(observations[0]['bytes'])
                if m in ('bc128','bc256'):
                    for r in observations:
                        if r['shape']=='plane':
                            old = next(t for t in l if t['method']==m and t['light']==r['angle'])
                            if abs(float(old['psnr'])-float(r['psnr']))>1e-4:
                                raise ValueError('Reference mismatch '+name)
            if size['matched']>size['auto'] or size['adaptive']>CAP:
                raise ValueError('Over budget')
            for shape in ('plane','sphere'):
                values = {m:mean(float(r['psnr']) for r in bc if r['shape']==shape and
                                 float(r['angle'])!=PREVIEW and r['method']==m) for m in BC}
                for m in ('qat4','bcf'):
                    sample = ([float(r['psnr']) for r in l if r['method']==m and
                               float(r['light'])!=PREVIEW and r['seed'] in ('43','44')]
                              if shape=='plane' else [float(r[m]) for r in s])
                    if len(sample)!=(6 if shape=='plane' else 8):
                        raise ValueError('Incomplete neural scores')
                    values[m] = mean(sample)
                values['auto'] = values[auto]
                results.append(dict(panel=tag,material=name,shape=shape,choice=auto,
                              sizes=dims['adaptive'],matched_sizes=dims['matched'],**values,
                              **{k+'_bytes':v for k,v in size.items()}))
    return results


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    out = p.parse_args().out
    rows = aggregate(out)
    stats = summary(rows)
    for file,records in [('quality.csv',rows),('summary.csv',stats)]:
        path = out/file
        if not path.exists():
            csv_out(path,records)
        elif read(path)!=[{k:str(v) for k,v in r.items()} for r in records]:
            raise ValueError('Conflicting '+file)
    for r in stats:
        if r['panel']=='all':
            print(r['shape'],r['a'],r['b'],*[round(r[k],3) for k in
                  ('psnr_a','psnr_b','delta','low','high','wins')])
