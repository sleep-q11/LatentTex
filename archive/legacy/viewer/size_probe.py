"""Texture-only DXGI allocation probe. No PyTorch, no shader weights."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
from time import sleep

import moderngl as gl
from OpenGL import GL

from viewer.dxgi import Memory

WIDTHS = (120,128,136,184,192,200,216,224,232,248,256,264)


def probe(width, array, fmt=0x8E8C):
    ctx = gl.create_standalone_context(require=450)
    meter = Memory(ctx.info['GL_RENDERER'])
    target = GL.GL_TEXTURE_2D_ARRAY if array else GL.GL_TEXTURE_2D
    ids = []
    def upload(data,depth):
        idx = int(GL.glGenTextures(1))
        ids.append(idx)
        GL.glBindTexture(target,idx)
        GL.glTexParameteri(target,GL.GL_TEXTURE_MIN_FILTER,GL.GL_LINEAR)
        if array:
            GL.glCompressedTexImage3D(target,0,fmt,width,width,depth,0,data)
        else:
            GL.glCompressedTexImage2D(target,0,fmt,width,width,0,data)
        if int(GL.glGetTexLevelParameteriv(target,0,GL.GL_TEXTURE_COMPRESSED_IMAGE_SIZE))!=len(data):
            raise ValueError('Size mismatch')
    def usage():
        ctx.finish()
        sleep(.08)
        if ctx.error!='GL_NO_ERROR':
            raise RuntimeError('Texture upload failed')
        return meter.read().usage
    # A BC7 mode 6 prefix, with distinct endpoint bytes for every layer.
    layers = [(b'\x40'+i.to_bytes(2,'little')+bytes(13))*(width*width//16) for i in range(513)]
    upload(layers[0],1)
    before = usage()
    if array:
        upload(b''.join(layers[1:]),512)
    else:
        for data in layers[1:]:
            upload(data,1)
    after = usage()
    GL.glDeleteTextures(ids)
    meter.close()
    ctx.release()
    return dict(width=width,layout='array' if array else 'single',count=512,raw=width**2,
                before=before,after=after,per_map=(after-before)/512)


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--width',type=int,choices=sorted(set(WIDTHS)|set(range(32,217,8))))
    p.add_argument('--bc5',action='store_true')
    p.add_argument('--calibrate',action='store_true')
    p.add_argument('--array',action='store_true')
    p.add_argument('--out',type=Path,default=Path('outputs/runs/layout36/sizes.csv'))
    args = p.parse_args()
    if args.width:
        print(json.dumps(probe(args.width,args.array,0x8DBD if args.bc5 else 0x8E8C)))
    else:
        with args.out.open('x',newline='') as f:
            writer = None
            for width in (range(32,217,8) if args.calibrate else WIDTHS):
                for option in [[],['--bc5'] if args.calibrate else ['--array']]:
                    cmd = [sys.executable,'-m','viewer.size_probe','--width',str(width),*option]
                    row = json.loads(subprocess.check_output(cmd,text=True))
                    if args.calibrate:
                        row['format'] = 'bc5' if option else 'bc7'
                    if writer is None:
                        writer = csv.DictWriter(f,fieldnames=list(row),lineterminator='\n')
                        writer.writeheader()
                    writer.writerow(row)
                    f.flush()
                    print(width,row['layout'],row['per_map'],flush=True)
