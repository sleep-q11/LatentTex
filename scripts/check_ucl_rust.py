"""Read baked PNGs back from disk and render them with LatentTex's GGX shader."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

from src.ntc import rgb
from src.ggx import GGX


def check(root):
    meta = json.loads((root / 'bake.json').read_text(encoding='utf-8'))
    size = meta['size']
    engine = GGX()
    views = [('plane', .14, 1, 0, 0, 1.5, 1, 0), ('sphere', -.6, .97, .2, .1, 1.5, 1, 0)]
    rows, previews = [], []
    for entry in meta['frames']:
        folder = root / f"{entry['frame']:03d}"
        maps = {}
        for name in ('Diffuse', 'nor_gl', 'arm', 'Roughness', 'Metallic', 'RustMask'):
            a = rgb(folder / (name + '.png'))
            if a.shape != (size, size, 3):
                raise ValueError(folder / name)
            maps[name] = a
        arm = maps['arm']
        if not (np.all(arm[:, :, 0] == 255) and np.all(maps['Metallic'] == 255)
                and np.all(arm[:, :, 1:2] == maps['Roughness'])
                and np.all(arm[:, :, 2:3] == maps['Metallic'])):
            raise ValueError(f'ARM packing mismatch in {folder}')
        n = maps['nor_gl'].astype('f4') / 127.5 - 1
        norm_error = float(np.abs(np.linalg.norm(n, axis=2) - 1).max())
        if norm_error > .007 or n[:, :, 2].min() < 0:
            raise ValueError(f'Invalid tangent normals in {folder}')
        for name, metric in [('Roughness', 'roughness_mean'), ('RustMask', 'rust_mean')]:
            if abs(maps[name].mean()/255 - entry[metric]) > .5/255 + 1e-6:
                raise ValueError(f'Quantization mismatch for {folder / name}')
        images = engine.render([maps['Diffuse'], maps['nor_gl'][:, :, :2], arm], views)
        for view, image in zip(views, images):
            Image.fromarray(image).save(folder / (view[0] + '.png'))
        previews.append(images[0])
        rows.append(dict(frame=entry['frame'], normal_length_error=norm_error,
                         hashes={k: sha256(v.tobytes()).hexdigest() for k, v in maps.items()}))

    distinct = {k: len({r['hashes'][k] for r in rows}) for k in rows[0]['hashes']}
    report = dict(distinct=distinct, renderer=engine.ctx.info['GL_RENDERER'], views=views, checks=rows)
    (root / 'checks.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    indices = sorted(set([0, len(rows)//2, len(rows)-1]))
    Image.fromarray(np.concatenate([previews[i] for i in indices], axis=1)).save(root / 'preview.png')
    write_gallery(root, meta['frames'])
    print('Preview frames', [rows[i]['frame'] for i in indices])
    print('Distinct maps', distinct)
    return report


def write_gallery(root, frames):
    cards = []
    for row in frames:
        f = row['frame']
        links = ' · '.join(f'<a href="{f:03d}/{name}.png">{title}</a>' for name, title in [
            ('Diffuse', '基础色'), ('nor_gl', '法线'), ('Roughness', '粗糙度'),
            ('Metallic', '金属度'), ('arm', 'ARM'), ('RustMask', '锈迹遮罩')])
        cards.append(f"""<article><h2>第 {f} 帧</h2>
        <div><a href="{f:03d}/plane.png"><img src="{f:03d}/plane.png" alt="平面"></a>
        <a href="{f:03d}/sphere.png"><img src="{f:03d}/sphere.png" alt="球面"></a></div>
        <p>平均锈迹权重 {row['rust_mean']:.1%}　平均粗糙度 {row['roughness_mean']:.3f}</p>
        <p>{links}</p></article>""")
    page = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>LatentTex · 金属生锈</title><style>
    body{background:#16191c;color:#eee;font:15px/1.6 system-ui;margin:3vw auto;width:94%;max-width:1400px}
    main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(400px,100%),1fr));gap:18px}
    article{background:#22282e;padding:0 16px 4px;border-radius:12px}
    div{display:grid;grid-template-columns:1fr 1fr;gap:5px}img{width:100%;display:block}
    a,h2{color:#ffbd8f}h2{font-size:18px}p{color:#c1c9d1}
    </style><h1>金属生锈 · 烘焙对照</h1>
    <p>固定光照下的 GGX 预览。点击图像查看渲染，点击下方通道打开贴图。金属度恒为 1，ARM 中的 AO 使用常量 1。</p>
    <main>""" + ''.join(cards) + """</main><p>来源　Chen Liu &amp; Tobias Ritschel ·
    <a href="https://doi.org/10.5522/04/27284667">UCL Dynamic Flash Video Data</a> ·
    <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> · metal_rusting.blend，经烘焙和渲染</p></html>"""
    (root / 'index.html').write_text(page, encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    check(parser.parse_args().root)
