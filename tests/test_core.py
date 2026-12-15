import unittest

import torch

from models.autoencoder import Autoencoder
from src.metrics import mse, psnr, ssim
from src.utils import dequantize_latent, quantize_latent


class CoreTests(unittest.TestCase):
    @torch.no_grad()
    def test_model_shape(self) -> None:
        model = Autoencoder()
        image = torch.rand(1, 3, 256, 256)
        latent = model.encode(image)
        reconstruction = model.decode(latent)
        self.assertEqual(tuple(latent.shape), (1, 64, 16, 16))
        self.assertEqual(tuple(reconstruction.shape), tuple(image.shape))
        self.assertGreaterEqual(float(reconstruction.min()), 0.0)
        self.assertLessEqual(float(reconstruction.max()), 1.0)

    def test_quantization_shape_and_range(self) -> None:
        latent = torch.randn(1, 64, 16, 16)
        quantized, scale = quantize_latent(latent)
        restored = dequantize_latent(quantized, scale, torch.device("cpu"))
        self.assertEqual(quantized.dtype, torch.int8)
        self.assertEqual(tuple(restored.shape), tuple(latent.shape))
        self.assertLessEqual(int(quantized.max()), 127)
        self.assertGreaterEqual(int(quantized.min()), -128)

    def test_metrics_identity(self) -> None:
        image = torch.rand(1, 3, 32, 32)
        self.assertEqual(mse(image, image), 0.0)
        self.assertEqual(psnr(image, image), float("inf"))
        self.assertAlmostEqual(ssim(image, image), 1.0, places=4)


if __name__ == "__main__":
    unittest.main()

