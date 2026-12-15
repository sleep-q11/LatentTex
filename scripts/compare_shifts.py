"""Compare the two 8-bit offset experiments on the same assets and seeds."""

import csv
from pathlib import Path
from statistics import mean
import sys

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.report_material import table

RUN = ROOT / "outputs/runs/pbr_2c"


def compare():
    results = []
    for tag, folder in [("A", RUN), ("B", RUN.with_name("pbr_2c_repeat"))]:
        with (folder / "paired.csv").open(encoding="utf8") as f:
            rows = [r for r in csv.DictReader(f) if r["bits"]=="8"]
        for baseline in ("independent", "normal2"):
            for shift in ("normal", "arm"):
                for name in ["all", "red_brick", "wood_planks", "rusty_metal_03", "rusty_metal_04"]:
                    group = [r for r in rows if r["baseline"]==baseline and r["shift"]==shift
                             and name in ("all", r["material"])]
                    if len(group) != (12 if name=="all" else 3):
                        raise ValueError("Incomplete 8-bit comparison")
                    values = {k: mean(float(r[k]) for r in group)
                              for k in ("loss","uv_loss","color_db","angle_deg","ao_mae","rough_mae","metal_mae")}
                    results.append(dict(offset=tag, baseline=baseline, shift=shift, material=name,
                                        positive=sum(float(r["loss"])>0 for r in group), **values))
    table(RUN/"shifts.csv", results)
    return results


def chart(rows):
    view = [r for r in rows if r["baseline"]=="normal2" and r["material"]!="all"]
    canvas = Image.new("RGB", (1020, 478), "#f5f7f9")
    draw = ImageDraw.Draw(canvas)
    ink = "#163148"
    draw.text((32, 19), "Does spatial alignment help the shared decoder?", fill=ink, font_size=26)
    draw.text((32, 64), "Extra loss after shifting, relative to independent N2     /     8 bit     /     loss x 1,000,000",
              fill="#41576e", font_size=17)
    scale = 245 / max(1, max(abs(r["loss"]*1e6) for r in view))
    for j, shift in enumerate(["normal", "arm"]):
        zero = 245 + j*391
        draw.text((zero-6, 105), ["Normal shifted", "ARM shifted"][j], fill=ink, font_size=19)
        draw.line((zero, 141, zero, 410), fill="#708699", width=1)
        for i, name in enumerate(["red_brick", "wood_planks", "rusty_metal_03", "rusty_metal_04"]):
            y = 148 + i*67
            if not j:
                draw.text((32, y+9), name.replace("_", " ").title(), fill=ink, font_size=17)
            for k, offset in enumerate(["A", "B"]):
                row = next(r for r in view if r["material"]==name and r["offset"]==offset and r["shift"]==shift)
                val = row["loss"]*1e6
                x = zero + val*scale
                top = y + k*22
                draw.rectangle((min(x,zero),top,max(x,zero),top+14), fill=["#10796d", "#406bb4"][k])
                draw.text((max(x,zero)+6, top-3), f"{val:+.1f}", fill=ink, font_size=14)
    for i, label in enumerate(["Offset A","Offset B"]):
        left = 32 + 133*i
        draw.rectangle((left, 437, left+15, 452), fill=["#10796d", "#406bb4"][i])
        draw.text((left+22, 433), label, fill=ink, font_size=16)
    draw.text((330,433), "Positive values indicate a larger alignment benefit for the joint model.",
              fill=ink, font_size=16)
    canvas.save(RUN/"shifts.png")


if __name__ == "__main__":
    chart(compare())
