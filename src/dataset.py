"""Image loading helpers with explicit RGB and [0, 1] conventions."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch.utils.data import Dataset

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}


def list_images(directory: str | Path) -> list[Path]:
    root = Path(directory)
    return sorted(path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS)


def load_image_tensor(path: str | Path, image_size: int = 256) -> torch.Tensor:
    with Image.open(path) as image:
        image = image.convert("RGB").resize((image_size, image_size), Image.Resampling.LANCZOS)
        array = np.asarray(image, dtype=np.float32) / 255.0
    return torch.from_numpy(array).permute(2, 0, 1).contiguous()


def save_image_tensor(tensor: torch.Tensor, path: str | Path) -> None:
    output = tensor.detach().float().clamp(0, 1).cpu()
    if output.ndim == 4:
        output = output[0]
    array = (output.permute(1, 2, 0).numpy() * 255.0 + 0.5).astype(np.uint8)
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(array).save(destination)


class ImageFolderDataset(Dataset[torch.Tensor]):
    def __init__(self, directory: str | Path, image_size: int = 256) -> None:
        self.paths = list_images(directory)
        self.image_size = image_size
        if not self.paths:
            raise FileNotFoundError(f"No supported images found in {directory}")

    def __len__(self) -> int:
        return len(self.paths)

    def __getitem__(self, index: int) -> torch.Tensor:
        return load_image_tensor(self.paths[index], self.image_size)

