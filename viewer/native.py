"""Native 4K on six slots, same 2L inputs on the other 30. No decoded ARM cache."""
import ctypes as ct

import numpy as np
from OpenGL import GL
from PIL import Image

from scripts.native4k import ROOT, MAPS, SLOTS, sizes
from viewer.street import View, PANEL, PBR, CAMERAS, name
from viewer.wall import extension

LABELS = ('ref','bc4k','neural','head','bc2k','bc1k')
TITLES = ('Converted reference','BC 4K','Neural 4K + R8','Neural 4K no grid','BC 2K','BC 1K')


def files(folder,i,label):
    top = {'bc2k':2048,'bc1k':1024}.get(label,4096)
    part = folder/str(i)
    for k in MAPS:
        n = 32 if i==2 and k=='arm' else top
        if i!=2 and label in ('neural','head') and k=='arm':
            if label=='neural':
                yield 'z',512,[part/label/f'z{w}.r8' for w in sizes(512)]
            continue
        ext = 'raw' if label=='ref' else 'bc'
        yield k,n,[part/f'{k}{w}.{ext}' for w in sizes(n)]


class NativeBatch:
    def __init__(self,ctx,folder,slots,label):
        self.handles,self.textures = [],[]
        get = extension('glGetTextureHandleARB',ct.c_uint64,ct.c_uint)
        resident = extension('glMakeTextureHandleResidentARB',None,ct.c_uint64)
        self.evict = extension('glMakeTextureHandleNonResidentARB',None,ct.c_uint64)
        table,heads = [],[]
        self.bytes = 0
        target = GL.GL_TEXTURE_2D
        GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT,1)
        for i in slots:
            for k,side,levels in files(folder,i,label):
                idx = int(GL.glGenTextures(1))
                self.textures.append(idx)
                GL.glBindTexture(target,idx)
                GL.glTexParameteri(target,GL.GL_TEXTURE_MIN_FILTER,GL.GL_LINEAR_MIPMAP_LINEAR)
                GL.glTexParameteri(target,GL.GL_TEXTURE_MAG_FILTER,GL.GL_LINEAR)
                for level,(n,path) in enumerate(zip(sizes(side),levels,strict=True)):
                    raw = path.read_bytes()
                    self.bytes += len(raw)
                    if path.suffix=='.bc':
                        fmt = 0x8DBD if k=='xy' else 0x8E8C
                        if len(raw)!=max(4,n)**2:
                            raise ValueError(path)
                        GL.glCompressedTexImage2D(target,level,fmt,n,n,0,raw)
                        size = GL.glGetTexLevelParameteriv(target,level,GL.GL_TEXTURE_COMPRESSED_IMAGE_SIZE)
                        if int(size)!=len(raw):
                            raise ValueError(path)
                    else:
                        c = {'z':1,'xy':2}.get(k,3)
                        if len(raw)!=n*n*c:
                            raise ValueError(path)
                        GL.glTexImage2D(target,level,[0,GL.GL_R8,GL.GL_RG8,GL.GL_RGB8][c],n,n,0,
                                        [0,GL.GL_RED,GL.GL_RG,GL.GL_RGB][c],GL.GL_UNSIGNED_BYTE,raw)
                h = get(idx)
                if not h:
                    raise RuntimeError('Invalid bindless texture')
                resident(h)
                self.handles.append(h)
                table.append(h)
            if label in ('neural','head') and i!=2:
                if label=='head':
                    table.append(0)
                w = np.fromfile(folder/str(i)/label/'head.f32','<f4')
                if w.shape!=(146,) or not np.isfinite(w).all():
                    raise ValueError(i)
                heads.append(w)
        GL.glBindTexture(target,0)
        self.table = ctx.buffer(np.array(table,'<u8'))
        self.heads = ctx.buffer(np.stack(heads)) if heads else None
        self.bytes += self.table.size+(self.heads.size if heads else 0)
        if ctx.error!='GL_NO_ERROR':
            raise RuntimeError('Native upload')

    def release(self):
        for h in self.handles:
            self.evict(h)
        GL.glDeleteTextures(self.textures)
        self.table.release()
        if self.heads:
            self.heads.release()


class NativeView(View):
    def __init__(self,street,label,folder=ROOT):
        if label not in LABELS:
            raise ValueError(label)
        self.street,self.label = street,label
        self.cam,self.ev,self.highlight = CAMERAS[0],.16,0
        self.items = []
        other = [i for i in PANEL if i not in SLOTS]
        images = []
        for i in other:
            for k in ('Diffuse','nor_gl','arm'):
                with Image.open(PBR/name(i)/(k+'.png')) as im:
                    images.append(np.asarray(im))
        self.originals = street.ctx.texture_array((256,256,len(images)),3,np.stack(images))
        self.items.append(('original',street.batch('original',other),None))
        self.bytes = 0
        groups = [('native',SLOTS)]
        if label in ('neural','head'):
            groups = [('native',SLOTS[:1]),(label,SLOTS[1:])]
        for family,slots in groups:
            cmd = street.batch(family,slots)
            batch = NativeBatch(street.ctx,folder,slots,label)
            self.bytes += batch.bytes+cmd[0].size
            self.items.append((family,cmd,batch))
