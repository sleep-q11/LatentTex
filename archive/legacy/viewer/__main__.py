"""LatentTex Viewer. Run from the repository with python -m viewer."""
import argparse
import csv
import json
import time
from pathlib import Path

from imgui_bundle import imgui as ui
from imgui_bundle.python_backends.glfw_backend import GlfwRenderer
import glfw
import moderngl as gl
from OpenGL import GL
from PIL import Image
import torch

from viewer.render import RUN, HD, Renderer

METHODS = ['qat4', 'ptq4', 'ptq8']
TITLES = ['Neural   /   QAT 4-bit', 'Neural   /   PTQ 4-bit', 'Neural   /   PTQ 8-bit']
MINT = (.39, .91, .78, 1.)
MUTED = (.59, .67, .76, 1.)


def style():
    s = ui.get_style()
    s.font_size_base = 17
    s.frame_rounding = 5
    s.window_padding = (22, 22)
    s.item_spacing = (9, 9)
    s.frame_padding = (9, 6)
    s.window_border_size = 0
    for key, rgb in {'window_bg':(.068,.085,.112), 'frame_bg':(.13,.16,.21),
                     'button':(.14,.19,.24), 'button_hovered':(.18,.33,.37),
                     'slider_grab':MINT[:3], 'slider_grab_active':(.25,.8,.73),
                     'header':(.1,.4,.36),'check_mark':MINT[:3]}.items():
        s.set_color_(getattr(ui.Col_, key), (*rgb,1.))


class View:
    def __init__(self, ctx, root, neural_only=False, original=False, bcf=None, scores=None, prefit=None):
        self.root = root
        self.ctx = ctx
        self.fast = 'fast' if 'GL_ARB_texture_gather' in ctx.extensions else 'vector'
        self.original = original
        self.renderer = None
        cfg = json.loads((root/'manifest.json').read_text())['config']
        self.names = cfg['materials']
        self.size = cfg['size']
        self.neural_only = neural_only
        self.methods = METHODS if neural_only else METHODS+[f'bc{self.size//2}',f'bc{self.size}']
        self.titles = TITLES if neural_only else TITLES+[f'BCn   /   {side} px' for side in (self.size//2,self.size)]
        self.seed = str(cfg['seeds'][0])
        with (root/'scores.csv').open() as f:
            self.scores = list(csv.DictReader(f))
        self.bcf = bcf
        self.picks = {}
        if bcf:
            self.methods = ['bcf', *self.methods]
            self.titles = ['BC1 features   /   220', *self.titles]
            with scores.open() as f:
                self.scores.extend(r for r in csv.DictReader(f) if r['method']=='bcf')
            diagnostics = scores.with_name('diagnostics.csv')
            if diagnostics.exists():
                with diagnostics.open() as f:
                    self.picks = {r['material']:r['choice'] for r in csv.DictReader(f)}
                if set(self.names)!=set(self.picks) or not set(self.picks.values())<={'qat4','bcf'}:
                    raise ValueError('Mismatched material choices')
                self.methods = ['auto',*self.methods]
                self.titles = ['Auto   /   Preview',*self.titles]
            if prefit:
                self.prefit = json.loads(prefit.read_text())
                if set(self.names)!=set(self.prefit) or not set(self.prefit.values())<={'qat4','bcf'}:
                    raise ValueError('Mismatched source-only choices')
                pos = int('auto' in self.methods)
                self.methods.insert(pos, 'prefit')
                self.titles.insert(pos, 'PreFit   /   Source only')
        self.index = self.method = self.channel = 0
        self.view, self.model = (1 if neural_only else 2), 1
        self.loaded = None
        self.spin = False
        self.reset()

    def reset(self):
        self.zoom, self.light, self.split, self.exposure = .84, -.7, .5, .4
        self.pan = [0., 0.]

    def panel(self, w, h, width):
        ui.set_next_window_pos((0,0))
        ui.set_next_window_size((width,h))
        flags = ui.WindowFlags_.no_title_bar | ui.WindowFlags_.no_resize | ui.WindowFlags_.no_move
        ui.begin('Controls', flags=flags)
        ui.push_font(None, 28.)
        ui.text_colored(MINT, 'LatentTex')
        ui.pop_font()
        ui.text_colored(MUTED, f'{self.size} px    /    LOD 0')
        ui.spacing()
        ui.push_item_width(-1)
        ui.text('Material')
        _, self.index = ui.combo('##asset', self.index, [n.replace('_',' ').title() for n in self.names])
        ui.text('Decoder')
        _, self.method = ui.combo('##method', self.method, self.titles)
        if not self.neural_only:
            ui.text('View')
            _, self.view = ui.combo('##view', self.view, ['Reference','Candidate','Split comparison','Error  x10'])
        else:
            ui.text_colored(MINT, 'NEURAL ONLY')
        _, self.channel = ui.combo('##channel', self.channel,
                                    ['Studio light','Base color','Tangent normal','ARM','AO','Roughness','Metallic'])
        _, self.model = ui.combo('##shape', self.model, ['Plane', 'Sphere'])
        if self.view == 2:
            _, self.split = ui.slider_float('##split',self.split,.0,1.,'Split    %.2f')
        _, self.light = ui.slider_float('##light',self.light,-1.55,1.55,'Light    %.2f')
        _, self.exposure = ui.slider_float('##exp',self.exposure,-2.,2.,'Exposure    %.2f')
        _, self.zoom = ui.slider_float('##zoom',self.zoom,.4,4.,'Zoom    %.2f')
        _, self.spin = ui.checkbox('Auto rotate',self.spin)
        ui.same_line()
        if ui.button('Reset'):
            self.reset()
            self.spin = False
        ui.pop_item_width()
        name, method = self.names[self.index], self.methods[self.method]
        if method=='auto':
            method = self.picks[name]
        elif method=='prefit':
            method = self.prefit[name]
        self.bc = method.startswith('bc') and method[2:].isdigit()
        if self.loaded != (name, method):
            variant = self.fast if method in ('qat4', 'ptq4') and not self.original else 'original'
            if method=='bcf':
                variant = 'bcf'
            if self.renderer is None or self.renderer.variant != variant:
                if self.renderer is not None:
                    self.renderer.release()
                self.renderer = Renderer(self.ctx, variant)
            ref = None if self.neural_only else name
            if method=='bcf':
                self.renderer.load_bcf(self.bcf/self.seed/name,self.size,ref)
            else:
                self.renderer.load(self.root/self.seed/name/('qat4' if self.bc else method),ref)
            if self.bc:
                side = int(method[2:])
                self.renderer.load_bc(self.root/'bc'/name/str(side),side)
            self.row = next(r for r in self.scores if r['material']==name and r['method']==method
                            and r['seed'] in ('',self.seed))
            self.loaded = name, method
        ui.separator()
        ui.text_colored(MINT,'MODEL DATA   /   '+('BC' if self.bc else self.renderer.variant.upper()))
        nbytes = self.renderer.bc_bytes if self.bc else self.renderer.bytes
        for key, val in [('File',f"{int(self.row['bytes']):,} B"), ('GPU payload',f'{nbytes:,} B'),
                         ('Color',f"{float(self.row['color_db']):.2f} dB"),
                         ('Normal MAE',f"{float(self.row['angle_deg']):.3f} deg")]:
            ui.text_colored(MUTED,key)
            ui.same_line(157)
            ui.text(val)
        ui.text_colored(MUTED, 'Drag to move  /  Scroll')
        ui.end()
        io = ui.get_io()
        if not io.want_capture_mouse:
            if ui.is_mouse_dragging(0):
                for i, d in enumerate((io.mouse_delta.x, io.mouse_delta.y)):
                    self.pan[i] = (self.pan[i]-d/(h*self.zoom)) % 2
            self.zoom = min(4., max(.4,self.zoom*1.12**io.mouse_wheel))
        if self.spin:
            self.pan[0] = (self.pan[0]+io.delta_time*.08) % 1
        draw = ui.get_background_draw_list()
        def badge(x, y, label):
            end = x+ui.calc_text_size(label).x+24
            draw.add_rect_filled((x,y),(end,y+32),ui.get_color_u32((.04,.06,.09,.9)),6)
            draw.add_text((x+12,y+7),ui.get_color_u32(MINT),label)
        if self.view in (0,2):
            badge(width+20,20,'REFERENCE')
        if self.view in (1,2):
            label = self.titles[self.method].upper()
            policy = self.methods[self.method]
            if policy in ('auto','prefit'):
                label = policy.upper()+'   /   '+('BC1 FEATURES' if method=='bcf' else 'QAT4')
            badge(w-ui.calc_text_size(label).x-44,20,label)
        if self.view == 3:
            badge(width+20,20,'MAX RGB ERROR   /   10x')
        badge(width+20,h-50,f'{io.framerate:.0f} FPS   /   WINDOW')

    def draw(self, size):
        self.renderer.draw(size, model=self.model, view=self.view, channel=self.channel,
                           light=self.light, split=self.split, exposure=self.exposure,
                           zoom=self.zoom, pan=tuple(self.pan), bc=self.bc)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--run', type=Path)
    p.add_argument('--cohort',nargs='?',type=Path,const=RUN.parent/'cohort24',
                   help='View paired materials, optionally from another run')
    p.add_argument('--prefit',type=Path,help='Frozen source-only choices for this cohort')
    p.add_argument('--bcf', action='store_true', help='Compare the experimental BC1 features on 256px assets')
    p.add_argument('--bcf-root',type=Path,default=RUN.parent/'bcf_220')
    p.add_argument('--bcf-scores',type=Path,default=RUN.parent/'bcf_results/attributes.csv')
    p.add_argument('--smoke', action='store_true', help='Render hidden frames and exit')
    p.add_argument('--neural-only', action='store_true', help='Never load original images or BCn textures')
    p.add_argument('--original', action='store_true', help='Use the original scalar decoder')
    p.add_argument('--capture', type=Path, help='Optional screenshot destination for --smoke')
    args = p.parse_args()
    if args.prefit and not args.cohort:
        p.error('--prefit requires --cohort')
    if args.cohort:
        if args.run or args.bcf:
            p.error('Use --cohort alone to select the paired run')
        args.run = args.cohort/'qat'
        args.bcf_root = args.cohort/'bcf'
        args.bcf_scores = args.cohort/'results/attributes.csv'
        args.bcf = True
        if not args.bcf_scores.is_file():
            p.error('First run scripts.fit_cohort and viewer.cohort')
    elif args.bcf:
        if args.run or not args.bcf_scores.is_file() or not (args.bcf_root/'manifest.json').is_file():
            p.error('Use --bcf without --run after scripts.fit_bcf and viewer.study_bcf')
        args.run = RUN
    elif not args.run:
        args.run = HD if (HD/'scores.csv').exists() else RUN
    if not (args.run/'scores.csv').exists():
        p.error('Run python -m scripts.fit_qat then python -m scripts.score_qat first')
    torch.set_num_threads(2)
    if not glfw.init():
        raise RuntimeError('GLFW unavailable')
    try:
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR,3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR,3)
        glfw.window_hint(glfw.OPENGL_PROFILE,glfw.OPENGL_CORE_PROFILE)
        glfw.window_hint(glfw.VISIBLE,not args.smoke)
        win = glfw.create_window(1240,800,'LatentTex   /   Material Lab',None,None)
        if not win:
            raise RuntimeError('OpenGL 3.3 context unavailable')
        glfw.set_window_size_limits(win,760,500,glfw.DONT_CARE,glfw.DONT_CARE)
        glfw.make_context_current(win)
        glfw.swap_interval(1)
        ctx = gl.create_context()
        ui.create_context()
        ui.get_io().set_ini_filename(None)
        style()
        impl = GlfwRenderer(win)
        scene = View(ctx,args.run,args.neural_only,args.original,
                     args.bcf_root if args.bcf else None,args.bcf_scores,args.prefit)
        cycles = len(scene.names)*len(scene.methods) if args.cohort else 10
        frame = 0
        while not glfw.window_should_close(win):
            glfw.poll_events()
            if glfw.get_key(win,glfw.KEY_ESCAPE):
                break
            w,h = glfw.get_window_size(win)
            fw,fh = glfw.get_framebuffer_size(win)
            if min(w,h,fw,fh)==0:
                glfw.wait_events_timeout(.1)
                continue
            impl.process_inputs()
            ui.new_frame()
            if args.smoke and frame == 20:
                start = time.perf_counter()
            if args.smoke and frame >= 142:
                scene.index,scene.method = frame%len(scene.names),frame%len(scene.methods)
                if args.cohort:
                    scene.method,scene.index = divmod(frame-142,len(scene.names))
                scene.view = 1 if args.neural_only else frame%4
                scene.channel,scene.model = frame%7,frame%2
            scene.panel(w,h,300)
            ui.render()
            ctx.screen.use()
            ctx.clear()
            left = round(300*fw/w)
            ctx.viewport = (left,0,fw-left,fh)
            scene.draw((fw-left,fh))
            ctx.viewport = (0,0,fw,fh)
            impl.render(ui.get_draw_data())
            if args.smoke and frame == 141:
                print('Window FPS over 120 steady frames',120/(time.perf_counter()-start))
                pixels = GL.glReadPixels(0,0,fw,fh,GL.GL_RGB,GL.GL_UNSIGNED_BYTE)
                img = Image.frombytes('RGB',(fw,fh),pixels)
                if args.capture:
                    img.transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(args.capture)
            if args.smoke:
                err = ctx.error
                if err != 'GL_NO_ERROR':
                    raise RuntimeError((frame,err))
            glfw.swap_buffers(win)
            frame += 1
            if args.smoke and frame==142+cycles:
                print(ctx.info['GL_RENDERER'],frame,'frames',ctx.error)
                break
        scene.renderer.release()
        impl.shutdown()
        ui.destroy_context()
    finally:
        glfw.terminate()


if __name__ == '__main__':
    main()
