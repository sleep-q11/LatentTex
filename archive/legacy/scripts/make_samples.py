"""Create deterministic RGB patterns for an offline train/test demo."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def pattern(seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[:256, :256] / 255.0
    angle = rng.uniform(0, np.pi)
    t = x * np.cos(angle) + y * np.sin(angle)
    wave = 0.5 + 0.5 * np.sin(2 * np.pi * rng.uniform(3, 8) * t + 2 * np.sin(6 * y))
    palette = rng.integers(25, 230, (4, 3))
    field = (0.6 * wave + 0.4 * x)[..., None]
    rgb = palette[0] * (1 - field) + palette[1] * field
    image = Image.fromarray(rgb.round().astype(np.uint8))
    draw = ImageDraw.Draw(image)
    for i in range(6):
        a, b = map(int, rng.integers(8, 178, 2))
        r = int(rng.integers(24, 74))
        shape = draw.ellipse if i % 2 else draw.rectangle
        shape((a, b, a + r, b + r), fill=tuple(map(int, palette[2 + i % 2])))
    return image


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1] / "data/processed/demo"
    for split, seeds in (("train", range(8)), ("test", range(100, 104))):
        (root / split).mkdir(parents=True, exist_ok=True)
        for seed in seeds:
            path = root / split / f"pattern_{seed:03d}.png"
            if not path.exists():
                pattern(seed).save(path)
            print(path)
