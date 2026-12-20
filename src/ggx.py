"""GGX evaluation of baked and reconstructed PBR maps."""
from pathlib import Path

import moderngl as gl
import numpy as np

SIDE = 512
VERTEX = """#version 330
out vec2 screen;
void main() {
    screen=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    gl_Position=vec4(screen*2.-1.,0,1);
}"""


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
        frag = Path(__file__).with_suffix('.frag').read_text(encoding='utf8')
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
