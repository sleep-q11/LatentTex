"""Summarize Godot captures and timestamps. Never infer GPU time from the frame rate."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean

import numpy as np

from scripts.godot_pack import MIX, MODES
from src.ntc import digest, save


def write_csv(path, rows):
    with path.open('x',newline='',encoding='utf8') as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def quality(root, folder):
    tests = json.loads((root/'reference/test.json').read_text())
    items = json.loads((root/'bundles/mix/assets.json').read_text())['materials']
    data = []
    checks = {}
    for item in items:
        m = item['id']
        n = item['size']
        for t in tests[m]:
            for j in range(3):
                def read(k):
                    path = folder/m/f'{t}_{j}_{k}.rgb'
                    return np.fromfile(path,dtype='u1').reshape(n,n,3)
                ref = read('ref')
                if np.std(ref)<1:
                    raise ValueError(f'Blank reference: {m}/{t}')
                if not np.array_equal(read('mix'),read(MIX[m])):
                    raise ValueError(f'Mixed profile mismatch: {m}/{t}/{j}')
                for k in MODES:
                    diff = read(k).astype('f4')-ref
                    mse = np.mean(diff**2,dtype='f8')
                    data.append(dict(material=m,time=t,light=j,mode=k,
                        psnr=float(10*np.log10(255**2/max(1e-12,mse))),
                        mae=float(np.abs(diff).mean(dtype='f8'))))
    for k in MODES:
        checks[k] = {m:mean(r['psnr'] for r in data if r['material']==m and r['mode']==k)
                     for m in tests}
    return checks,data


def stats(samples):
    if not samples or min(samples)<=0 or not np.isfinite(samples).all():
        raise ValueError('Missing or invalid GPU measurement')
    return dict(median=float(np.median(samples)), p95=float(np.percentile(samples,95)),
                mean=float(np.mean(samples)))


def report(root,bench,capture,dest):
    sizes = json.loads((root/'sizes.json').read_text())
    timing = json.loads((bench/'timing.json').read_text())
    scores, quality_rows = quality(root,capture)
    rowlist, raw, results = [],[],{}
    for k in MODES:
        folder = root/'bundles'/k
        files = [f for f in folder.rglob('*') if f.is_file()]
        if sizes[k]['sha256']!={f.relative_to(folder).as_posix():digest(f) for f in files}:
            raise ValueError(f'Bundle changed: {k}')
        trials = [a for a in timing['runs'] if a['mode']==k]
        if len(trials)!=timing['rounds'] or len(trials)<2:
            raise ValueError('Need repetitions')
        for a in trials:
            if len(a['gpu'])!=timing['frames'] or a['bytes']<=0:
                raise ValueError('Invalid trial')
            readings = stats(a['gpu'])
            rowlist.append(dict(mode=k, trial=a['round'], load_ms=a['load_ms'],
                                ready_ms=a['ready_ms'], bytes=a['bytes'], **readings))
            for i,(gpu,cpu) in enumerate(zip(a['gpu'],a['cpu'],strict=True)):
                raw.append(dict(mode=k,trial=a['round'],frame=i,
                                gpu_ms=round(gpu,6),cpu_ms=round(cpu,6)))
        if k=='ntc' and (len(trials[0]['transcodes'])!=4 or any(a['transcodes'] for a in trials[1:])):
            raise ValueError('Use a fresh --cache folder for the benchmark')
        results[k] = dict(disk_bytes=sizes[k]['bytes'],zip_bytes=sizes[k]['zip_bytes'],
            texture_delta=int(np.median([a['bytes'] for a in trials])),
            texture_payload=trials[0]['payload'],first_load_ms=trials[0]['load_ms'],
            additional_processes=trials[0]['transcodes'],
            warm_load_ms=float(np.median([a['load_ms'] for a in trials[1:]])),
            warm_ready_ms=float(np.median([a['ready_ms'] for a in trials[1:]])),
            gpu_ms=stats([t for a in trials for t in a['gpu']]),
            warm_gpu_ms=stats([t for a in trials[1:] for t in a['gpu']]),
            psnr=scores[k], macro_psnr=mean(scores[k].values()))
        print(k,results[k]['texture_delta'],results[k]['warm_gpu_ms'],scores[k])
    dest.mkdir(parents=True)
    write_csv(dest/'quality.csv',quality_rows)
    write_csv(dest/'trials.csv',rowlist)
    write_csv(dest/'timings.csv',raw)
    save(dest/'summary.json',dict(config={k:v for k,v in timing.items() if k!='runs'},
                                materials=MIX, results=results))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    for k in ('root','bench','capture','dest'):
        p.add_argument(k,type=Path)
    a = p.parse_args()
    report(a.root,a.bench,a.capture,a.dest)
