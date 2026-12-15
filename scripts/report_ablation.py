"""Reopen 2C packages and compute paired effects on pixels and random UVs."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from statistics import mean

import torch
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from models.material import sample, unit
from scripts.ablate_material import cases, shifted
from scripts.report_material import table
from src.material import load_maps, restore, render, metrics
from src.packed import HEADER


def paired(rows):
    """Positive = alignment helps joint more than the specified independent layout."""
    ix = {(r["material"], r["seed"], r["bits"], r["mode"], r["shift"]): r for r in rows}
    effects = []
    for r in rows:
        if r["mode"] != "joint" or r["shift"] == "aligned":
            continue
        key = (r["material"], r["seed"], r["bits"])
        for baseline in ("independent", "normal2"):
            ref = ix[key + ("joint", "aligned")]
            base = ix[key + (baseline, "aligned")]
            other = ix[key + (baseline, r["shift"])]
            effects_row = dict(material=key[0], seed=key[1], bits=key[2], shift=r["shift"], baseline=baseline)
            for metric in ("loss", "uv_loss", "angle_deg", "color_db", "ao_mae", "rough_mae", "metal_mae"):
                sign = -1 if metric == "color_db" else 1
                effects_row[metric] = sign * ((r[metric]-ref[metric]) - (other[metric]-base[metric]))
            effects.append(effects_row)
    return effects


def preview(path, ref, predictions, size):
    models = ["Reference", "Joint", "Independent N1", "Independent N2"]
    canvas = Image.new("RGB", (4*(size+10)+10, 3*(size+8)+90), "#10232f")
    draw = ImageDraw.Draw(canvas)
    draw.text((12, 10), f"{path.stem}    /    8 bit     /     Color, side light, normal error (white = 10 degrees)",
              font_size=17, fill="white")
    light = unit(torch.tensor([-1., 0.45, 0.32]))
    for col, x in enumerate([ref] + predictions):
        left = 10 + col*(size+10)
        n = x[:, 3:6]
        a = ref[:, 3:6]
        angle = torch.rad2deg(torch.atan2(torch.linalg.cross(a, n).norm(dim=1), (a*n).sum(1)))
        draw.text((left, 45), models[col], fill="#ccedf0", font_size=16)
        for j, v in enumerate([x[:, :3], (n @ light)[:, None], angle[:, None]/10]):
            rgb = v.expand(-1, 3).reshape(size, size, 3).clamp(0, 1)
            canvas.paste(Image.fromarray((255*rgb).round().byte().numpy()), (left, 72 + j*(size+8)))
    canvas.save(path)


@torch.inference_mode()
def evaluate(root):
    torch.set_num_threads(2)
    manifest = json.loads((root/"manifest.json").read_text())
    cfg = manifest["config"]
    size = cfg["size"]
    uv = torch.rand(8192, 2, generator=torch.Generator().manual_seed(2026))
    targets = {}
    for name in cfg["materials"]:
        t = load_maps(ROOT / "data/processed/pbr" / name, size)
        if hashlib.sha256(t.numpy().tobytes()).hexdigest() != manifest["hashes"][name]:
            raise ValueError(f"Input changed: {name}")
        for shift in cfg["shifts"]:
            tex = shifted(t, shift, cfg)
            probe = sample(tex, uv)
            probe[:, 3:6] = unit(probe[:, 3:6])
            targets[name, shift] = (tex[0].permute(1, 2, 0).reshape(-1, 9), probe)
    rows, pictures, budgets = [], {}, {}
    for seed in cfg["seeds"]:
        for mode in cfg["modes"]:
            folder = root / f"{mode}_{seed}"
            if not (folder / "done.json").exists():
                raise FileNotFoundError(folder)
            for name, shift in cases(cfg, mode):
                ref, probe = targets[name, shift]
                for bits in cfg["bits"]:
                    pack = folder / name / shift / f"b{bits}"
                    model, side = restore(pack, "cpu")
                    c = model.grid.shape[1]
                    files = list(pack.glob("grid*.ltx"))
                    if (side != size or model.mode != mode or len(files) != c
                            or model.grid.shape[-1] != cfg["grid"]):
                        raise ValueError(pack)
                    for p in files:
                        with p.open("rb") as f:
                            if HEADER.unpack(f.read(HEADER.size))[1] != bits:
                                raise ValueError(p)
                    weights = (pack/"decoder.bin").stat().st_size
                    total = weights + sum(p.stat().st_size for p in files)
                    if budgets.setdefault((c, bits), total) != total:
                        raise ValueError(f"Unequal budget {pack}")
                    x = render(model, size)
                    pred = model(uv)
                    torch.testing.assert_close(pred[:, 3:6].norm(dim=1), torch.ones(len(uv)))
                    rows.append(dict(material=name, shift=shift, mode=mode, channels=c,
                                     seed=seed, bits=bits, decoder=weights, total=total,
                                     bpp=8*total/size**2, **metrics(x, ref),
                                     **{"uv_"+k:v for k,v in metrics(pred, probe).items()}))
                    if bits == 8 and seed == cfg["seeds"][0] and shift == "aligned" and c == 6:
                        pictures[name, mode] = x
            print(folder.name, len(rows), flush=True)
    table(root/"scores.csv", rows)
    table(root/"paired.csv", paired(rows))
    summary = []
    for mode in cfg["modes"]:
        for shift in cfg["shifts"]:
            for bits in cfg["bits"]:
                items = [r for r in rows if (r["mode"], r["shift"], r["bits"]) == (mode, shift, bits)]
                if items:
                    summary.append(dict(mode=mode, shift=shift, bits=bits,
                                        **{k: mean(r[k] for r in items) for k in items[0]
                                           if k not in ("material", "seed", "mode", "shift", "bits")}))
    table(root/"summary.csv", summary)
    if pictures:
        for name in cfg["materials"]:
            preview(root/f"{name}.png", targets[name, "aligned"][0],
                    [pictures[name, mode] for mode in ("joint", "independent", "normal2")], size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, default=Path("outputs/runs/pbr_2c"))
    evaluate(ROOT / parser.parse_args().run_dir)
