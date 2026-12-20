"""A fixed GGX renderer for every round-trip, independent preview and test commands."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from statistics import mean

import moderngl as gl
import numpy as np
from PIL import Image
import yaml

from scripts.native4k import decode
from scripts.ntc_fit import CLI,OUT,KEYS,GROUPS,RATES,rgb,digest,save
from src.ntc_select import choose
from src.view_metrics import mask_for,quality
from viewer.profile import csv_out
from viewer.render import VERTEX

VIEW = Path('configs/views.yaml')
SIDE = 512
ARMS = (*RATES,'bc')
MAT = Path(__file__).with_name('material.frag')


def bundle(out,g,n,arm):
    return out/'bc'/g/n if arm=='bc' else out/g/n/arm


def load_maps(out,g,n,arm):
    d = out/g/n
    if arm=='bc':
        side = json.loads((d/'meta.json').read_text())['side']
        raw = bundle(out,g,n,'bc')
        return [decode((raw/(k+'.bc')).read_bytes(),side,k=='nor_gl')[...,:c]
                for k,c in zip(KEYS,[3,2,3])]
    if arm!='ref':
        d = d/arm/'decoded'
    return [rgb(d/(k+'.png'))[...,:c] for k,c in zip(KEYS,[3,2,3])]


def audit(out,g,n,arms):
    folder = out/g/n
    meta = json.loads((folder/'meta.json').read_text())
    checks = [(folder/k,h) for k,h in meta['hashes'].items()]
    stats = {}
    for arm in arms:
        d = bundle(out,g,n,arm)
        row = json.loads((d/'stats.json').read_text())
        stats[arm] = row
        if arm=='bc':
            checks.extend((d/k,h) for k,h in row['hashes'].items())
            for k,x in zip(KEYS,load_maps(out,g,n,'ref')):
                if hashlib.sha256(x.tobytes()).hexdigest()!=row['inputs'][k]:
                    raise ValueError('BC reference input mismatch')
        else:
            checks.append((d/'material.ntc',row['sha256']))
            checks.extend((d/'decoded'/k,h) for k,h in row['decoded'].items())
            if row['bytes']!=(d/'material.ntc').stat().st_size or len(row['decoded'])!=3:
                raise ValueError(d)
    for path,h in checks:
        if digest(path)!=h:
            raise ValueError(path)
    return dict(meta=meta,arms=stats)


def normals(x):
    xy = x.astype('f4')*(2/255)-1
    z = np.sqrt(np.maximum(0,1-(xy*xy).sum(2)))
    a = np.dstack([xy,z])
    return a/np.maximum(1e-8,np.linalg.norm(a,axis=2,keepdims=True))


def metrics(ref,maps):
    count = len(ref[0])**2
    sums = np.zeros(5)
    for y in range(0,len(ref[0]),128):
        sl = slice(y,y+128)
        d = (ref[0][sl].astype('f4')-maps[0][sl])/255
        a,b = normals(ref[1][sl]),normals(maps[1][sl])
        angle = np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=-1),(a*b).sum(2)))
        diff = np.abs(ref[2][sl].astype('f4')-maps[2][sl])/255
        sums += [(d*d).sum(dtype='f8')/3,angle.sum(dtype='f8'),*diff.sum((0,1),dtype='f8')]
    mse,angle,ao,rough,metal = sums/count
    return dict(color_db=-10*np.log10(max(mse,1e-15)),angle_deg=angle,ao_mae=ao,
                rough_mae=rough,metal_mae=metal)


class GGX:
    def __init__(self):
        self.ctx = gl.create_standalone_context(require=450)
        src = MAT.read_text()
        # Retain the existing geometry, lights and BRDF, using the same XY normal
        # reconstruction and texture filtering for raw, NTC and CPU-decoded BC.
        frag = """#version 450
in vec2 screen;
out vec4 result;
uniform int model,channel;
uniform float lightAngle,exposure,zoom;
uniform vec2 pan;
uniform vec3 lighting;
uniform sampler2D baseMap,xyMap,armMap;
const float pi=3.14159265;
struct Surface {vec3 base; vec3 n; vec3 arm;};
""" + src[src.index('vec3 shade('):src.index('void main(){')]
        frag += """void main(){
    vec2 uv=screen;
    vec2 p=(screen-.5)*2./zoom;
""" + src[src.index('    mat3 frame=mat3(1.);'):src.index('    if(viewMode==3)')]
        frag += """
    vec2 xy=texture(xyMap,uv).rg*2.-1.;
    vec3 n=normalize(vec3(xy,sqrt(max(0.,1.-dot(xy,xy)))));
    result=vec4(shade(Surface(texture(baseMap,uv).rgb,n,texture(armMap,uv).rgb),frame),1.);
}"""
        self.p = self.ctx.program(vertex_shader=VERTEX,fragment_shader=frag)
        self.vao = self.ctx.vertex_array(self.p,[])
        self.fb = self.ctx.simple_framebuffer((SIDE,SIDE))
        self.fb.use()
        self.p['exposure'] = .4
        for i,k in enumerate(('baseMap','xyMap','armMap')):
            self.p[k] = i

    def render(self,maps,views):
        tex = []
        for i,a in enumerate(maps):
            h,w,c = a.shape
            if h!=w or c!=[3,2,3][i]:
                raise ValueError(a.shape)
            t = self.ctx.texture((w,h),c,np.ascontiguousarray(a))
            t.use(i)
            tex.append(t)
        images = []
        for shape,angle,zoom,u,v,d,f,tilt in views:
            self.p['model'] = ('plane','sphere','tilt','wave').index(shape)
            self.p['lightAngle'],self.p['zoom'] = angle,zoom
            self.p['pan'],self.p['lighting'] = (u,v),(d,f,tilt)
            self.vao.render(vertices=3)
            images.append(np.frombuffer(self.fb.read(),'u1').reshape(SIDE,SIDE,3)[::-1])
        for t in tex:
            t.release()
        if self.ctx.error!='GL_NO_ERROR':
            raise RuntimeError('OpenGL')
        return images


def evaluate(out,g,test=False):
    stage = 'test' if test else 'preview'
    dest = out/g
    views = yaml.safe_load(VIEW.read_text())[stage][:4]
    masks = [mask_for(v,SIDE) for v in views]
    if test:
        freeze = json.loads((dest/'freeze.json').read_text())
        if freeze['shader']!=digest(MAT) or freeze['views']!=digest(VIEW):
            raise ValueError('Frozen views changed')
    engine = GGX()
    records,selection,sources,attrs = [],{},{},[]
    arms = (ARMS if g=='dev' else (*ARMS,'fixed')) if test else RATES
    for n in GROUPS[g]:
        meta = audit(out,g,n,arms)
        if test:
            if freeze['sources'][n]['meta']!=meta['meta'] or any(
                    freeze['sources'][n]['arms'][k]!=meta['arms'][k] for k in RATES):
                raise ValueError('Frozen package changed')
            target = dest/n/'renders'
            target.mkdir(exist_ok=True)
        sources[n] = meta
        ref = load_maps(out,g,n,'ref')
        original = engine.render(ref,views)
        selection[n] = {}
        for arm in arms:
            maps = load_maps(out,g,n,arm)
            render = engine.render(maps,views)
            if test:
                attrs.append(dict(material=n,arm=arm,**metrics(ref,maps)))
                for j,img in enumerate(render):
                    Image.fromarray(img).save(target/f'{arm}_{j}.png',compress_level=1)
                    if arm=='mid':
                        Image.fromarray(original[j]).save(target/f'ref_{j}.png',compress_level=1)
            scores = [quality(x,y,mask,device='cuda',perceptual=test)
                      for x,y,mask in zip(original,render,masks)]
            records.extend(dict(material=n,arm=arm,view=j,**s) for j,s in enumerate(scores))
            selection[n][arm] = (meta['arms'][arm]['bytes'],mean(s['psnr'] for s in scores))
        print(stage,n,[round(x[1],3) for x in selection[n].values()],flush=True)
    csv_out(dest/f'{stage}.csv',records)
    if test:
        csv_out(dest/'attributes.csv',attrs)
        save(dest/'bc.json',{n:r['arms']['bc'] for n,r in sources.items()})
        if g!='dev':
            save(dest/'fixed.json',{n:dict(stats=r['arms']['fixed'],manifest=json.loads(
                 (dest/n/'fixed.json').read_text())) for n,r in sources.items()})
    else:
        save(dest/'freeze.json',dict(group=g,shader=digest(MAT),views=digest(VIEW),
             exe=digest(CLI),git=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
             renderer=engine.ctx.info['GL_RENDERER'],sources=sources,**choose(selection)))


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    p.add_argument('--groups',nargs='+',choices=GROUPS,default=list(GROUPS))
    p.add_argument('--test',action='store_true')
    a = p.parse_args()
    for g in a.groups:
        evaluate(a.out,g,a.test)
