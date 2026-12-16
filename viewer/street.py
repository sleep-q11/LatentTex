"""Street renderer with shared geometry and the actual 2K GPU decoders."""
import argparse
import json
from pathlib import Path

import moderngl as gl
import numpy as np
from PIL import Image

from scripts.bistro_fit import PANEL, PBR, OUT, name
from viewer.plan_budget import packages, read, verify_files
from viewer.wall import Batch, prepare_packages

HERE = Path(__file__).parent
SUN = np.array([-.75,1.42,.48])
CAMERAS = [
    ((-19,2.06,16.65),(-10,2.82,11)),
    ((-12,1.85,20),(-7,1.65,16)),
    ((-11.95,1.62,14.87),(-10.63,1.02,15.91)),
    ((-14.6,1.78,12.6),(-11,2.10,11)),
    ((-16.9,1.75,14.35),(-15.84,.78,12.45)),
    ((-16.05,1.68,5.8),(-12.6,1.6,11.9)),
]


def norm(v):
    return v/max(1e-10,np.linalg.norm(v))


def look(eye,target):
    z = norm(np.subtract(eye,target))
    x = norm(np.cross([0.,1.,0.],z))
    r = np.array([x,np.cross(z,x),z])
    m = np.eye(4)
    m[:3,:3],m[:3,3] = r,-r@eye
    return m


def camera(eye,target,ratio,fov=60):
    s = 1/np.tan(np.deg2rad(fov)/2)
    a,b = .06,110.
    return np.array([[s/ratio,0,0,0],[0,s,0,0],[0,0,(a+b)/(a-b),2*a*b/(a-b)],
                     [0,0,-1,0]])@look(eye,target)


def mat(m):
    return np.ascontiguousarray(m.T,'f4').tobytes()


def program(ctx,family,film=False,audit_lod=False):
    header = '#version 450\n#extension GL_ARB_bindless_texture : require\n'
    if family in ('fixed','original'):
        frag = '#define '+family.upper()+'\nin vec2 screen;out vec4 result;flat in int asset;\n'
        frag += 'struct Surface { vec3 base; vec3 n; vec3 arm; };\n'
    elif family in ('native','neural','head'):
        frag = '' if family=='native' else '#define NEURAL_TILE\n'
        if audit_lod:
            frag += '#define NATIVE_MIPS\n'
        if family=='head':
            frag += '#define NO_GRID\n'
        frag += (HERE/'native.glsl').read_text()
    else:
        flags = {'bc':'TRADITIONAL','bcf':'BCF VECTOR NEURAL_TILE','qat4':'GATHER FOUR FUSED VECTOR NEURAL_TILE'}
        frag = '#define MULTI\n'+''.join('#define '+v+'\n' for v in flags[family].split())
        frag += (HERE/'material.frag').read_text().split('\n',1)[1].split('// Direct GGX')[0]
    lighting = (HERE/'street.frag').read_text()
    if film:
        lighting = lighting.split('    float nl=')[0]+(HERE/'film.frag').read_text()
        lighting = lighting.replace('void main(){',(HERE/'lights.glsl').read_text()+'\nvoid main(){')
    return ctx.program(vertex_shader=(HERE/'street.vert').read_text(),
                       fragment_shader=header+frag+'\n'+lighting)


class Street:
    def __init__(self,ctx,folder,film=False):
        self.ctx,self.folder = ctx,folder
        self.film = film
        data = folder/'street'
        self.ranges = {int(k):v for k,v in json.loads((data/'ranges.json').read_text()).items()}
        self.vbo,self.ibo,self.params = [ctx.buffer(np.load(data/(k+'.npy'),mmap_mode='r'))
                                          for k in ('vertices','indices','params')]
        atlas = np.load(data/'background.npy')
        self.fixed = ctx.texture_array((256,256,len(atlas)),4,atlas)
        self.fixed.build_mipmaps()
        self.programs = {}
        self.background = self.batch('fixed',[i for i in self.ranges if i not in PANEL])
        self.shadow = ctx.depth_texture((4096,4096))
        self.shadow.repeat_x,self.shadow.repeat_y = False,False
        self.shadow.compare_func = '<='
        self.depth = ctx.framebuffer(depth_attachment=self.shadow)
        self.sun = norm(np.array([.72,1.,-.87]) if film else SUN)
        self.shadow_pass()
        self.sky = ctx.program(vertex_shader="""#version 450
out vec2 xy;
void main(){xy=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(xy*2.-1.,1.,1.);}""",
            fragment_shader="""#version 450
in vec2 xy;out vec4 result;
void main(){result=vec4(mix(vec3(.92,.94,.97),vec3(.35,.64,.89),xy.y),0.);}""")
        self.sky_vao = ctx.vertex_array(self.sky,[])

    def batch(self,family,indices):
        if family not in self.programs:
            p = program(self.ctx,family,self.film)
            content = [(self.vbo,'3f 3f 4f 2f 1f','xyz','normal','tangent','uv','slot')]
            vao = self.ctx.vertex_array(p,content,self.ibo,skip_errors=True)
            self.programs[family] = (p,vao)
        commands = np.array([[self.ranges[i][0],1,self.ranges[i][1],0,0] for i in indices],'u4')
        return self.ctx.buffer(commands),len(indices)

    def shadow_pass(self):
        center = np.array([-10.,2.,12.])
        self.light = np.diag([1/23,1/23,-1/55,1])@look(center+40*self.sun,center)
        self.light[2,3] -= 40/55
        ctx = self.ctx
        p = ctx.program(vertex_shader="""#version 450
in vec3 xyz;in vec2 uv;in float slot;uniform mat4 vp;
out vec2 coord;flat out int id;
void main(){gl_Position=vp*vec4(xyz,1.);coord=uv;id=int(slot);}""",
        fragment_shader="""#version 450
in vec2 coord;flat in int id;
uniform sampler2DArray atlas;
layout(std430,binding=2) readonly buffer Params {vec4 data[];};
void main(){if(data[2*id+1].w==1. && texture(atlas,vec3(coord,data[2*id].w)).a<.45)discard;}""")
        vao = ctx.vertex_array(p,[(self.vbo,'3f 28x 2f 1f','xyz','uv','slot')],self.ibo)
        self.depth.use()
        ctx.enable_only(gl.DEPTH_TEST)
        self.depth.clear()
        p['vp'].write(mat(self.light))
        self.params.bind_to_storage_buffer(2)
        self.fixed.use(0)
        vao.render()
        vao.release()
        p.release()

    def release(self):
        for p,v in self.programs.values():
            v.release()
            p.release()
        for obj in (self.sky_vao,self.sky,self.depth,self.shadow,self.fixed,self.params,
                    self.background[0],self.vbo,self.ibo):
            obj.release()


class View:
    def __init__(self,street,label):
        self.street,self.label = street,label
        ctx,folder = street.ctx,street.folder
        self.items = []
        self.originals = None
        if label=='original':
            images = []
            for i in PANEL:
                for k in ('Diffuse','nor_gl','arm'):
                    with Image.open(PBR/name(i)/(k+'.png')) as im:
                        images.append(np.asarray(im))
            self.originals = ctx.texture_array((256,256,len(images)),3,np.stack(images))
            self.items.append(('original',street.batch('original',PANEL),None))
        else:
            row, = [r for r in read(folder/'plans.csv') if r['label']==label]
            path = folder/'plans'/row['name']
            frozen = json.loads((folder/'freeze.json').read_text())['files']
            verify_files(folder,{f:h for f,h in frozen.items() if f.startswith('plans/'+row['name']+'/')})
            entries = list(packages(path))
            if [p.parent.name for _,_,p in entries]!=[name(i) for i in PANEL]:
                raise ValueError('Panel order mismatch')
            for family,items in prepare_packages(entries).items():
                cmd = street.batch(family,[PANEL[i] for i,_,_ in items])
                batch = Batch(ctx,family,items,program=street.programs[family][0])
                self.items.append((family,cmd,batch))
        self.cam = CAMERAS[0]
        self.ev,self.highlight = .16,0

    def draw(self,film=None,mirror=False):
        s = self.street
        ctx = s.ctx
        ctx.disable(gl.DEPTH_TEST)
        if not film:
            s.sky_vao.render(vertices=3)
        ctx.enable_only(gl.DEPTH_TEST)
        eye,target = self.cam
        vp = camera(eye,target,ctx.viewport[2]/ctx.viewport[3],film.fov if film else 60)
        s.shadow.use(8)
        s.params.bind_to_storage_buffer(2)
        for family,(cmd,count),b in [('fixed',s.background,None),*self.items]:
            p,vao = s.programs[family]
            if family=='fixed':
                s.fixed.use(9)
                p['fixedTex'] = 9
            elif family=='original':
                self.originals.use(9)
                p['originals'] = 9
            else:
                b.table.bind_to_storage_buffer(0)
                if b.heads:
                    b.heads.bind_to_storage_buffer(1)
            p['VP'].write(mat(vp))
            p['lightVP'].write(mat(s.light))
            p['depthTex'] = 8
            p['eye'],p['sun'] = tuple(eye),tuple(s.sun)
            p['highlight'],p['ev'] = self.highlight,self.ev
            if film:
                film.bind(p,mirror)
            vao.render_indirect(cmd,mode=gl.TRIANGLES,count=count)

    def release(self):
        for _,(cmd,_),b in self.items:
            cmd.release()
            if b:
                b.release()
        if self.originals:
            self.originals.release()


def capture(folder,label,out):
    out.mkdir(parents=True)
    ctx = gl.create_standalone_context(require=450)
    street = Street(ctx,folder)
    v = View(street,label)
    fb = ctx.simple_framebuffer((960,540),components=4)
    for i,cam in enumerate(CAMERAS):
        fb.use()
        fb.clear()
        v.cam = cam
        v.draw()
        img = Image.frombytes('RGBA',fb.size,fb.read(components=4)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        print(i,np.mean(np.asarray(img)[...,3]>0),ctx.error)
        img.convert('RGB').save(out/f'{i}.jpg',quality=93)
    v.release()
    fb.release()
    street.release()
    ctx.release()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    p.add_argument('--label',default='original')
    p.add_argument('--capture',type=Path,required=True)
    a = p.parse_args()
    capture(a.out,a.label,a.capture)
