"""Choose between two fixed 256px LOD0 codecs from uncompressed maps only."""
import numpy as np
import torch
from torch.nn import functional as F

FEATURES = ('color_edge', 'normal_edge', 'arm_edge', 'roughness', 'edge_alignment',
            'half_residual', 'block_tail')


def describe(maps):
    """One material, normalized XYZ normals. No fitted latent or rendered input."""
    if maps.shape != (1, 9, 256, 256) or not torch.isfinite(maps).all():
        raise ValueError('Expected one finite 256 x 256 material')
    x = maps.detach().cpu().double()
    edges = torch.cat([x.diff(dim=d).flatten(2) for d in (2, 3)], dim=2)[0]
    energies = edges.square().reshape(3, 3, -1).mean(1)
    rms = energies.mean(1).sqrt()
    a, b = energies[:2].sqrt()
    alignment = (a @ b) / (a.norm() * b.norm()).clamp_min(1e-12)
    # Approximate the filtering bottleneck of a half-resolution latent grid.
    half = F.interpolate(F.avg_pool2d(x, 2), scale_factor=2, mode='bilinear', align_corners=False)
    variance = x.var((2, 3), correction=0).sum()
    residual = (half - x).square().mean((2, 3)).sum() / variance.clamp_min(1e-12)
    # Each of two BC1 palettes lies approximately on a line in feature space.
    blocks = x.reshape(9, 64, 4, 64, 4).permute(1, 3, 2, 4, 0).reshape(-1, 16, 9)
    blocks = blocks - blocks.mean(1, keepdim=True)
    eig = torch.linalg.eigvalsh(blocks.transpose(1, 2) @ blocks).clamp_min(0)
    tail = eig[:, :-2].sum() / eig.sum().clamp_min(1e-12)
    return np.array([*rms.tolist(), x[:, 7].mean(), alignment, residual, tail], dtype=float)


def fit(x, y):
    """Standardize on development materials only. Intercept is unpenalized."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.shape != (len(y), len(FEATURES)) or not len(y) or y.ndim != 1:
        raise ValueError('Invalid development matrix')
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError('Nonfinite input')
    center, scale = x.mean(0), x.std(0).clip(min=1e-8)
    z = (x - center) / scale
    beta = np.linalg.solve(z.T @ z + 0.25 * len(y) * np.eye(x.shape[1]), z.T @ (y - y.mean()))
    return dict(features=list(FEATURES), center=center.tolist(), scale=scale.tolist(),
                beta=beta.tolist(), intercept=float(y.mean()))


def predict(model, features):
    if model['features'] != list(FEATURES):
        raise ValueError('Incompatible features')
    z = (np.asarray(features) - model['center']) / model['scale']
    delta = float(z @ model['beta'] + model['intercept'])
    if not np.isfinite(delta):
        raise ValueError('Nonfinite prediction')
    return delta, 'bcf' if delta > 0 else 'qat4'
