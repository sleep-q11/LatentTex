import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import torch
from PIL import Image

from models import Autoencoder
from scripts.evaluate import evaluate, storage
from scripts.train import train
from src.codec import decode, encode, load_model
from src.dataset import load_image_tensor
from src.utils import (load_quantized_latent, quantize_latent,
                       save_quantized_latent)


class CodecTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_quantization_round_trip(self):
        path = self.root / "latent.npz"
        for z in (torch.zeros(1, 4, 2, 2), torch.randn(1, 4, 2, 2)):
            q, scale = quantize_latent(z)
            save_quantized_latent(path, q, scale)
            saved, step = load_quantized_latent(path)
            self.assertGreater(step, 0)
            self.assertTrue(torch.equal(q, saved))
            self.assertLessEqual((z - saved.float() * step).abs().max().item(), step / 2 + 1e-6)

    def test_invalid_latent(self):
        path = self.root / "invalid.npz"
        for scale, dtype in ((0, np.int8), (np.nan, np.int8), (1, np.float32)):
            np.savez(path, scale=scale, latent=np.zeros((1, 4, 2, 2), dtype))
            with self.assertRaises(ValueError):
                load_quantized_latent(path)

    def test_decoder_needs_only_weights_and_latent(self):
        model = Autoencoder(4).eval()
        ckpt = self.root / "decoder.pt"
        torch.save(dict(latent_channels=4, image_size=32,
                        state_dict=model.decoder.state_dict()), ckpt)
        payload = self.root / "sample.npz"
        z, _ = encode(model, torch.rand(3, 32, 32), payload)
        q, step = quantize_latent(z)
        decoder, size = load_model(ckpt, torch.device("cpu"), decoder_only=True)
        actual, _ = decode(decoder, size, payload)
        torch.testing.assert_close(actual, model.decode(q.float() * step)[0])
        with self.assertRaises(ValueError):
            decode(decoder, 64, payload)

    def test_amortization(self):
        sizes = storage(600, 400, 200, 300, 2, 100)
        self.assertEqual(sizes["latent"]["ratio_vs_png"], 3)
        self.assertEqual(sizes["shared"]["bytes_per_image"], 250)
        self.assertEqual(sizes["shared"]["bpp"], 20)
        self.assertEqual(sizes["separate"]["total_bytes"], 800)

    def test_cpu_pipeline_and_pixel_overlap(self):
        run = self.root / "run"
        for split, color in (("train", 20), ("test", 128)):
            folder = self.root / split
            folder.mkdir()
            Image.new("L", (48, 24), color).save(folder / f"{split}.png")
        self.assertEqual(load_image_tensor(self.root / "test/test.png", 32).shape, (3, 32, 32))
        cfg = dict(seed=42, device="cpu", image_size=32, latent_channels=4, epochs=2,
                   learning_rate=0.001, batch_size=1, num_workers=0,
                   data_dir=str(self.root / "train"), test_dir=str(self.root / "test"))
        train(cfg, run)
        evaluate(run, torch.device("cpu"), repeats=1)
        result = json.loads((run / "metrics.json").read_text())
        with Image.open(run / "sample_000/channels.png") as sheet:
            sheet.verify()
        self.assertEqual(result["split"], "held_out")
        total = sum((run / p).stat().st_size for p in ("decoder.pt", "sample_000/latent.npz"))
        self.assertEqual(result["storage"]["shared"]["total_bytes"], total)
        Image.new("L", (48, 24), 20).save(self.root / "test/test.png")
        with self.assertRaisesRegex(ValueError, "overlap"):
            evaluate(run, torch.device("cpu"), repeats=1)
