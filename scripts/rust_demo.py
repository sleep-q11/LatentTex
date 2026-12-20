"""Build an offline WebGL2 preview from a delivered 8-channel PCA package."""
import argparse
from base64 import b64encode
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from scripts.rust_pca import decode
from src.ggx import VERTEX


def coefficients(meta):
    """Fold the UNORM ranges into six affine functions per time for GPU sampling."""
    frames = meta['frames']
    basis = meta['basis'].reshape(8, len(frames), 6).transpose(1, 2, 0)
    bias = (meta['mean'].reshape(-1, 6) + basis @ meta['lo']) / 255
    return np.concatenate((basis * meta['step'], bias[..., None]), axis=-1).astype('f4')


def shader_sources():
    # Share the benchmark lighting and geometry code. Preview filters the eight
    # coefficient channels directly, bypassing the offline 8-bit PBR round trip.
    header = '#version 300 es\nprecision highp float;\nprecision highp int;'
    src = Path('src/ggx.frag').read_text(encoding='utf8')
    start = src.index('uniform sampler2D')
    end = src.index('const float pi')
    src = src[:start] + """uniform highp sampler2D grid0,grid1;
uniform vec4 low[6],high[6];
uniform float bias[6];
float readPBR(int i, vec4 a, vec4 b) {
    return clamp(dot(a,low[i])+dot(b,high[i])+bias[i],0.,1.);
}
""" + src[end:src.index('    vec2 xy=texture')] + """    vec4 a=texture(grid0,uv), b=texture(grid1,uv);
    vec3 base=vec3(readPBR(0,a,b),readPBR(1,a,b),readPBR(2,a,b));
    vec2 xy=vec2(readPBR(3,a,b),readPBR(4,a,b))*2.-1.;
    vec3 n=normalize(vec3(xy,sqrt(max(0.,1.-dot(xy,xy)))));
    vec3 arm=vec3(1.,readPBR(5,a,b),1.);
    result=vec4(shade(Surface(base,n,arm),frame),1.);
}"""
    return [header + '\n' + s.split('\n', 1)[1] for s in (VERTEX, src)]


def build(package, out):
    with TemporaryDirectory(dir=out.parent) as d:
        codes = decode(package, Path(d)/'decoded')
    if codes.shape != (1024, 1024, 8):
        raise ValueError('This preview expects eight 1K channels')
    with np.load(package/'curves.npz') as meta:
        payload = dict(times=meta['frames'].tolist(), curves=coefficients(meta).tolist(),
                       size=codes.shape[0], shaders=shader_sources(),
                       bytes=sum((package/p).stat().st_size for p in ('material.ntc','curves.npz')),
                       grids=[b64encode(a.tobytes()).decode('ascii') for a in np.split(codes,2,axis=2)])
    template = Path(__file__).with_name('rust_demo.html').read_text(encoding='utf8')
    with out.open('x', encoding='utf8') as file:
        file.write(template.replace('@@PAYLOAD@@', json.dumps(payload, separators=(',',':'))))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('package', type=Path)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    build(args.package, args.out)
