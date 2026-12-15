"""BC7 color + BC5 tangent XY + BC7 ARM, raw single-level blocks."""
import ispc_texcomp as bc
import numpy as np
import texture2ddecoder as decoder
import torch
from torch.nn import functional as F

from models.material import unit

MAPS = ('color.bc7', 'xy.bc5', 'arm.bc7')


def encode(texture, width, folder):
    if width % 4:
        raise ValueError('Expected 4x4 blocks')
    x = F.interpolate(texture, size=width, mode='bicubic', align_corners=False,
                      antialias=True)[0].permute(1, 2, 0)
    color, normal, arm = x.split(3, -1)
    folder.mkdir(exist_ok=True, parents=True)
    for name, values in zip(MAPS, (color, unit(normal)[..., :2]*.5+.5, arm)):
        pixels = (values.clamp(0, 1)*255).round().byte().numpy()
        if name.endswith('bc5'):
            # Native BC5 routine consumes packed RG, even though the wrapper is RGBASurface.
            surf = bc.RGBASurface(pixels.tobytes(), width, width, 2*width)
            data = bc.compress_blocks_bc5(surf)
        else:
            rgba = np.pad(pixels, ((0, 0), (0, 0), (0, 1)), constant_values=255)
            surf = bc.RGBASurface(rgba.tobytes(), width, width)
            data = bc.compress_blocks_bc7(surf, bc.BC7EncSettings.from_profile('slow'))
        if len(data) != width**2:
            raise ValueError('Unexpected block count')
        (folder / name).write_bytes(data)


def decode(folder, width):
    layers = []
    for name in MAPS:
        raw = (folder / name).read_bytes()
        if len(raw) != width**2:
            raise ValueError('Invalid BCn payload')
        fn = decoder.decode_bc5 if name.endswith('bc5') else decoder.decode_bc7
        bgra = np.frombuffer(fn(raw, width, width), np.uint8).reshape(width, width, 4)
        layers.append(torch.from_numpy(bgra[..., [2, 1, 0]]) / 255)
    color, normal, arm = layers
    xy = normal[..., :2] * 2 - 1
    z = (1 - xy.square().sum(-1, keepdim=True)).clamp_min(0).sqrt()
    return torch.cat((color, unit(torch.cat((xy, z), -1)), arm), -1).permute(2, 0, 1)[None]
