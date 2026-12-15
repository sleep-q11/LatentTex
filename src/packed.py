"""LTX1: one quantized feature grid, fixed header and MSB-first packed codes."""

from pathlib import Path
from struct import Struct

import numpy as np
import torch

HEADER = Struct("<4sBHHHff")  # magic, bits, C/H/W, offset, step
BITS = (2, 4, 6, 8)


def save_packed(path, latent, bits):
    if bits not in BITS or latent.ndim != 4 or latent.shape[0] != 1:
        raise ValueError("Expected a single NCHW latent and 2/4/6/8 bits")
    z = latent.detach().cpu().float().contiguous().numpy()
    if not np.isfinite(z).all() or not z.size:
        raise ValueError("Invalid latent")
    lo = float(z.min())
    levels = (1 << bits) - 1
    # Use all 2**bits levels, including four for the most aggressive setting.
    step = np.float32((float(z.max()) - lo) / levels)
    if step == 0:
        step = np.float32(1)
    codes = np.rint((z - lo) / step).clip(0, levels).astype(np.uint8).reshape(-1)
    shifts = np.arange(bits - 1, -1, -1, dtype=np.uint8)
    packed = np.packbits((codes[:, None] >> shifts) & 1)
    header = HEADER.pack(b"LTX1", bits, *z.shape[1:], lo, step)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + packed.tobytes())


def load_packed(path, expected):
    raw = Path(path).read_bytes()
    if len(raw) < HEADER.size:
        raise ValueError("Truncated header")
    magic, bits, c, h, w, lo, step = HEADER.unpack_from(raw)
    if magic != b"LTX1" or bits not in BITS or (1, c, h, w) != expected:
        raise ValueError("Invalid LTX1 header or incompatible decoder")
    n = c * h * w
    if not np.isfinite([lo, step]).all() or step <= 0 or len(raw) != HEADER.size + (n * bits + 7) // 8:
        raise ValueError("Invalid LTX1 scale or payload length")
    payload = np.frombuffer(raw, dtype=np.uint8, offset=HEADER.size)
    planes = np.unpackbits(payload, count=n * bits).reshape(n, bits)
    weights = 1 << np.arange(bits - 1, -1, -1)
    z = (planes @ weights).astype(np.float32) * step + lo
    return torch.from_numpy(z.reshape(expected))
