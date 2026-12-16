"""Build an offline comparison page next to the unmodified GPU captures."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.views_data import OUT
from viewer.allocate import read
from viewer.views import VIEWS


def build(root):
    rows = read(root/'assets.csv')
    choices = read(root/'preview/choices.csv')
    gpu = read(root/'deployment/gpu.csv')
    memory = read(root/'deployment/memory.csv')
    assets = []
    for r in choices:
        n = r['material']
        values = {v['policy']:v for v in rows if v['material']==n and v['shape']=='all'}
        for i in range(len(VIEWS['test'])):
            for method in ('ref','adaptive','qat4','bcf','bc128','bc256'):
                with Image.open(root/'test'/n/f'{i}_{method}.png') as image:
                    image.verify()
        assets.append(dict(**r,values=values))
    stats = []
    for r in read(root/'summary.csv'):
        if r['shape']!='all' or r['policy'].startswith('solo'):
            continue
        k = r['policy']
        if k in gpu[0]:
            m = {int(v['copies']):int(v['usage']) for v in memory if v['method']==k}
            r.update(ms=np.median([float(x[k]) for x in gpu]),mib=(m[33]-m[1])/32/2**20)
        stats.append(r)
    captures = [r for r in read(root/'test/views.csv') if r['seed']!='44']
    page = Path(__file__).with_name('views.html').read_text(encoding='utf8')
    pair, = [r for r in read(root/'paired.csv')
             if r['shape']=='all' and r['a']=='view1' and r['b']=='view8']
    data = dict(assets=assets,views=VIEWS['test'],summary=stats,captures=captures,pair=pair)
    with (root/'index.html').open('x',encoding='utf8') as f:
        f.write(page.replace('/*DATA*/',json.dumps(data,allow_nan=False)))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--root',type=Path,default=OUT)
    build(p.parse_args().root)
