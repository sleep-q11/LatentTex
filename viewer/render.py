"""The same fragment program drives interactive viewing and numerical checks."""
from pathlib import Path

import moderngl as gl
import numpy as np
from OpenGL import GL
from PIL import Image

from src.material import restore, load_maps
from src.packed import HEADER
from src.bcn import MAPS

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT/'outputs/runs/qat_v2'
HD = ROOT/'outputs/runs/qat_1k'
VERTEX = """#version 330
out vec2 screen;
void main() {
    screen=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    gl_Position=vec4(screen*2.-1.,0,1);
}"""


def pack(folder):
    model, size = restore(folder, 'cpu')
    if model.mode != 'joint':
        raise ValueError('Expected joint 6-18-9')
    layers, lows, steps = [], [], []
    for i in range(6):
        raw = (folder/f'grid{i}.ltx').read_bytes()
        _, bits, _, h, w, low, step = HEADER.unpack_from(raw)
        if bits not in (4, 8) or (i and bits != depth):
            raise ValueError('Expected uniform 4 or 8 bit codes')
        depth = bits
        codes = np.frombuffer(raw, np.uint8, offset=HEADER.size)
        if bits == 4:
            codes = np.stack((codes >> 4, codes & 15), -1).flatten()[:h*w]
        layers.append(codes.reshape(h, w))
        lows.append(low)
        steps.append(step)
    array = np.stack(layers)
    if depth == 4:
        array = array[::2] | (array[1::2] << 4)
    weights = np.concatenate([p.detach().numpy().ravel() for p in model.heads.parameters()])
    return size, depth, array, weights, lows, steps


VARIANTS = {'original': (), 'fixed': ('FOUR',), 'fused': ('FOUR','FUSED'),
            'gather': ('FOUR','FUSED','GATHER'),
            'vector': ('FOUR','FUSED','VECTOR'),
            'fast': ('FOUR','FUSED','GATHER','VECTOR')}


def fuse(weights, lows, steps):
    """W (S q + b) + c = (W S) q + (W b + c), rounded once on upload."""
    out = weights.copy()
    first = weights[:108].reshape(18, 6).astype(np.float64)
    out[108:126] = first @ lows + weights[108:126]
    out[:108] = (first * steps).ravel()
    return out


def vector_weights(w):
    """Transpose the two linear layers into 16 + 2 hidden lanes. No padding."""
    m = np.concatenate([w[:108].reshape(18,6).T, w[108:126][None,:], w[126:288].reshape(9,18)])
    return np.concatenate([m[:,:16].ravel(), m[:,16:].ravel(), w[288:]])


class Renderer:
    def __init__(self, ctx, variant='original'):
        self.ctx = ctx
        self.variant = variant
        self.flags = ('BCF','VECTOR') if variant=='bcf' else VARIANTS[variant]
        header = '#version 330\n'
        if 'GATHER' in self.flags:
            header += '#extension GL_ARB_texture_gather : require\n'
        header += ''.join('#define '+key+'\n' for key in self.flags)
        source = Path(__file__).with_name('material.frag').read_text()
        self.program = ctx.program(vertex_shader=VERTEX, fragment_shader=header+source.split('\n',1)[1])
        self.vao = ctx.vertex_array(self.program, [])
        self.textures = []
        self.blocks = []
        self.features = []
        for i, key in enumerate(('codes', 'baseMap', 'normalMap', 'armMap',
                                 'bcColor', 'bcXY', 'bcArm')):
            if key in self.program:
                self.program[key] = i
        if variant=='bcf':
            self.program['features0'] = 0
            self.program['features1'] = 7

    def load_bc(self, folder, width=None):
        from math import isqrt
        parts = [(folder/name).read_bytes() for name in MAPS]
        widths = tuple(isqrt(len(p)) for p in parts)
        if width is not None and widths != (width,)*3:
            raise ValueError('Unexpected BCn dimensions')
        self.upload_bc(parts, widths)

    def upload_bc(self, parts, widths):
        if len(parts)!=3 or len(widths)!=3 or any(
                w<=0 or w%4 or len(data)!=w*w for data,w in zip(parts,widths)):
            raise ValueError('Invalid BCn size')
        if not self.blocks:
            self.blocks = list(GL.glGenTextures(3))
        target = GL.GL_TEXTURE_2D
        self.bc_bytes = 0
        for i, (idx, data, width) in enumerate(zip(self.blocks, parts, widths)):
            GL.glActiveTexture(GL.GL_TEXTURE0 + 4 + i)
            GL.glBindTexture(target, idx)
            GL.glTexParameteri(target, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
            fmt = 0x8DBD if i == 1 else 0x8E8C  # RGTC2 (BC5), BPTC UNORM (BC7)
            GL.glCompressedTexImage2D(target, 0, fmt, width, width, 0, data)
            self.bc_bytes += int(GL.glGetTexLevelParameteriv(target, 0, GL.GL_TEXTURE_COMPRESSED_IMAGE_SIZE))
        GL.glActiveTexture(GL.GL_TEXTURE0)

    def load_bcf(self, folder, size, reference=None):
        if self.variant!='bcf':
            raise ValueError('Need a BC1 shader')
        from math import isqrt
        weights = np.fromfile(folder/'weights.f32',dtype='<f4')
        if weights.shape!=(297,) or not np.isfinite(weights).all():
            raise ValueError('Invalid BCF decoder')
        data = [(folder/f'feat{i}.bc1').read_bytes() for i in range(2)]
        width = isqrt(2*len(data[0]))
        if not width or width%4 or any(len(b)*2!=width**2 for b in data):
            raise ValueError('Invalid BC1 payload')
        for tex in self.textures:
            tex.release()
        self.textures = []
        if not self.features:
            self.features = list(GL.glGenTextures(2))
        self.bytes = weights.nbytes
        target = GL.GL_TEXTURE_2D
        for idx,raw in zip(self.features,data):
            GL.glBindTexture(target,idx)
            GL.glTexParameteri(target,GL.GL_TEXTURE_MIN_FILTER,GL.GL_LINEAR)
            # GL_COMPRESSED_RGB_S3TC_DXT1_EXT
            GL.glCompressedTexImage2D(target,0,0x83F0,width,width,0,raw)
            self.bytes += int(GL.glGetTexLevelParameteriv(target,0,GL.GL_TEXTURE_COMPRESSED_IMAGE_SIZE))
        self.upload_weights(fuse(weights,[-2.]*6,[4.]*6))
        self.load_reference(reference,size)

    def upload_weights(self,weights):
        p = self.program
        if 'VECTOR' in self.flags:
            values = vector_weights(weights)
            p['wide'].write(values[:256].tobytes())
            p['tail'].write(values[256:288].tobytes())
            p['bias'].write(values[288:].tobytes())
        else:
            p['w'].write(weights.tobytes())

    def load(self, folder, reference=None):
        size, depth, data, weights, lows, steps = pack(folder)
        self.size = size
        if 'FOUR' in self.flags and depth != 4:
            raise ValueError('This shader requires a 4-bit package')
        for tex in self.textures:
            tex.release()
        p = self.program
        if 'FOUR' not in self.flags:
            p['bits'] = depth
        if 'FUSED' in self.flags:
            weights = fuse(weights, lows, steps)
        else:
            p['low'].value = lows
            p['stepSize'].value = steps
        self.upload_weights(weights)
        layers, h, w = data.shape
        if 'GATHER' in self.flags:
            codes = self.ctx.texture_array((w,h,layers),1,data.tobytes(),dtype='u1')
        else:
            codes = self.ctx.texture((w, h*layers), 1, data.tobytes(), dtype='u1')
        codes.filter = (gl.NEAREST, gl.NEAREST)
        self.textures = [codes]
        self.bytes = data.nbytes + weights.nbytes + (0 if 'FUSED' in self.flags else 12*4)
        self.load_reference(reference,size)

    def load_reference(self,reference,size):
        if reference is not None:
            tex = load_maps(ROOT/'data/processed/pbr'/reference, size)
            for part in tex[0].permute(1, 2, 0).split(3, -1):
                self.textures.append(self.ctx.texture((size, size), 3,
                                     part.numpy().tobytes(), dtype='f4'))
        self.bind()

    def bind(self):
        for i, texture in enumerate(self.textures,start=int(bool(self.features))):
            texture.use(i)
        for unit, idx in zip((0,7),self.features):
            GL.glActiveTexture(GL.GL_TEXTURE0+unit)
            GL.glBindTexture(GL.GL_TEXTURE_2D,idx)
        for i, idx in enumerate(self.blocks):
            GL.glActiveTexture(GL.GL_TEXTURE0+4+i)
            GL.glBindTexture(GL.GL_TEXTURE_2D,idx)
        if self.blocks or self.features:
            GL.glActiveTexture(GL.GL_TEXTURE0)

    def draw(self, size, model=1, view=2, channel=0, zoom=.82, pan=(0.,0.),
             split=.5, light=-.7, exposure=.4, probe=0, offset=(0.,0.), bc=False,
             lighting=(1.,1.,0.)):
        if bc and not self.blocks:
            raise ValueError('Missing hardware BCn textures')
        self.bind()
        for k, v in dict(size=size, model=model, viewMode=view, channel=channel,
                         zoom=zoom, pan=pan, split=split, lightAngle=light,
                           exposure=exposure, probe=probe, offset=offset, useBC=bc, lighting=lighting).items():
            self.program[k] = v
        self.vao.render(vertices=3)

    def image(self, size, **kwargs):
        fb = self.ctx.simple_framebuffer(size, components=4)
        fb.use()
        self.draw(size, **kwargs)
        img = Image.frombytes('RGB', size, fb.read()).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        fb.release()
        return img

    def release(self):
        if self.features:
            GL.glDeleteTextures(self.features)
        if self.blocks:
            GL.glDeleteTextures(self.blocks)
        for tex in self.textures:
            tex.release()
        self.vao.release()
        self.program.release()
