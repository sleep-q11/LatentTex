"""Two trainable BC1 latent planes, one LOD. Each 4x4 block occupies 64 bits."""
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


def ste(x, levels):
    q = (x * levels).round() / levels
    return q.detach() + (x-x.detach())


def encode_blocks(rgb, selectors):
    """Quantized endpoints [2,3,Hb,Wb] and levels [16,Hb,Wb] in raster order."""
    a, b = [(row[0]<<11) | (row[1]<<5) | row[2] for row in rgb.astype(np.uint32)]
    # BC1 only interpolates four colors if color0 > color1.
    # Equal endpoints need only palette entry 0.
    select = np.where(a==b, 0, np.where(a<b, 3-selectors, selectors))
    index = np.array([0,2,3,1],np.uint32)[select]
    shifts = np.arange(16,dtype=np.uint32)[:,None,None]*2
    packed = np.bitwise_or.reduce(index << shifts, axis=0)
    pair = np.maximum(a,b) | (np.minimum(a,b)<<16)
    return np.stack([pair,packed],axis=-1).astype('<u4').tobytes()


class BCFeatures(nn.Module):
    def __init__(self, batch, width):
        super().__init__()
        if width < 4 or width % 4:
            raise ValueError('Expected whole BC1 blocks')
        h = width//4
        self.endpoints = nn.Parameter(torch.randn(batch,2,2,3,h,h)*.35)
        self.alpha = nn.Parameter(torch.randn(batch,2,16,h,h)*.7)
        self.register_buffer('levels',torch.tensor([31.,63.,31.]).view(1,1,1,3,1,1))

    def forward(self):
        a,b = ste(self.endpoints.sigmoid(),self.levels).unbind(2)
        alpha = ste(self.alpha.sigmoid(),3)
        # Pixel shuffle lays out the 16 independent selectors in row-major order.
        blocks = a.unsqueeze(3)+(b-a).unsqueeze(3)*alpha.unsqueeze(2)
        return (F.pixel_shuffle(blocks.flatten(1,3),4)-.5)*4

    @torch.no_grad()
    def save(self, index, model, folder):
        folder = Path(folder)
        folder.mkdir(parents=True,exist_ok=False)
        rgb = (self.endpoints.sigmoid()*self.levels).round()[index].cpu().numpy()
        s = (self.alpha.sigmoid()*3).round()[index].long().cpu().numpy()
        for j in range(2):
            (folder/f'feat{j}.bc1').write_bytes(encode_blocks(rgb[j],s[j]))
        w = nn.utils.parameters_to_vector(model.heads.parameters()).detach().cpu().numpy()
        if w.size!=297 or not np.isfinite(w).all():
            raise ValueError('Expected a finite 6-18-9 model')
        (folder/'weights.f32').write_bytes(w.astype('<f4').tobytes())
