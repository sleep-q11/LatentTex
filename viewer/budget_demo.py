"""Render one packed allocation at a time, without loading source maps."""
import argparse
import json
import math
from pathlib import Path

import glfw
import moderngl as gl
from OpenGL import GL
from PIL import Image
import torch
from imgui_bundle import imgui as ui
from imgui_bundle.python_backends.glfw_backend import GlfwRenderer

from viewer.__main__ import style, MINT, MUTED
from viewer.budget import DEST, read
from viewer.plan_budget import packages, verify_files
from viewer.wall import Wall, prepare_packages


class Demo:
    def __init__(self,ctx,folder):
        self.ctx,self.folder = ctx,folder
        self.budget,self.mode,self.tile = 1,1,-1
        self.light,self.exposure,self.channel = .45,.4,0
        self.current = self.wall = None
        self.spin,self.mark = False,True
        self.custom = (folder/'custom.json').exists()
        if self.custom:
            self.row = json.loads((folder/'custom.json').read_text())
            self.frozen = self.row['files']
        else:
            self.plans = {r['label']:r for r in read(folder/'plans.csv')}
            self.frozen = json.loads((folder/'freeze.json').read_text())['files']
            self.stats = {r['label']:r for r in read(folder/'summary.csv')}

    def switch(self):
        tag = ('bc','mix','open')[self.mode]
        label = tag+'_'+str((1792,2048,2304)[self.budget])
        if label==self.current:
            return
        if not self.custom:
            self.row,self.scores = self.plans[label],self.stats[label]
        path = self.folder/'plans'/self.row['name']
        prefix = path.relative_to(self.folder).as_posix()+'/'
        verify_files(self.folder,{f:h for f,h in self.frozen.items() if f.startswith(prefix)})
        self.items = list(packages(path))
        if self.wall:
            self.wall.release()
        self.wall = Wall(self.ctx,prepare_packages(self.items))
        self.current = label

    def frame(self,w,h,fw,fh):
        width = 294
        side = min(w-width,h)
        x,y = (w+width-side)//2,(h-side)//2
        ui.set_next_window_pos((0,0))
        ui.set_next_window_size((width,h))
        ui.begin('Budget',flags=ui.WindowFlags_.no_title_bar|ui.WindowFlags_.no_resize|ui.WindowFlags_.no_move)
        ui.push_font(None,28.)
        ui.text_colored(MINT,'LatentTex   /   2K')
        ui.pop_font()
        ui.text_colored(MUTED,'36 materials    /    LOD 0')
        ui.push_item_width(-1)
        if self.custom:
            ui.text(f"Custom   /   {self.row['cap']} KiB")
            ui.text(f"Neural limit   /   {self.row['limit']}")
        else:
            ui.text('Group budget')
            _,self.budget = ui.combo('##budget',self.budget,['1.75 MiB','2.00 MiB','2.25 MiB'])
            ui.text('Offline plan')
            _,self.mode = ui.combo('##mode',self.mode,['BC only','Hybrid   /   up to 9','Hybrid   /   uncapped'])
        _,self.channel = ui.combo('##map',self.channel,['Shaded','Base color','Normal','ARM'])
        _,self.light = ui.slider_float('##light',self.light,-1.55,1.55,'Light    %.2f')
        _,self.exposure = ui.slider_float('##exp',self.exposure,-2.,2.,'Exposure    %.2f')
        _,self.spin = ui.checkbox('Animate light',self.spin)
        _,self.mark = ui.checkbox('Mark neural tiles',self.mark)
        if self.spin:
            self.light = 1.55*math.sin(glfw.get_time())
        self.switch()
        ui.separator()
        ui.text_colored(MINT,'MEASURED GROUP' if self.custom else 'BENCHMARK   /   1080p')
        records = [('Group',f"{max(float(self.row[k]) for k in ('actual','repeat'))/1024:.3f} MiB"),
                   ('Neural',str(self.row['neural'])+' / 36')]
        if not self.custom:
            records.extend([('GPU',f"{float(self.scores['median']):.4f} ms"),
                            ('Test PSNR',f"{float(self.scores['psnr']):.3f} dB")])
        for a,b in records:
            ui.text_colored(MUTED,a)
            ui.same_line(144)
            ui.text(b)
        if int(self.row['pass_cap'])!=1:
            ui.text_colored((1,.5,.3,1),'OVER BUDGET')
        ui.separator()
        io = ui.get_io()
        mx,my = io.mouse_pos.x-x,io.mouse_pos.y-y
        inside = 0<=mx<side and 0<=my<side
        hover = int(my*6/side)*6+int(mx*6/side) if inside else 0
        i = hover if self.tile<0 else self.tile
        path = self.items[i][2]
        ui.text_colored(MINT,path.parent.name)
        ui.text(path.name.upper())
        ui.text_colored(MUTED,'Click tile to zoom / return')
        ui.pop_item_width()
        ui.end()
        self.ctx.screen.use()
        self.ctx.clear(.045,.06,.075)
        # Scale the GL viewport to enlarge a single tile. Scissor clips all neighbors.
        left,bottom = round(x*fw/w),round((h-y-side)*fh/h)
        sx,sy = round(side*fw/w),round(side*fh/h)
        self.ctx.scissor = left,bottom,sx,sy
        viewport = left,bottom,sx,sy
        if self.tile>=0:
            row,col = divmod(self.tile,6)
            viewport = left-col*sx,bottom-(5-row)*sy,6*sx,6*sy
        elif self.mark:
            draw = ui.get_background_draw_list()
            for slot,family,_ in self.items:
                if family=='bc':
                    continue
                row,col = divmod(slot,6)
                u,v = x+col*side/6+5,y+row*side/6+5
                draw.add_rect_filled((u,v),(u+52,v+23),ui.get_color_u32((.02,.09,.12,.92)),4)
                draw.add_text((u+4,v+2),ui.get_color_u32(MINT),family.upper())
        self.ctx.viewport = viewport
        for b in self.wall.batches:
            b.p['lightAngle'],b.p['exposure'],b.p['channel'] = self.light,self.exposure,self.channel
        self.wall.draw()
        self.ctx.scissor = None
        self.ctx.viewport = 0,0,fw,fh
        if inside and not io.want_capture_mouse and ui.is_mouse_clicked(0):
            self.tile = hover if self.tile<0 else -1


def run(folder,smoke,capture=None):
    torch.set_num_threads(2)
    if not glfw.init():
        raise RuntimeError('GLFW unavailable')
    try:
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR,4)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR,5)
        glfw.window_hint(glfw.OPENGL_PROFILE,glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.VISIBLE,not smoke)
        win = glfw.create_window(1160,840,'LatentTex   /   Budget Lab',None,None)
        if not win:
            raise RuntimeError('OpenGL 4.5 unavailable')
        glfw.set_window_size_limits(win,700,580,glfw.DONT_CARE,glfw.DONT_CARE)
        glfw.make_context_current(win)
        glfw.swap_interval(1)
        ctx = gl.create_context(require=450)
        ui.create_context()
        ui.get_io().set_ini_filename(None)
        style()
        impl = GlfwRenderer(win)
        demo = Demo(ctx,folder)
        frame = 0
        while not glfw.window_should_close(win):
            glfw.poll_events()
            if glfw.get_key(win,glfw.KEY_ESCAPE):
                break
            size = (*glfw.get_window_size(win),*glfw.get_framebuffer_size(win))
            if min(size)==0:
                glfw.wait_events_timeout(.1)
                continue
            impl.process_inputs()
            ui.new_frame()
            if smoke:
                demo.budget,demo.mode = divmod((frame//2+4)%9,3)
                demo.channel = (frame//2)%4
                demo.tile = frame if frame%2 else -1
            demo.frame(*size)
            if smoke:
                fw,fh = size[2:]
                # Read before the UI so a blank wall cannot pass on text alone.
                GL.glPixelStorei(GL.GL_PACK_ALIGNMENT,1)
                pixels = GL.glReadPixels(fw//2,fh//4,fw//4,fh//2,GL.GL_RGB,GL.GL_UNSIGNED_BYTE)
                if max(pixels)==min(pixels):
                    raise RuntimeError('Empty material wall')
            ui.render()
            impl.render(ui.get_draw_data())
            if smoke and capture and frame==0:
                output = Image.frombytes('RGB',(fw,fh),GL.glReadPixels(0,0,fw,fh,GL.GL_RGB,GL.GL_UNSIGNED_BYTE))
                with capture.open('xb') as f:
                    output.transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(f,format='PNG')
            if ctx.error!='GL_NO_ERROR':
                raise RuntimeError(frame)
            glfw.swap_buffers(win)
            frame += 1
            if smoke and frame==(2 if demo.custom else 18):
                print(frame,'frames, GL_NO_ERROR')
                break
        if demo.wall:
            demo.wall.release()
        impl.shutdown()
        ui.destroy_context()
    finally:
        glfw.terminate()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=DEST)
    p.add_argument('--smoke',action='store_true')
    p.add_argument('--capture',type=Path,help='Save the first smoke frame as a PNG')
    args = p.parse_args()
    run(args.out,args.smoke,args.capture)
