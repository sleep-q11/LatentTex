"""Build the offline comparison next to the unmodified GPU captures."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean, median


def read(path):
    with path.open(encoding='utf8') as f:
        return list(csv.DictReader(f))


def build(path):
    info,regions = [json.loads((path/f'{key}.json').read_text(encoding='utf8'))
                    for key in ('run','regions')]
    times = read(path/'gpu.csv')
    resident = read(path/'resident.csv')
    scores = read(path/'scores.csv')
    plans = {}
    for p in info['plans']:
        key = p['label']
        fields = ('visible','full','flip','ssim','ms','neural','pixels','different_id')
        views = [{k:float(r[k]) for k in fields} for r in scores if r['label']==key]
        assert len(views)==6
        avg = {k:mean(v[k] for v in views) for k in fields}
        avg['ms'] = median(float(t[key]) for t in times)
        plans[key] = dict(memory=float(p['repeat']),count=int(p['neural']),avg=avg,views=views)
    for i in range(6):
        for label in ['original',*plans]:
            if not (path/f'{i}_{label}.png').is_file():
                raise FileNotFoundError(label)
    data = dict(plans=plans,regions=regions,resident=resident,audit=read(path/'audit.csv'))
    template = Path(__file__).with_name('film.html').read_text(encoding='utf8')
    (path/'index.html').write_text(template.replace('/*DATA*/',json.dumps(data,allow_nan=False)),
                                  encoding='utf8')
    for key,p in plans.items():
        print(key,p['memory'],*[round(p['avg'][k],6) for k in ('visible','full','ssim','flip','ms')])


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    build(parser.parse_args().folder)
