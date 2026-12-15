"""Fetch small, aligned Poly Haven diffuse, OpenGL normal and ARM sets."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.prepare_rgb import get

DATA = ROOT / "data/processed/pbr"
NAMES = ("red_brick", "wood_planks", "rusty_metal_03", "rusty_metal_04")


def prepare(names=NAMES):
    remaining = 12 * 1024**2
    for name in names:
        folder = DATA / name
        folder.mkdir(parents=True, exist_ok=True)
        metadata = json.loads(get("https://api.polyhaven.com/files/" + name, 2**20))
        record = {"origin": "https://polyhaven.com/a/" + name}
        for key in ("Diffuse", "nor_gl", "arm"):
            info = metadata[key]["1k"]["jpg"]
            path = folder / (key + ".jpg")
            cached = ROOT / "data/processed/real_rgb/sources" / (name + ".jpg")
            if path.exists():
                data = path.read_bytes()
            elif key == "Diffuse" and cached.exists():
                data = cached.read_bytes()
            else:
                if not info["url"].startswith("https://dl.polyhaven.org/") or info["size"] > remaining:
                    raise ValueError(info)
                data = get(info["url"], info["size"])
                remaining -= len(data)
            if hashlib.md5(data).hexdigest() != info["md5"]:
                raise ValueError(f"Source mismatch: {path}")
            if not path.exists():
                path.write_bytes(data)
            with Image.open(path) as im:
                if im.size != (1024, 1024):
                    raise ValueError(im.size)
                print(name, key, im.mode, im.getextrema(), flush=True)
            record[key] = dict(url=info["url"], bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        (folder / "source.json").write_text(json.dumps(record, indent=2), encoding="utf8")
    print("Downloaded JPG bytes", 12 * 1024**2 - remaining)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true", required=True)
    parser.parse_args()
    prepare()
