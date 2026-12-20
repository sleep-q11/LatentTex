from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import torch

from models.material import Material, sample
from scripts.ablate_material import ParallelFits, shifted
from scripts.report_ablation import paired
from src.material import export, restore, MODES


class AblationTests(unittest.TestCase):
    def test_alignment_effect(self):
        rows = []
        for mode, change in (("joint", 3), ("normal2", 1), ("independent", 3)):
            for shift in ("aligned", "normal"):
                err = 1 if shift == "aligned" else 1 + change
                rows.append(dict(material="sample", seed=1, bits=8, mode=mode, shift=shift,
                                 loss=err, uv_loss=err, angle_deg=err, color_db=35-err,
                                 ao_mae=err, rough_mae=err, metal_mae=err))
        effects = {r["baseline"]:r for r in paired(rows)}
        self.assertEqual(effects["normal2"]["loss"], 2)
        self.assertEqual(effects["normal2"]["color_db"], 2)
        self.assertEqual(effects["independent"]["loss"], 0)

    def test_roll_preserves_vectors(self):
        x = torch.rand(1, 9, 16, 16)
        uv = torch.rand(20, 2)
        for key, region in [("normal", slice(3, 6)), ("arm", slice(6, 9))]:
            y = shifted(x, key, dict(size=16, grid=8, shifts={key: (2, 3)}))
            torch.testing.assert_close(sample(y, uv)[:, region],
                                       sample(x, uv - torch.tensor([6/16, 4/16]))[:, region])
            self.assertTrue(torch.equal(x[:, :3], y[:, :3]))
            self.assertTrue(torch.equal(x[:, region], torch.roll(y[:, region], (-4, -6), (-2, -1))))

    def test_separate_gradients(self):
        for mode in MODES:
            base = Material(mode, 8)
            batch = ParallelFits(base, 2)
            uv = torch.rand(2, 24, 2)
            y = batch(uv)
            torch.testing.assert_close(y[0], base(uv[0]))
            y[0].sum().backward()
            base(uv[0]).sum().backward()
            for p, q in zip(batch.parameters(), base.parameters()):
                self.assertEqual(p.grad[1].count_nonzero().item(), 0)
                torch.testing.assert_close(p.grad[0].reshape_as(q), q.grad)
            torch.testing.assert_close(batch.unpack(base, 1)(uv[1]), y[1])

    def test_layouts(self):
        for mode in MODES:
            model = Material(mode, 8)
            with TemporaryDirectory() as tmp:
                path = Path(tmp)
                export(model, path, 16, 6)
                restored, size = restore(path, "cpu")
                self.assertEqual(restored.mode, mode)
                self.assertEqual(size, 16)
                self.assertEqual(restored.grid.shape, model.grid.shape)
                if sum(model.splits) == 6:
                    self.assertEqual((path / "decoder.bin").stat().st_size, 1197)
                if mode == "normal2":
                    model(torch.rand(12, 2))[:, 3:6].sum().backward()
                    self.assertFalse(model.grid.grad[:, [0,3,4,5]].any())
