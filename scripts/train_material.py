"""Fit each PBR asset in both layouts using identical UV sequences."""

import argparse
import csv
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from models.material import Material, sample, unit
from src.material import export, load_maps, metrics, objective, render, restore, save_maps
from src.utils import load_yaml, select_device, set_seed, write_json


def fit(cfg, mode, seed, texture, folder):
    set_seed(seed)
    device = texture.device
    model = Material(mode, cfg["grid"]).to(device)
    rng = torch.Generator(device=device).manual_seed(seed)
    optimizer = torch.optim.Adam([{"params": [model.grid], "lr": 0.04},
                                  {"params": model.heads.parameters(), "lr": 0.01}])
    if device.type == "cuda":
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
    start = time.perf_counter()
    history = []
    for step in range(cfg["steps"]):
        uv = torch.rand(cfg["samples"], 2, generator=rng, device=device)
        target = sample(texture, uv)
        target[:, 3:6] = unit(target[:, 3:6])
        optimizer.zero_grad(set_to_none=True)
        loss = objective(model(uv), target)
        loss.backward()
        optimizer.step()
        if step == 0 or (step + 1) % 100 == 0 or step + 1 == cfg["steps"]:
            history.append([step + 1, loss.item()])
    stats = dict(seconds=time.perf_counter()-start, history=history,
                 peak_mib=torch.cuda.max_memory_allocated()/2**20 if device.type=="cuda" else 0)
    write_json(folder / "training.json", stats)
    return model.eval(), stats


def experiment(cfg):
    root = ROOT / cfg["run_dir"]
    root.mkdir(parents=True, exist_ok=False)
    device = select_device(cfg["device"])
    torch.set_num_threads(2)
    write_json(root / "config.json", cfg)
    rows = []
    for name in cfg["materials"]:
        tex = load_maps(ROOT / "data/processed/pbr" / name, cfg["size"]).to(device)
        reference = tex[0].permute(1, 2, 0).reshape(-1, 9).cpu()
        save_maps(reference, root / name / "reference")
        for seed in cfg["seeds"]:
            for mode in cfg["modes"]:
                folder = root / name / f"{mode}_{seed}"
                model, stats = fit(cfg, mode, seed, tex, folder)
                size = cfg["size"]
                row = dict(material=name, mode=mode, seed=seed, seconds=stats["seconds"],
                           peak_mib=stats["peak_mib"])
                rows.append(dict(**row, bits=0, payload=None, decoder=None, total=None,
                                 **metrics(render(model, size), reference)))
                for bits in cfg["bits"]:
                    out = folder / f"b{bits}"
                    export(model, out, size, bits)
                    loaded, restored_size = restore(out, device)
                    y = render(loaded, restored_size)
                    save_maps(y, out / "maps")
                    payload = sum(p.stat().st_size for p in out.glob("*.ltx"))
                    decoder = (out / "decoder.bin").stat().st_size
                    rows.append(dict(**row, bits=bits, payload=payload, decoder=decoder,
                                     total=payload + decoder, **metrics(y, reference)))
                    del loaded
                del model
                print(name, mode, seed, round(stats["seconds"], 2), "s",
                      round(rows[-1]["color_db"], 2), "dB", round(rows[-1]["angle_deg"], 2), "deg",
                      flush=True)
                with (root / "metrics.csv").open("w", newline="", encoding="utf8") as f:
                    writer = csv.DictWriter(f, fieldnames=rows[0])
                    writer.writeheader()
                    writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/material.yaml")
    args = parser.parse_args()
    experiment(load_yaml(ROOT / args.config))
