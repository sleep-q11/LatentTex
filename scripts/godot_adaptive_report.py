"""Summarize real Godot draws. Keep frame pacing, setup and appearance separate."""
import argparse
import json
from pathlib import Path
from statistics import mean, median

import numpy as np
from PIL import Image

from scripts.godot_adaptive_pack import MATERIALS, MODES
from scripts.godot_report import stats, write_csv
from src.ntc import digest, save


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def verify_bundles(root):
    sizes = read(root/'sizes.json')
    for k in MODES:
        folder = root/'bundles'/k
        files = [p for p in folder.rglob('*') if p.is_file()]
        if (sizes[k]['sha256']!={p.relative_to(folder).as_posix():digest(p) for p in files}
                or sizes[k]['bytes']!=sum(p.stat().st_size for p in files)):
            raise ValueError('Changed bundle '+k)
    for rate in ('hi','lo'):
        for name in MATERIALS:
            key = name+'/material.ntc'
            if sizes['base_'+rate]['sha256'][key]!=sizes['gate_'+rate]['sha256'][key]:
                raise ValueError('Mismatched NTC '+name)
    return {k:sizes[k]['bytes'] for k in MODES}


def trial_summary(timing):
    runs = timing['runs']
    rounds = timing['rounds']
    if rounds<5 or (rounds-1)%len(MODES)!=0 or len(runs)!=rounds*len(MODES):
        raise ValueError('Need one cold round plus balanced warm rotations')
    for i in range(rounds):
        order = [a['mode'] for a in runs if a['round']==i]
        if sorted(order)!=sorted(MODES):
            raise ValueError('Invalid modes')
        if i and order!=previous[1:]+previous[:1]:
            raise ValueError('Need rotating trials')
        previous = order
    # The first mode at either rate fills the DDS cache. Its paired decoder reuses it.
    seen = set()
    raw, trials, results = [], [], {}
    for r in runs:
        key = r['mode']
        rate = key.split('_')[1]
        ids = [t['material'] for t in r['transcodes']]
        if ids!=([] if rate in seen else list(MATERIALS)):
            raise ValueError('Unexpected transcodes, use an empty cache')
        seen.add(rate)
        if len(r['gpu'])!=timing['frames'] or r['bytes']<=0:
            raise ValueError('Incomplete trial')
        trials.append(dict(mode=key,round=r['round'],bytes=r['bytes'],payload=r['payload'],
                           load_ms=r['load_ms'],ready_ms=r['ready_ms'],transcodes=len(ids),
                           **stats(r['gpu'])))
        for j,(gpu,cpu) in enumerate(zip(r['gpu'],r['cpu'],strict=True)):
            raw.append(dict(mode=key,round=r['round'],frame=j,
                            gpu_ms=round(gpu,6),viewport_cpu_ms=round(cpu,6)))
    for k in MODES:
        entries = [r for r in runs if r['mode']==k]
        warm = entries[1:]
        results[k] = dict(gpu=stats([v for r in warm for v in r['gpu']]),
                          texture_bytes=int(median(r['bytes'] for r in warm)),
                          payload=entries[0]['payload'],
                          load_ms=median(r['load_ms'] for r in warm),
                          ready_ms=median(r['ready_ms'] for r in warm),
                          first_ms=entries[0]['load_ms'],transcodes=entries[0]['transcodes'])
    return dict(config={k:v for k,v in timing.items() if k!='runs'},results=results),trials,raw


def appearance(root):
    folder = root/'images'
    tests = read(root/'reference/test.json')
    angles = read(folder/'capture.json')['angles']
    rows, scores = [], {}
    for asset in read(root/'bundles/base_hi/assets.json')['materials']:
        name,n = asset['id'],asset['size']
        times = tests[name]
        if times[0]!=0 or times[-1]!=asset['duration'] or min(np.diff(times))<=0:
            raise ValueError('Bad time split')
        for j in range(len(angles)):
            prev = {}
            for t in times:
                def image(k):
                    blob = folder/name/f'{t}_{j}_{k}.rgb'
                    return np.fromfile(blob,'u1').reshape(n,n,3).astype('f4')
                ref = image('ref')
                if ref.std()<1:
                    raise ValueError('Blank reference')
                for k in MODES:
                    error = image(k)-ref
                    mse = np.mean(error**2,dtype='f8')
                    delta = np.mean((error-prev[k])**2,dtype='f8') if k in prev else None
                    prev[k] = error
                    rows.append(dict(material=name,mode=k,time=t,angle=angles[j],
                                     held_out=t in times[1:-1],change_mse=delta,
                                     psnr=float(10*np.log10(255**2/max(1e-12,mse)))))
    for k in MODES:
        group = {}
        for name in MATERIALS:
            batch = [r for r in rows if r['mode']==k and r['material']==name]
            group[name] = dict(psnr=mean(r['psnr'] for r in batch if r['held_out']),
                               change_rmse=float(np.sqrt(mean(r['change_mse'] for r in batch
                                                             if r['change_mse'] is not None))))
        scores[k] = dict(materials=group,psnr=mean(r['psnr'] for r in group.values()),
                         change_rmse=mean(r['change_rmse'] for r in group.values()))
    return scores, rows


def sweep(root):
    """Measure dense output differences, without assuming we have dense ground truth."""
    folder = root/'sequence'
    config = read(folder/'sequence.json')
    if [m['id'] for m in config['order']]!=list(MATERIALS):
        raise ValueError('Check tile order')
    rows = []
    movement = {}
    frames = []
    for key in ('base_hi','gate_hi'):
        previous = None
        values = []
        for i in range(config['steps']+1):
            x = np.fromfile(folder/f'{key}_{i:03d}.rgb','u1').reshape(512,1024,3)
            if key=='gate_hi':
                frames.append(Image.fromarray(x))
            if previous is not None:
                diff = (x.astype('f4')-previous).reshape(2,256,4,256,3)
                rms = np.sqrt(np.mean(diff*diff,axis=(1,3,4),dtype='f8')).ravel()
                values.append(rms)
                rows.append(dict(mode=key,step=i,**dict(zip(MATERIALS,rms,strict=True))))
            previous = x
        v = np.asarray(values)
        movement[key] = {name:dict(peak_step=int(np.argmax(col))+1,peak=float(col.max()),
                                   mean=float(col.mean()),unchanged=int(np.sum(col==0)))
                         for name,col in zip(MATERIALS,v.T,strict=True)}
    # Encode the actual GPU frames, holding just the endpoints a bit longer.
    duration = [40]*len(frames)
    duration[0] = duration[-1] = 500
    path = root/'adaptive.webp'
    with path.open('xb') as f:
        frames[0].save(f,format='WEBP',save_all=True,append_images=frames[1:],
                       duration=duration,loop=0,quality=95,method=3)
    with Image.open(path) as check:
        # libwebp may coalesce consecutive similar frames in a lossy preview.
        elapsed = 0
        for index in range(check.n_frames):
            check.seek(index)
            check.load()
            elapsed += check.info['duration']
        if check.n_frames<2 or elapsed!=sum(duration):
            raise ValueError('Incomplete preview')
        preview = dict(frames=check.n_frames, duration_ms=elapsed)
    return dict(config=config,movement=movement,preview=preview), rows


def report(root, dest):
    summary = dict(bundle_bytes=verify_bundles(root))
    dest.mkdir(parents=True)
    for folder,key in [('bench','1080p'),('uhd','4k')]:
        result,trials,raw = trial_summary(read(root/folder/'timing.json'))
        summary[key] = result
        write_csv(dest/(key+'_trials.csv'),trials)
        write_csv(dest/(key+'_timings.csv'),raw)
        for name,r in result['results'].items():
            print(key,name,r['gpu'],r['texture_bytes'],r['load_ms'],r['first_ms'],flush=True)
    summary['quality'], rows = appearance(root)
    write_csv(dest/'quality.csv',rows)
    for k,r in summary['quality'].items():
        print(k, r['psnr'],r['change_rmse'],flush=True)
    summary['sequence'], rows = sweep(root)
    write_csv(dest/'sequence.csv',rows)
    save(dest/'summary.json',summary)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('root',type=Path)
    p.add_argument('dest',type=Path)
    a = p.parse_args()
    report(a.root,a.dest)
