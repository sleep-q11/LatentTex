"""Build a portable offline report with lossless GPU captures embedded."""
import argparse
import base64
import json
from pathlib import Path
from statistics import mean

import moderngl as gl
from PIL import Image
import torch

from viewer.allocate import OUT, assets, package, read
from viewer.render import Renderer


def reference(path):
    ctx = gl.create_standalone_context()
    scene = Renderer(ctx,'fast')
    img = Image.new('RGB',(1536,1536))
    for i,(_,root,name,_) in enumerate(assets()):
        scene.load(package(root,name,'qat4'),name)
        tile = scene.image((256,256),model=0,view=0,light=.45,zoom=1.)
        img.paste(tile,((i%6)*256,(i//6)*256))
    if ctx.error!='GL_NO_ERROR':
        raise RuntimeError('Reference render failed')
    img.save(path)
    scene.release()
    ctx.release()


def build(out):
    folder = out/'mixed'
    wall = out/'wall'
    records = read(out/'quality.csv')
    selected = read(out/'hybrid.csv')
    panel = [r for r in records if r['shape']=='plane']
    if [r['material'] for r in panel] != [n for _,_,n,_ in assets()]:
        raise ValueError('Unexpected tile order')
    for row,choice in zip(panel,selected,strict=True):
        if row['material']!=choice['material']:
            raise ValueError('Unexpected choices')
        row['route'] = choice['selected']
        row['sphere'] = next(r for r in records if r['material']==row['material'] and r['shape']=='sphere')
        for r in (row,row['sphere']):
            r['hybrid'] = r[row['route']]
            r['hybrid_bytes'] = r[row['route']+'_bytes']
    timings = read(folder/'gpu.csv')
    memory = read(wall/'memory.csv')+read(folder/'memory.csv')
    if not (folder/'ref.png').exists():
        reference(folder/'ref.png')
    data = {}
    for m in ('adaptive','auto','hybrid','bc128','bc256','qat4','bcf','ref'):
        tile = folder/(m+'.png')
        with Image.open(tile) as im:
            if im.size!=(1536,1536):
                raise ValueError(tile)
        data[m] = dict(image='data:image/png;base64,'+base64.b64encode(tile.read_bytes()).decode())
        if m=='ref':
            continue
        mem = {(r['trial'],int(r['copies'])):int(r['usage']) for r in memory if r['method']==m}
        data[m].update(ms={r['height']:float(r['p50']) for r in timings if r['method']==m},
                       mib=mean((mem[t,33]-mem[t,1])/32/2**20 for t in ('0','1')),
                       psnr=mean(float(r[m]) for r in panel),
                       sphere=mean(float(r['sphere'][m]) for r in panel))
    html = Path(__file__).with_name('wall.html').read_text(encoding='utf8')
    html = html.replace('/*PANEL*/',json.dumps(panel)).replace('/*METHODS*/',json.dumps(data))
    with (out/'index.html').open('x',encoding='utf8') as f:
        f.write(html)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    torch.set_num_threads(2)
    build(p.parse_args().out)
