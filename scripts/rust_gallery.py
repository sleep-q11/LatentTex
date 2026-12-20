"""Create an offline comparison from a completed eval_rust run."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image


def gallery(root):
    report = json.loads((root/'summary.json').read_text())
    with (root/'scores.csv').open(encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    frames = sorted({int(r['frame']) for r in rows})
    if 'impact32' in report['bytes']:
        high = 'impact32'
        names = {high:'加权 32k + 探针 4k', 'uniform36':'等权 36k', 'uniform32':'等权 32k',
                 'impact':'加权 4k + 探针 4k', 'uniform8':'等权 8k', 'uniform':'等权 4k'}
    else:
        compact, high = report['chosen']
        names = {high:'PCA + NTC · 质量', compact:'PCA + NTC · 紧凑'}
    names.update(independent='逐帧 NTC', ends='首尾 NTC 插值')
    for key in report['bytes']:
        if key.startswith('k') and key not in names:
            names[key] = 'PCA + NTC · '+key.split('_')[0]+' · '+('小' if key.endswith('_3.75') else '大')
    scores = {}
    for row in rows:
        if row['method'] not in names or int(row['view'])>=3:
            continue
        stem = f"{int(row['frame']):03d}/{row['method']}_{row['view']}"
        scores[stem] = 'PSNR %.2f dB　SSIM %.4f　FLIP %.4f' % tuple(
            float(row[k]) for k in ('psnr', 'ssim', 'flip'))
        if not (root/(stem+'.png')).is_file():
            raise FileNotFoundError(stem)
    lookup = dict(frames=frames, fitted=sorted({int(r['frame']) for r in rows if r['group']=='fit'}),
                  sizes=report['bytes'], names=names, scores=scores)
    if high == 'impact32':
        with (root.parent/'timing/coverage.csv').open(encoding='utf8') as stream:
            values = {(r['method'],int(r['frame'])):r for r in csv.DictReader(stream)}
        lookup['coverage'] = [[t, float(r['reference']), float(r['estimate']),
                               float(values['impact_ends',t]['estimate'])]
                              for (k,t),r in values.items() if k == high]
    table = []
    for key, name in names.items():
        nums = [report[g][key]['psnr'] for g in ('fit','test')]
        table.append(f'<tr><td>{name}</td><td>{report["bytes"][key]:,}</td><td>{nums[0]:.2f}</td><td>{nums[1]:.2f}</td></tr>')
    template = Path(__file__).with_name('rust_gallery.html').read_text(encoding='utf8')
    html = template.replace('@@DATA@@', json.dumps(lookup,ensure_ascii=False)).replace('@@ROWS@@',''.join(table))
    (root/'index.html').write_text(html, encoding='utf8')
    for f in (('041','053') if high == 'impact32' else ('039','057')):
        for view in [0, 1]:
            strip = [np.asarray(Image.open(root/f'{f}/{k}_{view}.png')) for k in ('ref',high,'ends')]
            Image.fromarray(np.hstack(strip)).save(root/f'compare_{f}_{view}.png')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    gallery(parser.parse_args().root)
