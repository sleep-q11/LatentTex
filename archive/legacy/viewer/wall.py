"""36 materials, one indirect draw list per shader family, no reference textures."""
import ctypes as ct
import csv
from math import isqrt
from pathlib import Path

import moderngl as gl
import numpy as np
from OpenGL import GL

from src.bcn import MAPS
from viewer.allocate import assets, package
from viewer.render import pack, fuse, vector_weights

METHODS = ('bc128','adaptive','bc256','qat4','bcf','auto','hybrid')
VERTEX = """#version 450
#extension GL_ARB_shader_draw_parameters : require
flat out int asset;
out vec2 screen;
void main() {
    asset=gl_DrawIDARB;
    int tile=gl_VertexID/6;
    int corner=int[6](0,1,2,2,1,3)[gl_VertexID%6];
    screen=vec2(corner&1,corner>>1);
    vec2 origin=vec2(tile%6,5-tile/6);
    gl_Position=vec4((origin+screen)/3.-1.,0.,1.);
}"""


def extension(name, result, arg):
    # PyOpenGL's core profile loader can miss the ARB bindless entry points.
    loader = ct.WinDLL('opengl32').wglGetProcAddress
    loader.restype = ct.c_void_p
    ptr = loader(name.encode())
    if ptr in (None,1,2,3,ct.c_void_p(-1).value):
        raise RuntimeError('Missing '+name)
    return ct.WINFUNCTYPE(result,arg)(ptr)


def paths(out, method):
    if method not in METHODS:
        raise ValueError(method)
    if method=='hybrid':
        with (out/'hybrid.csv').open() as f:
            selected = {r['material']:r['selected'] for r in csv.DictReader(f)}
    for index,(_,root,n,choice) in enumerate(assets()):
        mode = choice if method=='auto' else method
        if method=='hybrid':
            mode = selected[n]
            if mode not in ('adaptive',choice):
                raise ValueError(n)
        part = out/n/mode if mode=='adaptive' else package(root,n,mode)
        family = mode if mode in ('qat4','bcf') else 'bc'
        yield index, family, part


def prepare(out, method):
    return prepare_packages(paths(out,method))


def prepare_packages(items):
    groups = {}
    for index,family,path in items:
        if family=='qat4':
            size,bits,codes,w,lows,steps = pack(path)
            if (size,bits,codes.shape)!=(256,4,(3,128,128)):
                raise ValueError(path)
            images = [(0,128,codes.tobytes())]
            weights = fuse(w,lows,steps)
        elif family=='bcf':
            weights = fuse(np.fromfile(path/'weights.f32',dtype='<f4'),[-2.]*6,[4.]*6)
            images = [(0x83F0,220,(path/f'feat{i}.bc1').read_bytes()) for i in (0,1)]
        else:
            weights = None
            images = []
            for file,fmt in zip(MAPS,(0x8E8C,0x8DBD,0x8E8C)):
                data = (path/file).read_bytes()
                images.append((fmt,isqrt(len(data)),data))
        if weights is not None:
            v = vector_weights(weights)
            # std430 vec3 array has 16-byte stride.
            weights = np.concatenate([v[:288],np.pad(v[288:].reshape(3,3),((0,0),(0,1))).ravel()])
        groups.setdefault(family,[]).append((index,images,weights))
    return groups


def layout(images, layered, limit):
    """Return ordered buckets and a (bucket, first layer) entry per original map."""
    buckets, lookup, slots = [], {}, []
    for fmt,w,data in images:
        layers = 1 if fmt else 3
        size = w*w*layers//(2 if fmt==0x83F0 else 1)
        if w<=0 or w%4 or len(data)!=size or layers>limit:
            raise ValueError('Invalid texture payload or layer limit')
        key = (fmt,w)
        index = lookup.get(key)
        if not layered or index is None or (len(buckets[index][2])+1)*layers>limit:
            index = len(buckets)
            lookup[key] = index
            buckets.append((fmt,w,[]))
        parts = buckets[index][2]
        slots.append((index,len(parts)*layers))
        parts.append(data)
    return buckets,slots


class Batch:
    def __init__(self,ctx,family,items,program=None,layered=False):
        variants = {'bc':'#define TRADITIONAL','bcf':'#define BCF\n#define VECTOR',
                    'qat4':'#define GATHER\n#define FOUR\n#define FUSED\n#define VECTOR'}
        frag = Path(__file__).with_name('material.frag').read_text().split('\n',1)[1]
        header = '#version 450\n#extension GL_ARB_bindless_texture : require\n#define MULTI\n'
        if layered:
            header += '#define LAYERED\n'
        self.owner = program is None
        self.p = program or ctx.program(vertex_shader=VERTEX,fragment_shader=header+variants[family]+'\n'+frag)
        if 'lightAngle' in self.p:
            self.p['lightAngle'] = .45
            self.p['exposure'] = .4
        self.vao = ctx.vertex_array(self.p,[])
        self.count = len(items)
        self.commands = ctx.buffer(np.array([[6,1,i*6,0,0] for i,_,_ in items],dtype='u4'))
        self.textures = []
        self.handles = []
        self.arrays = []
        self.bytes = 0
        handle = extension('glGetTextureHandleARB',ct.c_uint64,ct.c_uint)
        resident = extension('glMakeTextureHandleResidentARB',None,ct.c_uint64)
        self.evict = extension('glMakeTextureHandleNonResidentARB',None,ct.c_uint64)
        maps = (img for _,images,_ in items for img in images)
        buckets,slots = layout(maps,layered,ctx.info['GL_MAX_ARRAY_TEXTURE_LAYERS'])
        self.buckets = []
        for fmt,w,parts in buckets:
            data = b''.join(parts)
            self.buckets.append((fmt,w,len(parts),len(data)))
            if fmt:
                idx = int(GL.glGenTextures(1))
                self.textures.append(idx)
                target = GL.GL_TEXTURE_2D_ARRAY if layered else GL.GL_TEXTURE_2D
                GL.glBindTexture(target,idx)
                GL.glTexParameteri(target,GL.GL_TEXTURE_MIN_FILTER,GL.GL_LINEAR)
                if layered:
                    GL.glCompressedTexImage3D(target,0,fmt,w,w,len(parts),0,data)
                else:
                    GL.glCompressedTexImage2D(target,0,fmt,w,w,0,data)
                if int(GL.glGetTexLevelParameteriv(target,0,GL.GL_TEXTURE_COMPRESSED_IMAGE_SIZE))!=len(data):
                    raise ValueError('BCn upload length')
            else:
                arr = ctx.texture_array((w,w,3*len(parts)),1,data,dtype='u1')
                arr.filter = (gl.NEAREST,gl.NEAREST)
                self.arrays.append(arr)
                idx = arr.glo
            h = handle(idx)
            if not h:
                raise RuntimeError('Invalid texture handle')
            resident(h)
            self.handles.append(h)
            self.bytes += len(data)
        # Each std430 uvec4 holds a bindless handle, a base layer and one padding word.
        entries = [(self.handles[i],z) for i,z in slots] if layered else self.handles
        self.table = ctx.buffer(np.array(entries,dtype='<u8'))
        self.heads = None if family=='bc' else ctx.buffer(np.stack([x[2] for x in items]))
        self.bytes += self.table.size + self.commands.size + (self.heads.size if self.heads else 0)
        if ctx.error!='GL_NO_ERROR':
            raise RuntimeError('Wall upload failed')

    def draw(self):
        self.table.bind_to_storage_buffer(0)
        if self.heads:
            self.heads.bind_to_storage_buffer(1)
        self.vao.render_indirect(self.commands,mode=gl.TRIANGLES,count=self.count)

    def release(self):
        for h in self.handles:
            self.evict(h)
        if self.textures:
            GL.glDeleteTextures(self.textures)
        for tex in self.arrays:
            tex.release()
        for obj in (self.commands,self.table,self.heads,self.vao,self.p if self.owner else None):
            if obj is not None:
                obj.release()


class Wall:
    def __init__(self, ctx, groups, share=None, *, layered=False):
        if share and (share.layered!=layered or share.families!=tuple(groups)):
            raise ValueError('Cannot share incompatible programs')
        self.layered, self.families = layered, tuple(groups)
        self.batches = [Batch(ctx,k,v,share.batches[i].p if share else None,layered)
                        for i,(k,v) in enumerate(groups.items())]
        self.bytes = sum(b.bytes for b in self.batches)

    def draw(self):
        for b in self.batches:
            b.draw()

    def release(self):
        for b in self.batches:
            b.release()
