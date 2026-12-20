"""Generate a local, self-contained WebGL2 weather lab from the delivery packages."""
from base64 import b64encode
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json

import numpy as np

from scripts.rust_demo import coefficients
from scripts.rust_pca import decode, load_decoded
from scripts.weather_eval import SHADER, read_model
from src.ggx import VERTEX
from src.ntc import digest


LABELS = {'sand':'沙地','rock':'岩石','wood':'木材','brick':'砖面'}


def export(run, report, name, tmp):
    package = run/name/'full/package'
    result = report['materials'][name]
    info = result['split']['info']
    stat,_ = read_model(package.parent,info['model'])
    if stat['bytes']!=result['bytes']['full']:
        raise ValueError(name)
    codes = decode(package,tmp/name)
    if not np.array_equal(codes,load_decoded(package.parent/'decoded',4)):
        raise ValueError('Decode differs from measured maps')
    with np.load(package/'curves.npz') as z:
        times = z['frames'].tolist()
        table = coefficients(z)
    if times!=result['split']['anchors']['full'] or len(times)>20:
        raise ValueError(times)
    return dict(name=name,label=LABELS[name], ts=info['model']=='TS', size=info['size'],
                source=info['source'].split('.')[0],times=times, table=table.tolist(),
                bytes=stat['bytes'],baseline=result['bytes']['ntc_five'],test=len(result['split']['test']),
                scores={k:round(v['psnr'],2) for k,v in result['scores'].items()},
                codes=[b64encode(v.tobytes()).decode('ascii') for v in np.split(codes,2,axis=2)])


def build(run, report_path, out):
    report = json.loads(report_path.read_text(encoding='utf8'))
    if report['shader']!=digest(SHADER):
        raise ValueError('Shader changed since evaluation')
    with TemporaryDirectory(dir=out.parent) as tmp:
        materials = [export(run,report,k,Path(tmp)) for k in LABELS]
    version = '#version 300 es\nprecision highp float;\nprecision highp int;\n'
    shader = Path(__file__).with_name('weather.frag').read_text(encoding='utf8')
    data = dict(items=materials, vertex=version+VERTEX.split('\n',1)[1],
                fragment=version+SHADER.read_text(encoding='utf8')+'\n'+shader)
    page = Path(__file__).with_name('weather.html').read_text(encoding='utf8')
    with out.open('x',encoding='utf8') as f:
        f.write(page.replace('@@DATA@@',json.dumps(data,ensure_ascii=False,separators=(',',':'))))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('run',type=Path)
    p.add_argument('report',type=Path)
    p.add_argument('out',type=Path)
    args = p.parse_args()
    build(args.run,args.report,args.out)
