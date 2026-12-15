"""Decode exported features using only the material folder and its decoder."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.material import restore, render, save_maps
from src.utils import select_device


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--device", default="auto")
    args = parser.parse_args()
    model, size = restore(args.folder, select_device(args.device))
    save_maps(render(model, size), args.output)
