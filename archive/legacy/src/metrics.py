"""Image quality metrics used by the experiments."""

from __future__ import annotations

import math

import torch
import torch.nn.functional as F


def mse(original: torch.Tensor, reconstructed: torch.Tensor) -> float:
    return float(F.mse_loss(reconstructed, original).detach().cpu())


def psnr(original: torch.Tensor, reconstructed: torch.Tensor) -> float:
    value = mse(original, reconstructed)
    if value <= 0.0:
        return float("inf")
    return 10.0 * math.log10(1.0 / value)


def ssim(original: torch.Tensor, reconstructed: torch.Tensor) -> float:
    """Compute a compact SSIM approximation with an 11x11 uniform window."""
    original = original.float()
    reconstructed = reconstructed.float()
    if original.ndim == 3:
        original = original.unsqueeze(0)
    if reconstructed.ndim == 3:
        reconstructed = reconstructed.unsqueeze(0)
    mu_x = F.avg_pool2d(original, 11, stride=1, padding=5)
    mu_y = F.avg_pool2d(reconstructed, 11, stride=1, padding=5)
    sigma_x = F.avg_pool2d(original * original, 11, stride=1, padding=5) - mu_x * mu_x
    sigma_y = F.avg_pool2d(reconstructed * reconstructed, 11, stride=1, padding=5) - mu_y * mu_y
    sigma_xy = F.avg_pool2d(original * reconstructed, 11, stride=1, padding=5) - mu_x * mu_y
    c1, c2 = 0.01**2, 0.03**2
    score = ((2 * mu_x * mu_y + c1) * (2 * sigma_xy + c2)) / ((mu_x**2 + mu_y**2 + c1) * (sigma_x + sigma_y + c2))
    return float(score.mean().clamp(-1, 1).detach().cpu())

