"""Evaluate a saved run, including NPZ round trips and real file lengths."""

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from statistics import mean, median

import torch
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.inspect_latent import feature_sheet
from src.codec import decode, encode, load_model
from src.dataset import ImageFolderDataset, load_image_tensor, save_image_tensor
from src.metrics import mse, psnr, ssim
from src.utils import file_size_bytes, select_device, write_json


def quality(x, y):
    db = psnr(x, y)
    return dict(mse=mse(x, y), psnr_db=db if math.isfinite(db) else None, ssim=ssim(x, y))


def storage(png, jpeg, latent, decoder, count, pixels):
    """All sizes are file lengths. Ratios above one indicate savings over PNG."""
    def cost(total):
        return dict(total_bytes=total, bytes_per_image=total / count,
                    bpp=8 * total / (pixels * count), ratio_vs_png=png / total)
    return dict(png=cost(png), jpeg95=cost(jpeg), latent=cost(latent),
                shared=cost(latent + decoder), separate=cost(latent + count * decoder))


def comparison(folder, size, label):
    sheet = Image.new("RGB", (4 * size, size + 40), "#182330")
    draw = ImageDraw.Draw(sheet)
    panels = [("input.png", label), ("int8.png", "INT8 reconstruction"),
              ("error.png", "Mean absolute error x5"), ("q95.jpg", "JPEG quality 95")]
    for i, (name, title) in enumerate(panels):
        draw.text((i * size + 10, 12), title, fill="white", font_size=14)
        with Image.open(folder / name) as panel:
            sheet.paste(panel, (i * size, 40))
    return sheet


@torch.inference_mode()
def score_one(x, folder, model, decoder, size, repeats):
    folder.mkdir(exist_ok=True)
    png, jpg, npz = (folder / name for name in ("input.png", "q95.jpg", "latent.npz"))
    save_image_tensor(x, png)
    with Image.open(png) as image:
        image.save(jpg, quality=95, subsampling=0)
    encode_ms, decode_ms = [], []
    for i in range(repeats + 1):
        z, t1 = encode(model, x, npz)
        y, t2 = decode(decoder, size, npz)
        if i:  # Skip one warm-up round per image.
            encode_ms.append(t1)
            decode_ms.append(t2)
    continuous = decoder(z)[0].cpu()
    feature_sheet(npz).save(folder / "channels.png")
    save_image_tensor(continuous, folder / "continuous.png")
    save_image_tensor(y, folder / "int8.png")
    saved = load_image_tensor(folder / "int8.png", size)
    error = (x - saved).abs().mean(0, keepdim=True)
    save_image_tensor(5 * error.expand_as(x), folder / "error.png")
    return dict(png_bytes=file_size_bytes(png), jpeg_bytes=file_size_bytes(jpg),
                latent_bytes=file_size_bytes(npz), latent_shape=list(z.shape),
                encode_ms=median(encode_ms), decode_ms=median(decode_ms),
                continuous=quality(x, continuous), int8=quality(x, y),
                saved=quality(x, saved), jpeg95=quality(x, load_image_tensor(jpg, size)))


def evaluate(run, device, repeats=7):
    cfg = json.loads((run / "config.json").read_text(encoding="utf-8"))
    train = json.loads((run / "training.json").read_text(encoding="utf-8"))
    model, size = load_model(run / "autoencoder.pt", device)
    decoder, dec_size = load_model(run / "decoder.pt", device, decoder_only=True)
    if dec_size != size or not all(torch.equal(v, decoder.state_dict()[k])
                                    for k, v in model.decoder.state_dict().items()):
        raise ValueError("Decoder and model are from different runs")
    data = ImageFolderDataset(ROOT / (cfg["test_dir"] or cfg["data_dir"]), size)
    split = "held_out" if cfg["test_dir"] else "training"
    decoder_bytes = file_size_bytes(run / "decoder.pt")
    sheet = Image.new("RGB", (4 * size, (size + 40) * min(4, len(data))))
    rows = []
    seen = set()
    for index, x in enumerate(data):
        digest = hashlib.sha256(x.numpy().tobytes()).hexdigest()
        if split == "held_out" and (digest in train["train_hashes"] or digest in seen):
            raise ValueError(f"Duplicate test pixels or overlap with training: {data.paths[index]}")
        seen.add(digest)
        folder = run / f"sample_{index:03d}"
        row = score_one(x, folder, model, decoder, size, repeats)
        row["source"] = data.paths[index].relative_to(ROOT / (cfg["test_dir"] or cfg["data_dir"])).as_posix()
        row["standalone_bytes"] = row["latent_bytes"] + decoder_bytes
        row["sha256_pixels"] = digest
        rows.append(row)
        if index < 4:
            sheet.paste(comparison(folder, size, f"Input {index + 1}  /  {split}"), (0, index * (size + 40)))
    sheet.save(run / "comparison.png")
    sizes = storage(*(sum(row[k] for row in rows) for k in ("png_bytes", "jpeg_bytes", "latent_bytes")),
                    decoder_bytes, len(rows), size ** 2)
    scores = {}
    for stage in ("continuous", "int8", "saved", "jpeg95"):
        scores[stage] = {}
        for metric in ("mse", "psnr_db", "ssim"):
            values = [row[stage][metric] for row in rows]
            scores[stage][metric] = mean(values) if None not in values else None
    result = dict(split=split, count=len(rows), image_size=size, device=str(device),
                  autoencoder_bytes=file_size_bytes(run / "autoencoder.pt"), decoder_bytes=decoder_bytes,
                  storage=sizes, mean_quality=scores, repeats=repeats,
                  encode_ms=mean(r["encode_ms"] for r in rows),
                  decode_ms=mean(r["decode_ms"] for r in rows))
    write_json(run / "metrics.json", {**result, "samples": rows})
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", default="outputs/runs/fp32-single")
    parser.add_argument("--device", default="auto")
    args = parser.parse_args()
    torch.set_num_threads(2)
    evaluate(ROOT / args.run_dir, select_device(args.device))
