"""Check the Godot street capture and summarize complete viewport GPU samples."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.godot_report import stats, write_csv
from src.ntc import save


def summarize(meta):
    trials = meta['trials']
    out, rows = {}, []
    for state in ('rain','wet','sweep','dry'):
        group = [v for v in trials if v['condition']==state]
        if sorted(v['round'] for v in group)!=[0,1,2]:
            raise ValueError('Incomplete trials for '+state)
        for trial in group:
            if trial['seconds']<=0 or len(trial['gpu_ms'])!=180:
                raise ValueError('Missing sample')
            for i, ms in enumerate(trial['gpu_ms']):
                rows.append(dict(condition=state, trial=trial['round'], frame=i, gpu_ms=round(ms,6)))
        samples = [v for trial in group for v in trial['gpu_ms']]
        out[state] = dict(gpu_ms=stats(samples), seconds=[v['seconds'] for v in group],
                          measured_fps=len(samples)/sum(v['seconds'] for v in group))
    return dict(config={k:v for k,v in meta.items() if k!='trials'},results=out), rows


def check_surfaces(folder):
    """Lighting fixed, rain/film/UI off. Compare full images at the same camera."""
    def read(name):
        with Image.open(folder/name) as image:
            return np.asarray(image.convert('RGB'),dtype='f4')

    result = {}
    for i,s in enumerate(['wood','rock','sand','brick'],1):
        a,b,c,d = [read(f'isolated{i}_{t}.png') for t in ('wet','mid','ends','dry')]
        wet_dry = float(np.abs(a-d).mean())
        adaptive_endpoints = float(np.abs(b-c).mean())
        if min(wet_dry, adaptive_endpoints)<=0 or min(a.std(),d.std())<1:
            raise ValueError('Static or empty capture for '+s)
        result[s] = dict(wet_dry_mae=wet_dry, adaptive_endpoints_mae=adaptive_endpoints)
    return result


def movie(root):
    """Use the actual engine RGB sequence. Playback timing is independent of the benchmark."""
    folder = root/'frames'
    size = tuple(json.loads((folder/'size.json').read_text()))
    frames = [Image.frombytes('RGB',size,(folder/f'{i:03d}.rgb').read_bytes()) for i in range(161)]
    duration = [50]*len(frames)
    duration[-1] = 800
    file = root/'after-rain.webp'
    with file.open('xb') as stream:
        frames[0].save(stream, format='WEBP', save_all=True, append_images=frames[1:],
                       loop=0, duration=duration, quality=86, method=3)
    with Image.open(file) as check:
        elapsed = 0
        for i in range(check.n_frames):
            check.seek(i)
            check.load()
            elapsed += check.info['duration']
        if elapsed!=sum(duration) or check.n_frames<2:
            raise ValueError('Incomplete preview')
        print('Preview',check.n_frames,'frames',elapsed,'ms',file.stat().st_size,'bytes')


def report(root, dest):
    bench = root/'fullhd'
    info, rows = summarize(json.loads((bench/'timings.json').read_text()))
    with Image.open(bench/'sample.png') as view:
        if list(view.size)!=info['config']['size']:
            raise ValueError('Viewport size mismatch')
    info['surface_checks'] = check_surfaces(root/'preview')
    dest.mkdir(exist_ok=True, parents=True)
    write_csv(dest/'timings.csv',rows)
    save(dest/'summary.json',info)
    print(json.dumps(info,indent=2))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('--report',type=Path)
    parser.add_argument('--movie',action='store_true')
    args = parser.parse_args()
    if args.report:
        report(args.root,args.report)
    if args.movie:
        movie(args.root)
    if not (args.report or args.movie):
        parser.error('Select --report DIRECTORY and/or --movie')
