"""HDR Bistro render path shared by the explorer and the paired captures."""
import moderngl as gl
import numpy as np

from viewer.street import HERE, camera, mat, norm

SHOTS = [
    ((-20.41,3.59,15.13),(-12.2,1.81,11.16)),
    ((-5.02,1.58,18.14),(-14.25,1.37,13.23)),
    ((-14.84,1.57,12.92),(-11.51,2.14,10.98)),
    ((-9.85,1.52,16.42),(-11.17,1.22,15.31)),
    ((-17.42,1.47,13.68),(-15.73,.92,12.51)),
    ((-14.12,1.57,5.84),(-13.55,1.46,11.9)),
]


class Film:
    def __init__(self,ctx,size):
        self.ctx = ctx
        self.night,self.fov = True,55
        self.hdr = ctx.texture(tuple(x*2 for x in size),4,dtype='f2')
        self.hdr.repeat_x = self.hdr.repeat_y = False
        self.depth = ctx.depth_texture(self.hdr.size)
        self.depth.compare_func = ''
        self.depth.filter = gl.NEAREST,gl.NEAREST
        self.depth.repeat_x = self.depth.repeat_y = False
        self.fb = ctx.framebuffer(self.hdr,self.depth)
        self.ref = ctx.texture(size,4,dtype='f2')
        self.ref.repeat_x = self.ref.repeat_y = False
        self.rz = ctx.depth_renderbuffer(self.ref.size)
        self.rfb = ctx.framebuffer(self.ref,self.rz)
        self.post = ctx.program(vertex_shader="""#version 450
out vec2 uv;
void main(){uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(uv*2.-1.,0.,1.);}""",
                                fragment_shader=(HERE/'resolve.frag').read_text())
        self.vao = ctx.vertex_array(self.post,[])
        self.post['hdr'],self.post['zbuf'] = 12,13
        n = norm(np.array([-.37,0.,.93]))
        self.plane = (*n,-n@[-8.,0.,14.2])

    def bind(self,p,mirror):
        p['night'],p['mirror'] = self.night,mirror
        p['plane'] = self.plane
        if 'reflection' in p:
            p['reflection'] = 14
            p['reflectedVP'].write(mat(self.vp))

    def draw(self,view,target):
        n = np.array(self.plane[:3])
        def reflect(point):
            return point-2*n*(n@point+self.plane[3])
        sky = (.024,.039,.084) if self.night else (2.7,3.4,4.4)
        cam = view.cam
        view.cam = tuple(map(reflect,cam))
        self.vp = camera(*view.cam,self.ref.width/self.ref.height,self.fov)
        self.hdr.use(14)
        self.rfb.use()
        self.rfb.clear(*sky,0.)
        view.draw(self,mirror=True)
        view.cam = cam
        self.ref.use(14)
        self.fb.use()
        self.fb.clear(*sky,0.)
        view.draw(self)
        self.ctx.disable(gl.DEPTH_TEST)
        target.use()
        self.hdr.build_mipmaps(0,7)
        self.hdr.use(12)
        self.depth.use(13)
        self.post['night'] = self.night
        self.vao.render(vertices=3)

    def release(self):
        for obj in (self.vao,self.post,self.rfb,self.ref,self.rz,self.fb,self.hdr,self.depth):
            obj.release()
