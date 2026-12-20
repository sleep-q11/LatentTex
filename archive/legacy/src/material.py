"""Data, scores and compact standalone serialization for the UV decoder."""

import math
import struct
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch.nn.utils import parameters_to_vector, vector_to_parameters
from torch.nn import functional as F

from models.material import Material, unit
from src.packed import save_packed, load_packed

# Layout IDs are part of the on-disk format, independent of dictionary order.
MODES = ("joint", "independent", "normal2", "joint3", "joint12")
HEADER = struct.Struct("<4sBHH")


def load_maps(folder, size):
    arrays = []
    suffix = ".png" if (folder/"Diffuse.png").is_file() else ".jpg"
    for name in ("Diffuse", "nor_gl", "arm"):
        with Image.open(folder / (name + suffix)) as im:
            im = im.convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
            arrays.append(torch.tensor(np.array(im), dtype=torch.float32) / 255)
    color, normal, arm = arrays
    return torch.cat((color, unit(2 * normal - 1), arm), -1).permute(2, 0, 1)[None].contiguous()


def centers(size, device):
    axis = (torch.arange(size, device=device) + 0.5) / size
    v, u = torch.meshgrid(axis, axis, indexing="ij")
    return torch.stack((u, v), -1).reshape(-1, 2)


def objective(x, target):
    color = F.mse_loss(x[:, :3], target[:, :3])
    normal = 0.5 * (x[:, 3:6] - target[:, 3:6]).square().sum(-1).mean()
    scalar = (x[:, 6:] - target[:, 6:]).square().sum(-1).mean()
    return (color + normal + scalar) / 5


def metrics(x, target):
    diff = (x - target).double()
    a, b = x[:, 3:6].double(), target[:, 3:6].double()
    angle = torch.rad2deg(torch.atan2(torch.linalg.cross(a, b).norm(dim=1), (a * b).sum(1)))
    mse = diff[:, :3].square().mean().item()
    return dict(color_db=-10 * math.log10(max(mse, 1e-15)),
                angle_deg=angle.mean().item(), angle_p95=torch.quantile(angle, 0.95).item(),
                ao_mae=diff[:, 6].abs().mean().item(), rough_mae=diff[:, 7].abs().mean().item(),
                metal_mae=diff[:, 8].abs().mean().item(), loss=objective(x, target).item())


def export(model, folder, size, bits):
    folder.mkdir(parents=True, exist_ok=True)
    weights = parameters_to_vector(model.heads.parameters()).detach().cpu().numpy().astype("<f4")
    mode = MODES.index(model.mode)
    header = HEADER.pack(b"MAT1" if mode < 2 else b"MAT2", mode, size, model.grid.shape[-1])
    (folder / "decoder.bin").write_bytes(header + weights.tobytes())
    # Per-feature scales prevent information transfer between independent maps.
    for i in range(model.grid.shape[1]):
        save_packed(folder / f"grid{i}.ltx", model.grid[:, i:i+1], bits)


@torch.no_grad()
def restore(folder, device):
    folder = Path(folder)
    raw = (folder / "decoder.bin").read_bytes()
    if len(raw) < HEADER.size:
        raise ValueError("Unexpected decoder length")
    magic, mode, size, width = HEADER.unpack_from(raw)
    if (mode >= len(MODES) or magic != (b"MAT1" if mode < 2 else b"MAT2")
            or not 1 <= width <= 4096 or not 1 <= size <= 4096):
        raise ValueError("Invalid material header")
    model = Material(MODES[mode], 1)
    if len(raw) != HEADER.size + sum(p.numel() for p in model.heads.parameters()) * 4:
        raise ValueError("Unexpected decoder length")
    weights = np.frombuffer(raw, dtype="<f4", offset=HEADER.size).copy()
    if not np.isfinite(weights).all():
        raise ValueError("Invalid weights")
    grids = [load_packed(folder / f"grid{i}.ltx", (1, 1, width, width)) for i in range(sum(model.splits))]
    vector_to_parameters(torch.from_numpy(weights), model.heads.parameters())
    model.grid = torch.nn.Parameter(torch.cat(grids, 1))
    return model.to(device).eval(), size


@torch.no_grad()
def render(model, size):
    uv = centers(size, model.grid.device)
    return torch.cat([model(chunk) for chunk in uv.split(16384)]).cpu()


def save_maps(x, folder):
    folder.mkdir(exist_ok=True, parents=True)
    size = math.isqrt(len(x))
    color, normal, arm = x.reshape(size, size, 9).split(3, dim=2)
    for name, image in [("color", color), ("normal", normal * 0.5 + 0.5), ("arm", arm)]:
        Image.fromarray((image.clamp(0, 1) * 255).round().byte().numpy()).save(folder / f"{name}.png")
