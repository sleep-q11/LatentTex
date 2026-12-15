"""Verify exported sizes, score unseen UV probes, and draw side-lit normals."""

import argparse
import csv
import json
import sys
from pathlib import Path
from statistics import mean

import torch
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from models.material import sample, unit
from src.material import load_maps, render, restore, metrics
from src.metrics import ssim


def table(path, rows):
    with path.open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def panels(reference, decoded, size, out):
    # Same grazing light for every surface. Isolate N·L from albedo and BRDF.
    light = unit(torch.tensor([-1.0, 0.45, 0.32]))
    labels = ["Color", "Normal", "Side light", "Normal error"]
    canvas = Image.new("RGB", (4 * (size + 8) + 10, 3 * (size + 37) + 54), "#132632")
    draw = ImageDraw.Draw(canvas)
    draw.text((12, 12), f"{out.parent.name}   /   LOD 0   /   {out.stem}   /   white error = 15 deg or more",
              font_size=17, fill="#ecf4f8")
    for i, (name, x) in enumerate([("Reference", reference), *decoded.items()]):
        y = 50 + i * (size + 37)
        n = x[:, 3:6]
        lambert = (n @ light).clamp(0, 1)
        angle = torch.rad2deg(torch.acos((n * reference[:, 3:6]).sum(1).clamp(-1, 1)))
        if i == 0:
            angle.zero_()
        for j, data in enumerate([x[:, :3], n * 0.5 + 0.5, lambert[:, None], angle[:, None]/15]):
            left = 10 + j * (size + 8)
            draw.text((left, y), f"{name}  /  {labels[j]}", fill="#dfefef", font_size=15)
            rgb = data.expand(-1, 3).reshape(size, size, 3).clamp(0, 1)
            canvas.paste(Image.fromarray((255*rgb).round().byte().numpy()), (left, y + 24))
    canvas.save(out)


@torch.no_grad()
def report(root, names=None):
    torch.set_num_threads(2)
    cfg = json.loads((root / "config.json").read_text())
    size = cfg["size"]
    with (root / "metrics.csv").open(encoding="utf8") as f:
        training = list(csv.DictReader(f))
    index = {(r["material"], r["mode"], int(r["seed"]), int(r["bits"])): r for r in training}
    uv = torch.rand(8192, 2, generator=torch.Generator().manual_seed(2026))
    checks = []
    for name in names or cfg["materials"]:
        texture = load_maps(ROOT / "data/processed/pbr" / name, size)
        ref = texture[0].permute(1, 2, 0).reshape(-1, 9)
        probe = sample(texture, uv)
        probe[:, 3:6] = unit(probe[:, 3:6])
        print(name, "ARM standard deviation", ref[:, 6:].std(dim=0).tolist())
        for bits in cfg["bits"]:
            totals = set()
            for seed in cfg["seeds"]:
                decoded = {}
                for mode in cfg["modes"]:
                    folder = root / name / f"{mode}_{seed}" / f"b{bits}"
                    record = index[name, mode, seed, bits]
                    actual = sum(p.stat().st_size for p in folder.iterdir() if p.is_file())
                    totals.add(actual)
                    model, saved_size = restore(folder, "cpu")
                    if actual != int(record["total"]) or saved_size != size or model.mode != mode:
                        raise ValueError(folder)
                    x = render(model, size)
                    scores = metrics(x, ref)
                    for key, val in scores.items():
                        if abs(val - float(record[key])) > 0.001:
                            raise ValueError((folder, key, val, record[key]))
                    decoded[mode] = x
                    pred = model(uv)
                    torch.testing.assert_close(pred[:, 3:6].norm(dim=1), torch.ones(len(uv)))
                    color = x[:, :3].reshape(size, size, 3).permute(2, 0, 1)
                    checks.append(dict(material=name, bits=bits, seed=seed, mode=mode,
                                       color_ssim=ssim(texture[0, :3], color),
                                       **metrics(pred, probe)))
                if seed == cfg["seeds"][0]:
                    panels(ref, decoded, size, root / name / f"b{bits}_s{seed}.png")
            if len(totals) != 1:
                raise ValueError("Budget mismatch")
    if names:
        return
    table(root / "uv.csv", checks)
    summary = []
    for name in ["all", *cfg["materials"]]:
        for bits in [0, *cfg["bits"]]:
            for mode in cfg["modes"]:
                rows = [r for r in training if r["mode"] == mode and int(r["bits"]) == bits
                        and name in ("all", r["material"])]
                if len(rows) != len(cfg["seeds"]) * (len(cfg["materials"]) if name=="all" else 1):
                    raise ValueError("Incomplete experiment")
                keys = ("color_db", "angle_deg", "angle_p95", "ao_mae", "rough_mae", "metal_mae", "loss")
                result = {k: mean(float(r[k]) for r in rows) for k in keys}
                probes = [r for r in checks if r["mode"] == mode and r["bits"] == bits
                          and name in ("all", r["material"])]
                summary.append(dict(material=name, bits=bits, mode=mode, total=rows[0]["total"],
                                    **result, color_ssim=mean(r["color_ssim"] for r in probes) if probes else None,
                                    uv_loss=mean(r["loss"] for r in probes) if probes else None))
    table(root / "summary.csv", summary)
    for r in summary:
        if r["material"]=="all" or r["bits"]==8:
            print(*(round(v, 6) if type(v)==float else v for v in r.values()))
    stats = [r for r in training if r["bits"]=="0"]
    print("Fit seconds, peak MiB", sum(float(r["seconds"]) for r in stats), max(float(r["peak_mib"]) for r in stats))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, default=Path("outputs/runs/pbr_grid_v1"))
    parser.add_argument("--materials", nargs="+")
    args = parser.parse_args()
    report(ROOT / args.run_dir, args.materials)
