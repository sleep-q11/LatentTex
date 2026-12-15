"""Show eight spatial channels directly from a saved int8 payload."""

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.utils import load_quantized_latent


def feature_sheet(path):
    q, scale = load_quantized_latent(path)
    fields = q[0].float().numpy()
    order = np.argsort(-fields.std(axis=(1, 2)))[:8]
    sheet = Image.new("RGB", (816, 54 + 222 * ((len(order) + 3) // 4)), "#182330")
    draw = ImageDraw.Draw(sheet)
    title = f"INT8   {fields.shape}     scale {scale:.5f}     blue = negative     white = zero     red = positive"
    draw.text((12, 12), title, fill="white", font_size=15)
    for i, channel in enumerate(order):
        field = fields[channel]
        value = field[..., None] / 127
        target = np.where(value < 0, [21, 86, 183], [208, 45, 25])
        rgb = 250 + np.abs(value) * (target - 250)
        panel = Image.fromarray(rgb.round().astype(np.uint8))
        x, y = 12 + (i % 4) * 202, 48 + (i // 4) * 222
        draw.text((x, y), f"Channel {channel}   [{field.min():.0f}, {field.max():.0f}]",
                  fill="white", font_size=14)
        sheet.paste(panel.resize((184, 184), Image.Resampling.NEAREST), (x, y + 22))
    return sheet


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("latent", type=Path)
    args = parser.parse_args()
    path = ROOT / args.latent
    feature_sheet(path).save(path.with_name("channels.png"))
