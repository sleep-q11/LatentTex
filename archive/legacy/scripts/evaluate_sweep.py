"""Paired width and bit-depth measurements. Evaluate from files, never train here."""

import argparse
import csv
import json
import sys
from pathlib import Path
from statistics import mean, median, stdev

import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.train_sweep import check_data, grid
from src.codec import decode, encode, load_model
from src.dataset import ImageFolderDataset, load_image_tensor, save_image_tensor
from src.metrics import mse, psnr, ssim
from src.utils import load_yaml, select_device, write_json


def csv_file(path, rows):
    with path.open("w", encoding="utf8", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def quality(x, y):
    return dict(psnr=psnr(x, y), mse=mse(x, y), ssim=ssim(x, y))


def baselines(root, data, cfg):
    rows = []
    for image_path, x in zip(data.paths, data):
        folder = root / "baselines" / image_path.stem
        folder.mkdir(parents=True, exist_ok=True)
        png = folder / "input.png"
        save_image_tensor(x, png)
        common = dict(image=image_path.stem, group=image_path.stem.split("_")[0],
                      png_bytes=png.stat().st_size)
        with Image.open(png) as im:
            for q in (1, 5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 95):
                path = folder / f"q{q}.jpg"
                im.save(path, quality=q, subsampling=2)
                rows.append(dict(**common, q=q, size=path.stat().st_size,
                                 **quality(x, load_image_tensor(path, cfg["image_size"]))))
    csv_file(root / "jpeg.csv", rows)
    return rows


@torch.inference_mode()
def measure(cfg, run, data, refs, hashes, device):
    stats = json.loads((run / "training.json").read_text(encoding="utf8"))
    if stats["train_hashes"] != hashes or json.loads((run / "config.json").read_text(encoding="utf8")) != cfg:
        raise ValueError("Training data or config changed")
    model, size = load_model(run / "autoencoder.pt", device)
    decoder, ds = load_model(run / "decoder.pt", device, decoder_only=True)
    if ds != size or not all(torch.equal(v, decoder.state_dict()[k]) for k, v in model.decoder.state_dict().items()):
        raise ValueError("Mismatched decoder")
    weights = (run / "decoder.pt").stat().st_size
    for path, x in zip(data.paths, data):
        folder = run / path.stem
        folder.mkdir(exist_ok=True)
        group = path.stem.split("_")[0]
        jpgs = [r for r in refs if r["image"] == path.stem]
        png_bytes = jpgs[0]["png_bytes"]
        y0 = model(x[None].to(device))[0].cpu()
        clean = quality(x, y0)
        save_image_tensor(y0, folder / "continuous.png")
        for bits in cfg["bits"] + [None]:
            key = f"b{bits}" if bits else "legacy"
            payload = folder / (key + (".ltx" if bits else ".npz"))
            times = []
            for _ in range(4):
                _, enc = encode(model, x, payload, bits)
                y, dec = decode(decoder, size, payload)
                times.append((enc, dec))
            saved = folder / f"{key}.png"
            save_image_tensor(y, saved)
            disk = load_image_tensor(saved, size)
            n = payload.stat().st_size
            eligible = [r for r in jpgs if r["size"] <= n]
            matched = max(eligible, key=lambda r: r["q"]) if eligible else None
            yield dict(channels=cfg["latent_channels"], seed=cfg["seed"], bits=bits or "npz",
                       image=path.stem, group=group, png_bytes=png_bytes, size=n, decoder=weights,
                       standalone=n+weights, amortized=n+weights/len(data), bpp=n*8/size**2,
                       encode_ms=median(t[0] for t in times[1:]), decode_ms=median(t[1] for t in times[1:]),
                       continuous_psnr=clean["psnr"], float_psnr=psnr(x, y),
                       jpeg_q=matched["q"] if matched else None,
                       jpeg_bytes=matched["size"] if matched else None,
                       jpeg_psnr=matched["psnr"] if matched else None, **quality(x, disk))


def summarize(rows, cfg):
    out = []
    for c in cfg["channels"]:
        for b in cfg["bits"] + ["npz"]:
            subset = [r for r in rows if r["channels"] == c and r["bits"] == b]
            seed_scores = [mean(r["psnr"] for r in subset if r["seed"] == s) for s in cfg["seeds"]]
            metrics = {k: mean(r[k] for r in subset) for k in
                       ("size", "decoder", "standalone", "amortized", "bpp", "mse", "psnr", "ssim",
                        "continuous_psnr", "float_psnr", "encode_ms", "decode_ms")}
            grouped = {g + "_psnr": mean(r["psnr"] for r in subset if r["group"] == g)
                       for g in ("photo", "texture")}
            png = mean(r["png_bytes"] for r in subset)
            same_budget = [r for r in subset if r["jpeg_q"] is not None]
            out.append(dict(channels=c, bits=b, **metrics, **grouped,
                            seed_sd=stdev(seed_scores) if len(seed_scores)>1 else 0,
                            ratio=png/metrics["size"], shared_ratio=png/metrics["amortized"],
                            matched_count=len(same_budget),
                            jpeg_gap=mean(r["psnr"]-r["jpeg_psnr"] for r in same_budget) if same_budget else None))
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/rgb_sweep.yaml")
    args = parser.parse_args()
    torch.set_num_threads(2)
    cfg = load_yaml(ROOT / args.config)
    root = ROOT / cfg["run_dir"]
    hashes = check_data(cfg)
    data = ImageFolderDataset(ROOT / cfg["test_dir"], cfg["image_size"])
    refs = baselines(root, data, cfg)
    device = select_device(cfg["device"])
    rows = []
    for spec, run in grid(args.config):
        rows.extend(measure(spec, run, data, refs, hashes, device))
        print(run.name, len(rows), flush=True)
    csv_file(root / "results.csv", rows)
    summary = summarize(rows, cfg)
    csv_file(root / "summary.csv", summary)
    write_json(root / "summary.json", summary)


if __name__ == "__main__":
    main()
