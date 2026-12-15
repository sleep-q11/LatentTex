"""Prepare an image-disjoint RGB benchmark. No network unless --fetch is set."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1] / "data/processed/real_rgb"
PHOTOS = {
    "train": "astronaut.png camera.png coffee.png coins.png hubble_deep_field.jpg moon.png motorcycle_left.png rocket.jpg",
    "test": "chelsea.png china.jpg flower.jpg clock_motion.png",
}
TEXTURES = {
    "train": "concrete_floor_01 brick_wall_001 wood_floor rusty_metal gravel cobblestone_01 sand_01 forest_ground_04",
    "test": "red_brick wood_planks rocky_terrain_02 rusty_metal_03",
}


def get(url, limit):
    with urlopen(Request(url, headers={"User-Agent": "LatentTex/0.1"}), timeout=25) as response:
        content = response.read(limit + 1)
    if len(content) > limit:
        raise ValueError(f"Size limit exceeded for {url}")
    return content


def prepare(packages, fetch):
    budget = 16 * 1024**2
    records = []
    raw = ROOT / "sources"
    raw.mkdir(exist_ok=True, parents=True)
    for group, names in [("texture", TEXTURES), ("photo", PHOTOS)]:
        for split in ("train", "test"):
            for name in names[split].split():
                if group == "texture":
                    source = raw / (name + ".jpg")
                    origin = f"https://polyhaven.com/a/{name}"
                    if not source.exists():
                        if not fetch:
                            raise FileNotFoundError(f"Missing {name}. Run with --fetch")
                        meta = json.loads(get(f"https://api.polyhaven.com/files/{name}", 2**20))
                        spec = meta["Diffuse"]["1k"]["jpg"]
                        if not spec["url"].startswith("https://dl.polyhaven.org/") or spec["size"] > budget:
                            raise ValueError(spec)
                        data = get(spec["url"], spec["size"])
                        if hashlib.md5(data).hexdigest() != spec["md5"]:
                            raise ValueError(f"Checksum mismatch {name}")
                        budget -= len(data)
                        source.write_bytes(data)
                else:
                    folder = "sklearn/datasets/images" if name in ("china.jpg", "flower.jpg") else "skimage/data"
                    origin = f"{folder}/{name}"
                    source = packages / origin
                out = ROOT / split / f"{group}_{source.stem}.png"
                out.parent.mkdir(exist_ok=True)
                with Image.open(source) as im:
                    image = ImageOps.fit(im.convert("RGB"), (256, 256), Image.Resampling.LANCZOS)
                digest = hashlib.sha256(image.tobytes()).hexdigest()
                if any(r["pixels"] == digest for r in records):
                    raise ValueError(f"Duplicate sample {source}")
                if out.exists():
                    with Image.open(out) as old:
                        if old.tobytes() != image.tobytes():
                            raise FileExistsError(out)
                else:
                    image.save(out)
                records.append(dict(split=split, path=out.name, origin=origin, pixels=digest,
                                    source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                                    source_bytes=source.stat().st_size))
                print(split, out.name, source.stat().st_size, flush=True)
    (ROOT / "manifest.json").write_text(json.dumps(records, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--packages", type=Path, required=True, help="Local site-packages with example photos")
    parser.add_argument("--fetch", action="store_true", help="Download missing Poly Haven 1K diffuse JPGs")
    args = parser.parse_args()
    prepare(args.packages, args.fetch)
