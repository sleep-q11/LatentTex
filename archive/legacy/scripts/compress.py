"""Encode an RGB image into one self-contained quantized latent file."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.codec import encode, load_model
from src.dataset import load_image_tensor
from src.utils import select_device


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default="outputs/runs/fp32-single/autoencoder.pt")
    parser.add_argument("--input", default="data/samples/demo.png")
    parser.add_argument("--output", default="outputs/runs/fp32-single/demo.npz")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--bits", type=int, choices=(2, 4, 6, 8), help="Packed .ltx only")
    args = parser.parse_args()
    model, size = load_model(ROOT / args.checkpoint, select_device(args.device))
    path = ROOT / args.output
    if path.suffix.lower() not in (".npz", ".ltx"):
        parser.error("--output must end in .npz or .ltx")
    z, ms = encode(model, load_image_tensor(ROOT / args.input, size), path, args.bits)
    print(path, tuple(z.shape), path.stat().st_size, "bytes", round(ms, 3), "ms")


if __name__ == "__main__":
    main()
