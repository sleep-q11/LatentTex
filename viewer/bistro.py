"""Interactive Bistro walk-through. Single-plan view, synchronized split and error."""
import argparse
import math
from pathlib import Path

import glfw
import moderngl as gl
import numpy as np
from OpenGL import GL
from PIL import Image
from imgui_bundle import imgui as ui
from imgui_bundle.python_backends.glfw_backend import GlfwRenderer

from viewer.__main__ import style, MINT, MUTED
from viewer.street import CAMERAS, OUT, Street, View, read, norm
from viewer.film import Film, SHOTS as FILM_CAMERAS

LABELS = ('original','bc_2048','mix_2048','open_2048')
TITLES = ['Reference  /  RGB + N + ARM','Optimized BC','Hybrid  /  max 9','Hybrid  /  uncapped']
MODES = ['Explore','BC  |  Selected','Reference  |  Selected','Error vs reference  x8','Neural coverage']
SHOTS = ['Corner','Terrace','Table','Entrance','Scooter','Side street']


class Camera:
    def __init__(self,cameras=CAMERAS):
        self.cameras = cameras
        self.reset(0)

    def reset(self,index):
        pos,target = self.cameras[index]
        self.pos = np.array(pos,dtype=float)
        dx,dy,dz = norm(np.subtract(target,pos))
        self.yaw = math.atan2(dx,-dz)
        self.pitch = math.asin(dy)
        self.index = index

    def move(self,dx,dy,forward,right,vertical,step):
        self.yaw += dx*.003
        self.pitch = np.clip(self.pitch-dy*.003,-1.46,1.46)
        a,b = math.sin(self.yaw),math.cos(self.yaw)
        velocity = np.array([forward*a+right*b,vertical,right*a-forward*b])
        self.pos += step*norm(velocity)
        self.pos = np.clip(self.pos,[-26,.51,-3],[4,11,26])
        if dx or dy or np.any(velocity):
            self.index = -1

    def pose(self):
        a,b = math.sin(self.yaw),math.cos(self.yaw)
        c = math.cos(self.pitch)
        return self.pos,self.pos+np.array([a*c,math.sin(self.pitch),-b*c])


class Lab:
    def __init__(self,ctx,folder,film=False,native=False):
        self.ctx,self.street = ctx,Street(ctx,folder,film)
        self.film = None
        self.labels = ('original','bc_2048','mix_1792','mix_2048','open_1792','open_2048') if film else LABELS
        self.native = native
        if native:
            from viewer.native import LABELS as plans, TITLES as titles, NativeView
            self.labels,self.titles,self.build = plans,titles,NativeView
        else:
            self.build = View
        self.views,self.buffers = {},[]
        self.c = Camera(FILM_CAMERAS if film else CAMERAS)
        self.night = True
        self.method,self.mode = 2,0
        self.split,self.ev = .5,.16
        self.rows = {r['label']:r for r in read(folder/'plans.csv')}
        self.hide = False
        self.last_ms = None
        self.p = ctx.program(vertex_shader="""#version 450
out vec2 uv;
void main(){uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(uv*2.-1.,0,1);}""",
        fragment_shader="""#version 450
in vec2 uv;out vec4 frag;
uniform sampler2D leftImage,rightImage;
uniform float divider;uniform int mode;
void main(){
 vec3 r=texture(rightImage,uv).rgb;
 vec3 l=texture(leftImage,uv).rgb;
 if(mode==1 || mode==2){
    r=uv.x<divider?l:r;
    if(abs(uv.x-divider)<1./textureSize(leftImage,0).x)r=vec3(.45,1.,.82);
 }
 if(mode==3)r=8.*abs(l-r);
 frag=vec4(r,1.);
}""")
        self.vao = ctx.vertex_array(self.p,[])
        self.p['leftImage'],self.p['rightImage'] = 10,11

    def reset(self,i):
        self.c.reset(i)
        self.night = i%2==0

    def panel(self):
        if self.hide:
            return
        ui.set_next_window_pos((16,16))
        ui.set_next_window_size((300,474))
        ui.begin('LatentTex',flags=ui.WindowFlags_.no_title_bar|ui.WindowFlags_.no_move|
                 ui.WindowFlags_.no_resize)
        ui.push_font(None,24.)
        ui.text_colored(MINT,'Bistro   /   4K' if self.native else
                        ('Bistro   /   Film' if self.street.film else 'Bistro   /   2L'))
        ui.pop_font()
        ui.text_colored(MUTED,'LATENTTEX     6 NATIVE 4K' if self.native else 'LATENTTEX     36 MATERIALS')
        ui.spacing()
        ui.push_item_width(-1)
        titles = ['Reference','Optimized BC  2048','Hybrid  1792','Hybrid  2048',
                  'Uncapped  1792','Uncapped  2048'] if self.street.film else TITLES
        _,self.method = ui.combo('##model',self.method,list(self.titles) if self.native else titles)
        _,self.mode = ui.combo('##mode',self.mode,MODES)
        if self.mode in (1,2):
            _,self.split = ui.slider_float('##split',self.split,0.,1.,'Split   %.2f')
        _,self.ev = ui.slider_float('##ev',self.ev,-1.5,1.5,'Exposure   %.2f')
        shots = ['Corner','Terrace','Entrance','Table','Scooter','Side street'] if self.street.film else SHOTS
        changed,i = ui.combo('##view',self.c.index+1,['Free camera']+shots)
        if changed and i:
            self.reset(i-1)
        if self.street.film:
            _,self.night = ui.checkbox('Night lighting',self.night)
        ui.pop_item_width()
        ui.separator()
        row = self.rows.get(self.labels[self.method])
        if self.native:
            v = self.views.get(self.labels[self.method])
            if v:
                ui.text_colored(MINT,f'6 slots    {v.bytes/2**20:.2f} MiB')
            ui.text_colored(MUTED,'Payload only, not DXGI usage')
        elif row:
            ui.text_colored(MINT,f"{int(row['neural'])} neural   /   {float(row['repeat']):g} KiB")
            ui.text_colored(MUTED,'Steady material group only')
        else:
            ui.text_colored(MINT,'Uncompressed reference')
        if self.last_ms is not None:
            ui.text(f'Draw GPU    {self.last_ms:5.2f} ms')
        ui.separator()
        ui.text('WASD   Move   /   QE   Lift')
        ui.text('Right drag    Look around')
        ui.text('Shift  Fast   /   1-6  Views')
        ui.text('H  Hide   R  Reset   Esc  Exit')
        ui.end()

    def clear_buffers(self):
        if self.film:
            self.film.release()
            self.film = None
        for fb in self.buffers:
            for obj in (*fb.color_attachments,fb.depth_attachment):
                obj.release()
            fb.release()
        self.buffers.clear()

    def draw(self,size,timed=False):
        if not self.buffers or self.buffers[0].size!=size:
            self.clear_buffers()
            self.buffers = [self.ctx.framebuffer(self.ctx.texture(size,4),self.ctx.depth_renderbuffer(size))
                            for _ in range(2)]
            if self.street.film:
                self.film = Film(self.ctx,size)
        right = self.labels[self.method]
        left = self.labels[1] if self.mode==1 else (self.labels[0] if self.mode in (2,3) else right)
        keys = list(dict.fromkeys([right,left]))
        for k in list(self.views):
            if k not in keys:
                self.views.pop(k).release()
        for k in keys:
            if k not in self.views:
                self.views[k] = self.build(self.street,k)
        q = self.ctx.query(time=True) if timed else None
        if q:
            q.__enter__()
        try:
            for k,fb in zip(keys,self.buffers):
                fb.use()
                fb.clear()
                view = self.views[k]
                view.cam,view.ev,view.highlight = self.c.pose(),self.ev,int(self.mode==4)
                if self.film:
                    self.film.night = self.night
                    self.film.draw(view,fb)
                else:
                    view.draw()
            self.ctx.screen.use()
            self.ctx.viewport = (0,0,*size)
            self.ctx.disable(gl.DEPTH_TEST)
            self.buffers[len(keys)-1].color_attachments[0].use(10)
            self.buffers[0].color_attachments[0].use(11)
            self.p['mode'],self.p['divider'] = self.mode,self.split
            self.vao.render(vertices=3)
        finally:
            if q:
                q.__exit__(None,None,None)
                self.last_ms = q.elapsed/1e6

    def release(self):
        for v in self.views.values():
            v.release()
        self.clear_buffers()
        self.vao.release()
        self.p.release()
        self.street.release()


def run(folder,smoke,capture,film=False,native=False):
    if not glfw.init():
        raise RuntimeError('GLFW unavailable')
    try:
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR,4)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR,5)
        glfw.window_hint(glfw.OPENGL_PROFILE,glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.VISIBLE,not smoke)
        win = glfw.create_window(1360,800,'LatentTex  /  Bistro  /  Amazon Lumberyard, ORCA',None,None)
        if not win:
            raise RuntimeError('OpenGL 4.5 unavailable')
        glfw.make_context_current(win)
        glfw.set_window_size_limits(win,800,590,glfw.DONT_CARE,glfw.DONT_CARE)
        glfw.swap_interval(1)
        ctx = gl.create_context(require=450)
        ui.create_context()
        ui.get_io().set_ini_filename(None)
        style()
        impl = GlfwRenderer(win)
        lab = Lab(ctx,folder,film,native)
        last,previous,pressed,frame = glfw.get_time(),None,set(),0
        def key(k):
            return glfw.get_key(win,k)==glfw.PRESS
        while not glfw.window_should_close(win):
            glfw.poll_events()
            if key(glfw.KEY_ESCAPE):
                break
            size = glfw.get_framebuffer_size(win)
            if min(size)==0:
                glfw.wait_events_timeout(.1)
                continue
            impl.process_inputs()
            ui.new_frame()
            now = glfw.get_time()
            dt,last = min(now-last,.05),now
            keys = {k for k in [glfw.KEY_H,glfw.KEY_R,*range(49,55)] if key(k)}
            for k in keys-pressed:
                if k==glfw.KEY_H:
                    lab.hide = not lab.hide
                elif k==glfw.KEY_R:
                    lab.reset(0)
                    lab.ev,lab.split = .16,.5
                else:
                    lab.reset(k-49)
            pressed = keys
            pos = np.array(glfw.get_cursor_pos(win))
            drag = glfw.get_mouse_button(win,1) and not ui.get_io().want_capture_mouse
            delta = pos-previous if drag and previous is not None else (0,0)
            previous = pos if drag else None
            lab.c.move(*delta,key(87)-key(83),key(68)-key(65),key(69)-key(81),
                       dt*(6. if key(glfw.KEY_LEFT_SHIFT) else 2.35))
            if smoke:
                lab.reset(frame%6)
                lab.method = [2,1,3,0][frame%4]
                if film:
                    lab.method = frame%len(lab.labels)
                lab.mode = frame%5
                if frame==20:
                    lab.reset(0)
                    lab.method,lab.mode = 2,0
                if 5<frame<20:
                    lab.c.move(9,-3,1,1,0,.15)
            lab.panel()
            ui.render()
            lab.draw(size,timed=frame%12==0)
            impl.render(ui.get_draw_data())
            if smoke:
                pixels = GL.glReadPixels(0,0,*size,GL.GL_RGB,GL.GL_UNSIGNED_BYTE)
                if not np.any(np.frombuffer(pixels,dtype=np.uint8)):
                    raise ValueError('Blank render')
                if frame==20 and capture:
                    with capture.open('xb') as f:
                        Image.frombytes('RGB',size,pixels).transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(f,'PNG')
            if ctx.error!='GL_NO_ERROR':
                raise RuntimeError(frame)
            glfw.swap_buffers(win)
            frame += 1
            if smoke and frame==21:
                print(f'21 frames across {len(lab.labels)} plans and 5 modes, GL_NO_ERROR')
                break
        lab.release()
        impl.shutdown()
        ui.destroy_context()
    finally:
        glfw.terminate()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    p.add_argument('--capture',type=Path)
    p.add_argument('--smoke',action='store_true')
    p.add_argument('--film',action='store_true')
    p.add_argument('--native',action='store_true')
    args = p.parse_args()
    run(args.out,args.smoke,args.capture,args.film or args.native,args.native)
