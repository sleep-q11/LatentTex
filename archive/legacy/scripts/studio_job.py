"""Studio job: preflight, official RTXNTC round trips and fixed-view evaluation."""
import csv
import json
from pathlib import Path
from statistics import mean
import sys

from PIL import Image

from scripts.ntc_fit import CLI, KEYS, OUT, prepare, rgb, run, save

JOBS = Path("outputs/runs/studio")
ARMS = ("mid", "weighted")
NAMES = ("官方默认", "智能加权")
SAMPLES = {
    "蓝釉地砖": "poly1k/blue_floor_tiles_01",
    "深色木板": "poly1k/dark_paneled_wood",
    "牛仔织物": "poly1k/denim_fabric_03",
    "岩石": "poly1k/aerial_rocks_02",
    "苔藓混凝土": "poly1k/concrete_moss",
    "金属板": "ambient2k/MetalPlates013",
    "砖石地面": "poly4k/brick_floor_003",
}


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def inputs(folder):
    return [folder / (k + ".png") for k in KEYS]


def validate(paths):
    if len(paths) != 3:
        raise ValueError("需要颜色、OpenGL 法线、ARM 三张贴图")
    sizes = []
    for path in paths:
        with Image.open(path) as im:
            if im.mode not in ("RGB", "RGBA", "P"):
                raise ValueError(f"请提供 8 位 RGB 贴图: {path.name}")
            sizes.append(im.size)
    w, h = sizes[0]
    if len(set(sizes)) != 1 or h != w or not 256 <= w <= 4096 or w & (w-1):
        raise ValueError("三图须等大、正方形，边长 256 / 512 / 1024 / 2048 / 4096")


def scores(folder):
    if (folder / "scores.json").exists():
        rows = read(folder / "scores.json")
    else:
        with (folder.parent / "test.csv").open(encoding="utf8") as f:
            rows = [r for r in csv.DictReader(f) if r["material"] == folder.name]
    return {a: {k: mean(float(r[k]) for r in rows if r["arm"] == a)
                for k in ("psnr", "ssim", "flip")} for a in ARMS}


def report(folder):
    result = read(folder / "meta.json")
    result["quality"] = scores(folder)
    result["arms"] = {a: read(folder / a / "stats.json") for a in ARMS}
    result["evaluation"] = "configs/views.yaml test[0:4], GGX 512x512 LOD0, foreground mean"
    return result


def job(out, rate, paths):
    if not CLI.exists():
        raise FileNotFoundError(CLI)
    validate(paths)
    print("正在分析八通道 GGX 敏感度", flush=True)
    prepare(paths[0].stem, out, list(map(rgb, paths)))
    steps = max(4000, read(out / "meta.json")["side"] * 4000 // 1024)
    for arm, name in zip(ARMS, NAMES):
        print(f"RTXNTC · {name}训练与解码 · {steps} 步", flush=True)
        run(out, arm, steps, rate)
    print("正在评估四个视角的 PSNR / SSIM / FLIP", flush=True)
    import yaml
    from viewer.ntc_panel import GGX, SIDE, VIEW, load_maps, mask_for, quality
    views = yaml.safe_load(VIEW.read_text())["test"][:4]
    engine = GGX()

    def render(arm):
        return engine.render(load_maps(out.parent, "", out.name, arm), views)

    ref = render("ref")
    rows = []
    for arm in ARMS:
        for i, image in enumerate(render(arm)):
            rows.append(dict(arm=arm, view=i, **quality(ref[i], image, mask_for(views[i], SIDE))))
    save(out / "scores.json", rows)
    save(out / "report.json", report(out))


if __name__ == "__main__":
    job(Path(sys.argv[1]), float(sys.argv[2]), list(map(Path, sys.argv[3:])))
