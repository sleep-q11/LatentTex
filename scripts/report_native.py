"""Build the 2M comparison locally alongside unmodified frame captures."""
import argparse
import json
from pathlib import Path
from statistics import mean,median

from scripts.film_report import read


def summary(dest):
    scores,memory,times,lod = [read(dest/f'{n}.csv') for n in ('scores','memory','gpu','lod')]
    data = {}
    for label in ('bc4k','neural','head','bc2k','bc1k'):
        mem = [r for r in memory if r['label']==label]
        views = [{k:float(r[k]) for k in ('psnr','flip','ms','ssim')} for r in scores if r['label']==label]
        if len(mem)!=2 or len(views)!=6 or len(times)!=90:
            raise ValueError('Incomplete run')
        avg = {k:mean(r[k] for r in views) for k in ('psnr','flip','ssim')}
        avg['ms'] = median(float(t[label]) for t in times)
        data[label] = dict(views=views,avg=avg,total=mean(int(r['rendered']) for r in mem)/2**20,
                           payload=int(mem[0]['payload'])/2**20)
    top = []
    for i in range(6):
        rows = [r for r in lod if int(r['view'])==i]
        top.append(100*sum(int(r['uses_top']) for r in rows)/sum(int(r['visible']) for r in rows))
    return dict(plans=data,top=top)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('dest',type=Path)
    dest = p.parse_args().dest
    data = summary(dest)
    for k in ['ref',*data['plans']]:
        for i in range(6):
            if not (dest/f'{i}_{k}.png').is_file():
                raise FileNotFoundError((i,k))
    template = Path(__file__).with_name('native.html').read_text(encoding='utf8')
    (dest/'index.html').write_text(template.replace('/*DATA*/',json.dumps(data,allow_nan=False)),encoding='utf8')
