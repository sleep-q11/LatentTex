"""Evaluate independent, joint and uncompressed hold-out interpolation."""
import argparse
import csv
import json
from pathlib import Path
from statistics import mean

import moderngl as gl
import numpy as np

from scripts.rust_pca import interpolate, load_decoded, synthesize
from scripts.weather_fit import read_source
from src.ggx import VERTEX
from src.ntc import digest, save

ANGLES = (.08, .55, 1.15)
SHADER = Path('src/weather.glsl')


class Renderer:
    def __init__(self):
        self.ctx = gl.create_standalone_context(require=450)
        self.prog = self.ctx.program(vertex_shader=VERTEX,fragment_shader="""#version 450
in vec2 screen;
out vec4 result;
uniform sampler2D base, params;
uniform int profile;
uniform float angle;
""" + SHADER.read_text(encoding='utf8') + """
void main() {
    vec3 L = vec3(sin(angle),0.,cos(angle));
    result = vec4(weatherShade(texture(base,screen).rgb, texture(params,screen).rgb, profile, L),1.);
}
""")
        self.prog['base'] = 0
        self.prog['params'] = 1
        self.vao = self.ctx.vertex_array(self.prog,[])

    def setup(self, info):
        n = info['size']
        self.side = n
        self.prog['profile'] = int(info['model']=='TS')
        self.fbo = self.ctx.simple_framebuffer((n,n))
        self.fbo.use()
        self.tex = [self.ctx.texture((n,n),3) for _ in range(2)]
        for i, tex in enumerate(self.tex):
            tex.filter = (gl.NEAREST,gl.NEAREST)
            tex.use(i)

    def render(self, x):
        for tex,a in zip(self.tex, np.split(x,2,axis=2)):
            tex.write(np.ascontiguousarray(a))
        views = []
        for angle in ANGLES:
            self.prog['angle'] = angle
            self.vao.render(vertices=3)
            views.append(np.frombuffer(self.fbo.read(alignment=1), 'u1').reshape(self.side,self.side,3))
        if self.ctx.error!='GL_NO_ERROR':
            raise RuntimeError('OpenGL error')
        return np.stack(views)

    def release(self):
        for obj in [self.fbo,*self.tex]:
            obj.release()


def read_model(folder, model):
    package = folder/'package'
    stats = json.loads((folder/'stats.json').read_text())
    if (stats['sha256']!={p.name:digest(p) for p in package.iterdir()}
            or stats['bytes']!=sum(p.stat().st_size for p in package.iterdir())):
        raise ValueError(folder)
    if (package/'curves.npz').exists():
        with np.load(package/'curves.npz') as archive:
            meta = dict(archive)
        if meta['profile']!=model+'-v1':
            raise ValueError(meta['profile'])
        codes = load_decoded(folder/'decoded',4)
        scores = codes*meta['step'] + meta['lo']
        return stats, lambda t:synthesize(scores,meta,t)
    return stats, load_decoded(folder/'decoded',3).astype('f4')


def predictors(run, samples, anchors, model):
    methods, sizes, timings = {}, {}, {}
    for k, ts in anchors.items():
        if k!='ends':
            stats, methods[k] = read_model(run/k,model)
            sizes[k] = stats['bytes']
            timings[k] = stats['seconds']
        methods['raw_'+k] = lambda f,ts=ts:interpolate(ts,[samples[t] for t in ts],f)
    standalone = {t:read_model(run/f't{t}',model) for t in anchors['five']}
    for k in ['ends','five']:
        name = 'ntc_'+k
        ts = anchors[k]
        methods[name] = lambda f,ts=ts:interpolate(ts,[standalone[t][1] for t in ts],f)
        sizes[name] = sum(standalone[t][0]['bytes'] for t in ts)
        timings[name] = sum(standalone[t][0]['seconds'] for t in ts)
    # Secondary control for the interactive demo. Same decoded coefficient maps,
    # with all internal time knots disabled.
    ends = anchors['ends']
    endpoint_maps = [methods['full'](t) for t in ends]
    methods['full_ends'] = lambda t:interpolate(ends,endpoint_maps,t)
    sizes['full_ends'] = sizes['full']
    return methods, sizes, timings


def evaluate(renderer, source, run):
    split = json.loads((run/'split.json').read_text())
    info,data = read_source(source)
    if info!=split['info']:
        raise ValueError('Source file changed')
    times = info['times']
    refs = dict(zip(times,data))
    anchors = split['anchors']
    training = {t:refs[t] for t in anchors['full']}
    methods,sizes,timings = predictors(run,training,anchors,info['model'])
    rows,summary = compare(renderer,info,refs,split['test'],source.name,methods)
    return rows, dict(split=split, bytes=sizes, encode_seconds=timings, scores=summary)


def compare(renderer, info, refs, test_times, material, methods, diagnostic=None):
    """Share the exact same held-out frames, lighting and differences across codecs."""
    times = info['times']
    renderer.setup(info)
    rows = []
    previous = {}
    n = 5 if info['model']=='TS' else 6
    for f in [times[0], *test_times, times[-1]]:
        ref = refs[f]
        actual = renderer.render(ref)
        for name, fn in methods.items():
            x = np.rint(fn(f).clip(0,255)).astype('u1')
            views = renderer.render(x)
            error = views.astype('f4') - actual
            mse = np.mean(error**2,axis=(1,2,3),dtype='f8')
            psnr = 10*np.log10(255**2/np.maximum(mse,1e-12))
            diff = np.abs(x.astype('f4')-ref)
            delta = np.mean((error-previous[name])**2,dtype='f8') if name in previous else None
            rows.append(dict(material=material,time=f,group='test' if f in test_times else 'end',
                             method=name,psnr=psnr.mean(),front=psnr[0],middle=psnr[1],side=psnr[2],
                             color_mae=diff[:,:,:3].mean(dtype='f8'),aux_mae=diff[:,:,3:n].mean(dtype='f8'),
                             change_mse=delta,display_mean=views[1].mean(),reference_mean=actual[1].mean()))
            if diagnostic is not None:
                rows[-1].update(diagnostic(error))
            previous[name] = error
    renderer.release()
    summary = {}
    for key in methods:
        test = [r for r in rows if r['method']==key and r['group']=='test']
        scores = {k:mean(r[k] for r in test) for k in ('psnr','color_mae','aux_mae')}
        scores['change_rmse'] = np.sqrt(mean(r['change_mse'] for r in rows
                                              if r['method']==key and r['change_mse'] is not None))
        summary[key] = scores
    print(material,{k:round(float(v['psnr']),2) for k,v in summary.items()},flush=True)
    return rows, summary


def report(source, run, names, dest):
    dest.mkdir(parents=True)
    renderer = Renderer()
    results, rows = {}, []
    for name in names:
        batch, results[name] = evaluate(renderer, source/name, run/name)
        rows.extend(batch)
    save(dest/'summary.json',dict(angles=ANGLES,shader=digest(SHADER),
         renderer=renderer.ctx.info['GL_RENDERER'],materials=results))
    with (dest/'scores.csv').open('x',newline='',encoding='utf8') as stream:
        writer = csv.DictWriter(stream,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('run',type=Path)
    p.add_argument('dest',type=Path)
    p.add_argument('materials',nargs='+')
    args = p.parse_args()
    report(args.source,args.run,args.materials,args.dest)
