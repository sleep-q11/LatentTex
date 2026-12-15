import tempfile
import unittest
from pathlib import Path

import torch
from models.material import Material, sample, unit
from src.material import centers, export, metrics, objective, restore


class MaterialTests(unittest.TestCase):
    def test_uv(self):
        t = torch.arange(4.).reshape(1, 1, 2, 2)
        uv = centers(2, "cpu")
        torch.testing.assert_close(sample(t, uv).flatten(), t.flatten())
        torch.testing.assert_close(sample(t, uv+1), sample(t, uv))
        self.assertAlmostEqual(sample(t, torch.tensor([[0., 0.]])).item(), 1.5)

    def test_normals(self):
        x = torch.zeros(2, 9)
        x[:, 3:6] = unit(x[:, 3:6])
        self.assertAlmostEqual(metrics(x, x)["angle_deg"], 0)
        y = x.clone()
        y[:, 3:6] = torch.tensor([0., 1., 0.])
        self.assertAlmostEqual(metrics(x, y)["angle_deg"], 90.)
        self.assertAlmostEqual(objective(x, y).item(), 0.2)

    def test_budget_and_restore(self):
        for mode in ("joint", "independent"):
            model = Material(mode, 8)
            self.assertEqual(sum(p.numel() for p in model.heads.parameters()), 297)
            uv = torch.rand(100, 2)
            output = model(uv)
            torch.testing.assert_close(output[:, 3:6].norm(dim=1), torch.ones(100))
            output[:, :3].sum().backward()
            if mode == "independent":
                self.assertEqual(model.grid.grad[:, 2:].count_nonzero().item(), 0)
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                export(model, folder, 16, 4)
                self.assertEqual(sum(p.stat().st_size for p in folder.iterdir()), 1197 + 6*(19+32))
                restored, size = restore(folder, "cpu")
                self.assertEqual(size, 16)
                with torch.no_grad():
                    model.grid.copy_(restored.grid)
                torch.testing.assert_close(restored(uv), model(uv))
