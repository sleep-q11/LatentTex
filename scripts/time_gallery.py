"""Offline inspection of actual held-out renders and local trajectories."""
import argparse
from base64 import b64encode
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.eval_time_gates import table
from scripts.local_time import load_package, predictor as baseline
from scripts.time_gates import features, normalize, predictor
from scripts.weather_eval import Renderer, SHADER
from scripts.weather_fit import read_source
from src.ntc import digest

LABELS = dict(wood='木材干燥', rock='岩石干燥', sand='沙地干燥', brick='砖面干燥',
              paint='涂漆金属锈蚀', cement='水泥找平', agedwood='木材老化', leather='皮革老化')


def pack_image(image):
    buf = io.BytesIO()
    Image.fromarray(image).save(buf, format='PNG', compress_level=2)
    return b64encode(buf.getvalue()).decode('ascii')


def samples(view):
    # Average RGB code in each 16px region. Last row/column may be partial.
    n = len(view)
    edge = np.arange(0, n, 16)
    total = np.add.reduceat(np.add.reduceat(view.mean(2), edge, axis=0), edge, axis=1)
    width = np.diff(np.r_[edge, n])
    avg = total / np.outer(width, width)
    return np.round(avg, 2).ravel().tolist()


def responses(q, meta, profile):
    """Show the spatial ReLU factor and its most time-varying parameter weight."""
    channels = ['R', 'G', 'B'] + (['Ks', 'Sigma', '空'] if profile=='TS' else ['Nx','Ny','粗糙度'])
    h = features(normalize(q, meta['norm']), meta['gates'])[:, 9:]
    weights = meta['table'].astype('f4')[:, :, 9:]
    items = []
    for i in range(8):
        k = int(weights[:, :, i].std(0).argmax())
        v = h[:, i].reshape(q.shape[:2])
        # One spatial sample per display cell. Clip only the diagnostic scale.
        stride = max(1, len(q)//150)
        top = max(float(np.percentile(v, 99)), 1e-6, float(v.max())*.05)
        heat = np.rint(v[::stride, ::stride].clip(0, top)*(255/top)).astype('u1')
        items.append(dict(channel=channels[k], image=pack_image(heat),
                          active=round(float((v>0).mean())*100, 1),
                          curve=weights[:, k, i].tolist()))
    return dict(times=meta['frames'].tolist(), items=items)


def render_material(name, root, reports, renderer, frames):
    info, data = read_source(root/'weather_sources'/name)
    refs = dict(zip(info['times'], data))
    methods = {'ref':refs.__getitem__}
    metrics = {}
    gates = {}
    for tag, suffix in [('hi', 'v1'), ('lo', 'low')]:
        material = reports[tag][name]
        if info['array_hash'] != material['sha256']:
            raise ValueError('Reference mismatch')
        base = root/('local_time_'+suffix)/name
        stats, meta, q = load_package(base/'full')
        files, curves = table(root/('time_gates_'+suffix)/name/'motion',
                              stats['sha256']['material.ntc'], material['pool'], info['model'])
        methods[tag] = baseline(q, meta)
        methods[tag+'G'] = predictor(q, curves)
        gates[tag] = responses(q, curves, info['model'])
        variants = [(tag, 'full', stats), (tag+'G', 'motion', files)]
        if tag=='hi' and name in reports['peak']:
            stat, archive, codes = load_package(base/'local')
            methods['peak'] = baseline(codes, archive)
            variants.append(('peak', 'local', stat))
        for key, variant, stat in variants:
            report = reports['peak'][name] if key=='peak' else material
            if report['packages'][variant]['sha256'] != stat['sha256']:
                raise ValueError('Package mismatch')
            metrics[key] = dict(bytes=stat['bytes'], **report['scores'][variant])
    times = [info['times'][0], *material['test'], info['times'][-1]]
    renderer.setup(info)
    series = {k:[] for k in methods}
    for t in times:
        payload = {}
        for k, fn in methods.items():
            x = np.rint(fn(t).clip(0,255)).astype('u1')
            view = renderer.render(x)[1]
            series[k].append(samples(view))
            payload[k] = pack_image(view)
        key = f'{name}_{t}'
        with (frames/(key+'.js')).open('x', encoding='ascii') as f:
            f.write('install('+json.dumps(key)+','+json.dumps(payload)+')')
    renderer.release()
    print(name, len(times), flush=True)
    return dict(label=LABELS[name], unit=info.get('unit','frame'), times=times, metrics=metrics,
                size=info['size'], series=series, gates=gates)


def build(root, research, dest):
    reports = {}
    for key, sub in [('hi','time_gates'), ('lo','time_gates/low'), ('peak','local_time')]:
        report = json.loads((research/sub/'summary.json').read_text())
        if digest(SHADER) != report['shader']:
            raise ValueError('Weather shader changed')
        reports[key] = report['materials']
    frames = dest/'frames'
    frames.mkdir(parents=True)
    renderer = Renderer()
    gallery = {k:render_material(k,root,reports,renderer,frames) for k in LABELS}
    page = Path(__file__).with_suffix('.html').read_text(encoding='utf8')
    with (dest/'index.html').open('x', encoding='utf8') as f:
        f.write(page.replace('@@DATA@@', json.dumps(gallery, ensure_ascii=False, separators=(',',':'))))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('dest', type=Path)
    parser.add_argument('--root', type=Path, default=Path('outputs/runs'))
    parser.add_argument('--research', type=Path, default=Path('research'))
    args = parser.parse_args()
    build(args.root, args.research, args.dest)
