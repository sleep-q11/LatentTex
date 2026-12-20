"""Restore one image from decoder weights and a .npz or .ltx payload."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.codec import decode, load_model
from src.dataset import load_image_tensor, save_image_tensor
from src.metrics import mse, psnr, ssim
from src.utils import select_device


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default="outputs/runs/fp32-single/decoder.pt")
    parser.add_argument("--latent", default="outputs/runs/fp32-single/demo.npz")
    parser.add_argument("--output", default="outputs/runs/fp32-single/demo.png")
    parser.add_argument("--reference", help="Optional image for scoring after decoding")
    parser.add_argument("--device", default="auto")
    args = parser.parse_args()
    decoder, size = load_model(ROOT / args.checkpoint, select_device(args.device), decoder_only=True)
    image, ms = decode(decoder, size, ROOT / args.latent)
    save_image_tensor(image, ROOT / args.output)
    print(args.output, round(ms, 3), "ms")
    if args.reference:
        x = load_image_tensor(ROOT / args.reference, size)
        print("MSE", mse(x, image), "PSNR", psnr(x, image), "SSIM", ssim(x, image))


if __name__ == "__main__":
    main()
