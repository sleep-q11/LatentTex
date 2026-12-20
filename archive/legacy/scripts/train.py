"""Train on RGB images and export separate full and decoder-only weights."""

import argparse
import hashlib
import sys
import time
from pathlib import Path

import torch
from PIL import Image, ImageDraw
from torch.utils.data import DataLoader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from models import Autoencoder, count_parameters
from src.dataset import ImageFolderDataset
from src.utils import ensure_demo_image, load_yaml, select_device, set_seed, write_json


def plot_loss(losses, path):
    image = Image.new("RGB", (640, 270), "white")
    draw = ImageDraw.Draw(image)
    draw.text((25, 14), f"Training MSE    {losses[0]:.6f} -> {losses[-1]:.6f}", fill="#183650", font_size=17)
    draw.line([(68, 52), (68, 230), (610, 230)], fill="#899ba9")
    peak = max(max(losses), 1e-8)
    for i in range(5):
        y = 230 - i * 44
        draw.text((8, y - 6), f"{peak*i/4:.4f}", fill="#324c62")
        draw.line([(69, y), (610, y)], fill="#e3edf3")
    draw.line([(68 + 542*i/max(1, len(losses)-1), 230 - 176*v/peak)
               for i, v in enumerate(losses)], fill="#007f80", width=3)
    draw.text((68, 240), "1", fill="black")
    draw.text((308, 240), "Epoch", fill="black")
    draw.text((580, 240), str(len(losses)), fill="black")
    image.save(path)


def train(cfg, run):
    set_seed(cfg["seed"])
    device = select_device(cfg["device"])
    size = cfg["image_size"]
    if size < 16 or size % 16 or cfg["epochs"] < 1:
        raise ValueError("Use a positive multiple of 16 for image_size and at least one epoch")
    if cfg["data_dir"] == "data/samples":
        ensure_demo_image(ROOT / "data/samples/demo.png")
    data = ImageFolderDataset(ROOT / cfg["data_dir"], size)
    samples = data
    generator = None
    if cfg.get("cache_samples"):
        # Small sweeps share the same batch order even when model widths differ.
        samples = torch.stack(list(data))
        generator = torch.Generator().manual_seed(cfg["seed"])
    loader = DataLoader(samples, batch_size=cfg["batch_size"], shuffle=True,
                        generator=generator, num_workers=cfg["num_workers"])
    run.mkdir(parents=True, exist_ok=False)
    model = Autoencoder(cfg["latent_channels"]).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg["learning_rate"])
    if device.type == "cuda":
        torch.cuda.synchronize(device)
        torch.cuda.reset_peak_memory_stats(device)
    losses = []
    start = time.perf_counter()
    for epoch in range(1, cfg["epochs"] + 1):
        total = 0.0
        for x in loader:
            x = x.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = torch.nn.functional.mse_loss(model(x), x)
            loss.backward()
            optimizer.step()
            total += loss.item() * len(x)
        losses.append(total / len(data))
        if epoch == 1 or epoch % 50 == 0 or epoch == cfg["epochs"]:
            print(f"epoch={epoch:04d} mse={losses[-1]:.7f}", flush=True)
    elapsed = time.perf_counter() - start
    stats = dict(device=str(device), torch_version=str(torch.__version__),
                 precision="FP32", tf32=False,
                 gpu=torch.cuda.get_device_name(device) if device.type == "cuda" else None,
                 peak_allocated_mib=torch.cuda.max_memory_allocated(device)/2**20 if device.type == "cuda" else 0,
                 peak_reserved_mib=torch.cuda.max_memory_reserved(device)/2**20 if device.type == "cuda" else 0,
                 images=len(data), epochs=cfg["epochs"], seconds=elapsed,
                 first_mse=losses[0], last_mse=losses[-1], parameters=count_parameters(model),
                 decoder_parameters=count_parameters(model.decoder))
    # Record normalized pixels, so renamed copies also count as train/test overlap.
    stats["train_hashes"] = [hashlib.sha256(x.numpy().tobytes()).hexdigest() for x in data]
    for name, module in (("autoencoder", model), ("decoder", model.decoder)):
        torch.save(dict(state_dict=module.state_dict(), latent_channels=cfg["latent_channels"],
                        image_size=size), run / f"{name}.pt")
    write_json(run / "config.json", cfg)
    write_json(run / "training.json", stats)
    write_json(run / "loss.json", losses)
    plot_loss(losses, run / "loss.png")
    print(run, elapsed, "seconds", stats["peak_allocated_mib"], "MiB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/autoencoder.yaml")
    parser.add_argument("--epochs", type=int)
    parser.add_argument("--run-dir")
    args = parser.parse_args()
    config = load_yaml(ROOT / args.config)
    if args.epochs is not None:
        config["epochs"] = args.epochs
    train(config, ROOT / (args.run_dir or config["run_dir"]))
