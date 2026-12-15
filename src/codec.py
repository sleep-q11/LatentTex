"""The payload is one NPZ. Decoding requires only that file and decoder weights."""

from time import perf_counter
from pathlib import Path

import torch

from models import Autoencoder, Decoder
from src.packed import load_packed, save_packed
from src.utils import (dequantize_latent, load_quantized_latent, quantize_latent,
                       save_quantized_latent)


def load_model(path, device, decoder_only=False):
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    module = Decoder if decoder_only else Autoencoder
    model = module(checkpoint["latent_channels"])
    weights = checkpoint["state_dict"]
    # Older runs stored both halves in a single checkpoint.
    if decoder_only and any(key.startswith("decoder.") for key in weights):
        weights = {k.removeprefix("decoder."): v for k, v in weights.items()
                   if k.startswith("decoder.")}
    model.load_state_dict(weights)
    return model.to(device).eval(), checkpoint["image_size"]


def synchronize(device):
    if device.type == "cuda":
        torch.cuda.synchronize(device)


@torch.inference_mode()
def encode(model, image, path, bits=None):
    """Preprocessed image on CPU -> file, including device copies and I/O."""
    device = next(model.parameters()).device
    synchronize(device)
    start = perf_counter()
    z = model.encode(image.unsqueeze(0).to(device))
    if Path(path).suffix.lower() == ".ltx":
        save_packed(path, z, 8 if bits is None else bits)
    else:
        if bits is not None:
            raise ValueError("Use .ltx for configurable bit depth")
        q, scale = quantize_latent(z)
        save_quantized_latent(path, q, scale)
    synchronize(device)
    return z, (perf_counter() - start) * 1000


@torch.inference_mode()
def decode(decoder, size, path):
    """File -> RGB float tensor on CPU. No access to the original image."""
    device = next(decoder.parameters()).device
    synchronize(device)
    start = perf_counter()
    expected = (1, decoder.latent_channels, size // 16, size // 16)
    if Path(path).suffix.lower() == ".ltx":
        z = load_packed(path, expected).to(device)
    else:
        q, scale = load_quantized_latent(path)
        if tuple(q.shape) != expected:
            raise ValueError("Latent dimensions do not match decoder")
        z = dequantize_latent(q, scale, device)
    image = decoder(z)[0].cpu()
    synchronize(device)
    return image, (perf_counter() - start) * 1000
