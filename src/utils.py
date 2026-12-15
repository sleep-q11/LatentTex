"""Reproducibility, quantization, configuration and artifact helpers."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import numpy as np
import torch
import yaml
from PIL import Image, ImageDraw


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def select_device(requested: str = "auto") -> torch.device:
    if requested == "auto":
        requested = "cuda" if torch.cuda.is_available() else "cpu"
    device = torch.device(requested)
    if device.type == "cuda":
        # Keep the FP32 baseline consistent across training and separate CLI processes.
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.conv.fp32_precision = "ieee"
        torch.backends.cuda.matmul.fp32_precision = "ieee"
    return device


def load_yaml(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def write_json(path: str | Path, value: Any) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)


def file_size_bytes(path: str | Path) -> int:
    return Path(path).stat().st_size


def quantize_latent(latent: torch.Tensor) -> tuple[torch.Tensor, float]:
    peak = float(latent.detach().abs().max().cpu())
    scale = max(peak / 127.0, 1e-8)
    quantized = torch.clamp(torch.round(latent.detach().cpu() / scale), -127, 127).to(torch.int8)
    return quantized, scale


def dequantize_latent(quantized: torch.Tensor, scale: float, device: torch.device) -> torch.Tensor:
    return quantized.to(device=device, dtype=torch.float32) * float(scale)


def save_quantized_latent(path: str | Path, quantized: torch.Tensor, scale: float) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as handle:
        np.savez_compressed(handle, latent=quantized.numpy(), scale=np.float32(scale))


def load_quantized_latent(path: str | Path) -> tuple[torch.Tensor, float]:
    with np.load(path, allow_pickle=False) as archive:
        array = archive["latent"]
        scale = float(archive["scale"])
    if array.dtype != np.int8 or array.ndim != 4 or array.shape[0] != 1:
        raise ValueError("Expected one int8 latent in NCHW format")
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("Invalid quantization scale")
    return torch.from_numpy(array), scale


def ensure_demo_image(path: str | Path, size: int = 256) -> Path:
    destination = Path(path)
    if destination.exists():
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (size, size))
    pixels = image.load()
    for y in range(size):
        for x in range(size):
            pixels[x, y] = (x, y, (x + y) // 2)
    draw = ImageDraw.Draw(image)
    draw.rectangle((24, 24, 232, 232), outline=(255, 255, 255), width=5)
    draw.ellipse((54, 58, 142, 146), fill=(20, 50, 180), outline=(255, 255, 255), width=4)
    draw.polygon([(156, 186), (204, 70), (236, 218)], fill=(220, 60, 40), outline=(255, 255, 255))
    image.save(destination)
    return destination

