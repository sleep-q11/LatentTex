from pathlib import Path
import tempfile
import unittest

import torch

from models import Autoencoder
from src.codec import decode, encode
from src.packed import BITS, HEADER, load_packed, save_packed


class PackedTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "a.ltx"

    def test_all_widths_padding_and_error_bound(self):
        x = torch.linspace(-1.5, 2.8, 257).reshape(1, 1, 1, -1)
        for bits in BITS:
            with self.subTest(bits=bits):
                save_packed(self.path, x, bits)
                self.assertEqual(self.path.stat().st_size, 19 + (257*bits + 7)//8)
                y = load_packed(self.path, tuple(x.shape))
                self.assertEqual(y.unique().numel(), 2**bits)
                self.assertLessEqual((x-y).abs().max().item(), 4.3 / (2**bits - 1) / 2 + 1e-6)

    def test_constant_and_invalid(self):
        x = torch.full((1, 3, 2, 2), -0.25)
        save_packed(self.path, x, 2)
        self.assertTrue(torch.equal(x, load_packed(self.path, tuple(x.shape))))
        with self.assertRaises(ValueError):
            load_packed(self.path, (1, 2, 2, 2))
        raw = self.path.read_bytes()
        for invalid in (raw[:3], raw[:-1], raw + b"0", b"oops" + raw[4:]):
            self.path.write_bytes(invalid)
            with self.assertRaises(ValueError):
                load_packed(self.path, tuple(x.shape))
        with self.assertRaises(ValueError):
            save_packed(self.path, x, 3)

    def test_msb_first_and_decoder(self):
        save_packed(self.path, torch.arange(4).reshape(1, 1, 1, 4), 2)
        self.assertEqual(self.path.read_bytes()[HEADER.size:], bytes([0b00011011]))
        m = Autoencoder(4).eval()
        for bits in BITS:
            z, _ = encode(m, torch.rand(3, 32, 32), self.path, bits)
            y, _ = decode(m.decoder, 32, self.path)
            with torch.inference_mode():
                torch.testing.assert_close(y, m.decode(load_packed(self.path, tuple(z.shape)))[0])
