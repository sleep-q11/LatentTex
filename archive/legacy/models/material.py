"""One material per learned grid. UV coordinates are normalized and periodic."""

import torch
from torch import nn
from torch.nn import functional as F

# Each tuple is (input features, hidden units, output channels).
# All six-channel layouts have 297 decoder parameters.
LAYOUTS = {
    "joint": [(6, 18, 9)],
    "independent": [(2, 15, 3), (1, 15, 3), (1, 13, 1), (1, 14, 1), (1, 14, 1)],
    "normal2": [(1, 15, 3), (2, 15, 3), (1, 13, 1), (1, 14, 1), (1, 14, 1)],
    "joint3": [(3, 18, 9)],
    "joint12": [(12, 18, 9)],
}


def sample_batch(texture, uv):
    """Sample B grids at B independent lists of normalized coordinates."""
    h, w = texture.shape[-2:]
    coords = uv.remainder(1).mul(2).sub(1)
    coords = torch.stack((coords[..., 0] * (w / (w + 2)),
                          coords[..., 1] * (h / (h + 2))), -1)
    padded = F.pad(texture, (1, 1, 1, 1), mode="circular")
    values = F.grid_sample(padded, coords[:, None], align_corners=False)
    return values[:, :, 0].transpose(1, 2)


def sample(texture, uv):
    """Bilinear repeat. Pixel (x,y) has center ((x+.5)/W, (y+.5)/H)."""
    return sample_batch(texture, uv[None])[0]


def unit(v):
    length = torch.linalg.vector_norm(v, dim=-1, keepdim=True)
    up = torch.cat((torch.zeros_like(v[..., :2]), torch.ones_like(v[..., 2:])), -1)
    return torch.where(length > 1e-7, v / length.clamp_min(1e-7), up)


class Material(nn.Module):
    def __init__(self, mode, width):
        super().__init__()
        self.mode = mode
        self.splits = [a for a, _, _ in LAYOUTS[mode]]
        self.grid = nn.Parameter(torch.randn(1, sum(self.splits), width, width) * 0.05)
        self.heads = nn.ModuleList(
            nn.Sequential(nn.Linear(a, b), nn.ReLU(), nn.Linear(b, c))
            for a, b, c in LAYOUTS[mode]
        )

    def forward(self, uv):
        chunks = sample(self.grid, uv).split(self.splits, dim=1)
        raw = torch.cat([head(z) for head, z in zip(self.heads, chunks)], dim=1)
        return attributes(raw)


def attributes(raw):
    """Bias the initial tangent-space normal towards +Z."""
    normal = unit(torch.cat((raw[..., 3:5], raw[..., 5:6] + 1), -1))
    return torch.cat((raw[..., :3].sigmoid(), normal, raw[..., 6:].sigmoid()), -1)
