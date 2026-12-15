"""Decode a single 256px package via the viewer shader without loading any source maps."""
import argparse
from pathlib import Path

import moderngl as gl
import numpy as np
from PIL import Image
import torch

from viewer.render import Renderer
from viewer.study_bcf import attributes


def unpack(payload, out):
    torch.set_num_threads(2)
    bcf = (payload/'weights.f32').is_file()
    if bcf == (payload/'decoder.bin').is_file():
        raise ValueError('Expected one BCF or QAT4 payload directory')
    ctx = gl.create_standalone_context()
    scene = Renderer(ctx,'bcf' if bcf else 'vector')
    try:
        if bcf:
            if (payload/'feat0.bc1').stat().st_size != 220*220//2:
                raise ValueError('Expected a 220px BC1 feature grid')
            scene.load_bcf(payload,256)
        else:
            scene.load(payload)
            if scene.size != 256:
                raise ValueError('Expected a 256px material')
        # Probe row zero corresponds to v=0, the first row of our input arrays.
        x = attributes(scene,256).numpy().reshape(256,256,9)
        x[:,:,3:6] = (x[:,:,3:6] + 1) * .5
        previews = [scene.image((768,768), model=model, view=1, zoom=zoom)
                    for model,zoom in [(0,1.),(1,.88)]]
        if ctx.error != 'GL_NO_ERROR':
            raise RuntimeError('OpenGL decode error')
        out.mkdir(parents=True, exist_ok=False)
        for name, pixels in zip(('Diffuse', 'nor_gl', 'arm'), np.split(x,3,axis=-1)):
            Image.fromarray(np.rint(pixels.clip(0,1)*255).astype('uint8')).save(out/(name+'.png'))
        for name,img in zip(('plane', 'sphere'),previews):
            img.save(out/(name+'.png'))
    finally:
        scene.release()
        ctx.release()


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('payload', type=Path, help='Folder with decoder.bin or weights.f32')
    p.add_argument('out', type=Path, help='New directory for three PNG maps and lit previews')
    args = p.parse_args()
    unpack(args.payload, args.out)
