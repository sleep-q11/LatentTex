"""Train independent widths with paired shuffle seeds. Resume only matching runs."""

import argparse
import json
import hashlib
import sys
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.train import train
from src.dataset import ImageFolderDataset
from src.utils import load_yaml


def grid(config):
    cfg = load_yaml(ROOT / config)
    for seed in cfg["seeds"]:
        for width in cfg["channels"]:
            run = ROOT / cfg["run_dir"] / f"c{width}_s{seed}"
            yield dict(cfg, seed=seed, latent_channels=width), run


def pixel_hashes(directory, size):
    return [hashlib.sha256(x.numpy().tobytes()).hexdigest()
            for x in ImageFolderDataset(ROOT / directory, size)]


def check_data(cfg):
    train_hashes, test_hashes = [pixel_hashes(cfg[k], cfg["image_size"]) for k in ("data_dir", "test_dir")]
    combined = train_hashes + test_hashes
    if len(set(combined)) != len(combined):
        raise ValueError("Duplicate image or overlap across splits")
    return train_hashes


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/rgb_sweep.yaml")
    args = parser.parse_args()
    torch.set_num_threads(2)
    hashes = check_data(load_yaml(ROOT / args.config))
    for cfg, run in grid(args.config):
        if run.exists():
            saved = json.loads((run / "config.json").read_text(encoding="utf8"))
            stats = json.loads((run / "training.json").read_text(encoding="utf8"))
            if saved != cfg or stats["train_hashes"] != hashes or not (run / "loss.png").exists():
                raise ValueError(f"Existing run incomplete or incompatible: {run}")
            print("Reuse", run)
            continue
        print("Training", run, flush=True)
        train(cfg, run)
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
