"""Matched material fits. Batch independent models without sharing any parameters."""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import torch
from torch import nn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from models.material import Material, attributes, sample_batch, unit
from src.material import load_maps, objective, export
from src.utils import load_yaml, select_device, set_seed, write_json


def shifted(texture, name, cfg):
    if name == "aligned":
        return texture
    if name not in ("normal", "arm") or cfg["size"] % cfg["grid"]:
        raise ValueError("Shifts must be whole grid texels")
    offsets = tuple(i * (cfg["size"] // cfg["grid"]) for i in cfg["shifts"][name])
    out = texture.clone()
    part = slice(3, 6) if name == "normal" else slice(6, 9)
    out[:, part] = torch.roll(texture[:, part], offsets, dims=(-2, -1))
    return out


def cases(cfg, mode):
    shifts = cfg["shifts"] if mode in ("joint", "independent", "normal2") else ["aligned"]
    return [(name, shift) for name in cfg["materials"] for shift in shifts]


class ParallelFits(nn.Module):
    """Batched matrix multiplies keep each material/condition in its own batch slot."""
    def __init__(self, base, count):
        super().__init__()
        self.splits = base.splits
        self.grid = nn.Parameter(base.grid.detach().repeat(count, 1, 1, 1))
        self.params = nn.ParameterList(p.detach().unsqueeze(0).repeat_interleave(count, 0)
                                       for p in base.heads.parameters())

    def forward(self, uv, grid=None):
        inputs = sample_batch(self.grid if grid is None else grid, uv).split(self.splits, dim=-1)
        parts = []
        for i, x in enumerate(inputs):
            w, b, v, d = (self.params[4*i+j] for j in range(4))
            hidden = torch.bmm(x, w.transpose(1, 2)) + b[:, None]
            parts.append(torch.bmm(hidden.relu(), v.transpose(1, 2)) + d[:, None])
        return attributes(torch.cat(parts, -1))

    @torch.no_grad()
    def unpack(self, base, i):
        base.grid.copy_(self.grid[i:i+1])
        for dst, src in zip(base.heads.parameters(), self.params):
            dst.copy_(src[i])
        return base


def fit(cfg, mode, seed, textures, device, root):
    labels = cases(cfg, mode)
    batch = len(labels)
    set_seed(seed)
    base = Material(mode, cfg["grid"])
    model = ParallelFits(base, batch).to(device)
    tex = torch.cat([shifted(textures[name], shift, cfg) for name, shift in labels]).to(device)
    rng = torch.Generator(device=device).manual_seed(seed)
    optimizer = torch.optim.Adam([{"params": [model.grid], "lr": 0.04},
                                  {"params": model.params.parameters(), "lr": 0.01}])
    if device.type == "cuda":
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
    start = time.perf_counter()
    for _ in range(cfg["steps"]):
        uv = torch.rand(cfg["samples"], 2, generator=rng, device=device).expand(batch, -1, -1)
        target = sample_batch(tex, uv)
        target[..., 3:6] = unit(target[..., 3:6])
        optimizer.zero_grad(set_to_none=True)
        # Sum independent mean losses to preserve the single-fit gradient scale.
        loss = objective(model(uv).reshape(-1, 9), target.reshape(-1, 9)) * batch
        loss.backward()
        optimizer.step()
    if not torch.isfinite(loss).item():
        raise FloatingPointError((mode, seed))
    elapsed = time.perf_counter() - start
    stats = dict(seconds=elapsed, fits=batch, device=str(device),
                 peak_mib=torch.cuda.max_memory_allocated()/2**20 if device.type=="cuda" else 0)
    folder = root / f"{mode}_{seed}"
    model.cpu()
    for i, (name, shift) in enumerate(labels):
        single = model.unpack(base, i)
        for bits in cfg["bits"]:
            export(single, folder / name / shift / f"b{bits}", cfg["size"], bits)
    write_json(folder / "done.json", stats)
    print(mode, seed, stats, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/ablation.yaml")
    args = parser.parse_args()
    cfg = load_yaml(ROOT / args.config)
    torch.set_num_threads(2)
    device = select_device(cfg["device"])
    root = ROOT / cfg["run_dir"]
    textures = {n: load_maps(ROOT / "data/processed/pbr" / n, cfg["size"]) for n in cfg["materials"]}
    manifest = dict(config=cfg, torch=str(torch.__version__),
                    hashes={n: hashlib.sha256(t.numpy().tobytes()).hexdigest() for n, t in textures.items()})
    if root.exists():
        if json.loads((root / "manifest.json").read_text()) != manifest:
            raise ValueError("Configuration or inputs changed. Use a fresh run_dir.")
    else:
        write_json(root / "manifest.json", manifest)
    for seed in cfg["seeds"]:
        for mode in cfg["modes"]:
            if not (root / f"{mode}_{seed}" / "done.json").exists():
                fit(cfg, mode, seed, textures, device, root)


if __name__ == "__main__":
    main()
