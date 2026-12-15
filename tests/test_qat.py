import tempfile
import unittest
from pathlib import Path

import numpy as np
import torch

from scripts.fit_qat import ste4
from src import bcn
from src.material import export, restore
from models.material import Material
from viewer.render import pack


class QuantizationTests(unittest.TestCase):
    def test_export_ste_and_gradient(self):
        model = Material('joint', 8)
        with torch.no_grad():
            model.grid[0, 0].fill_(-1)
        forward = ste4(model.grid)
        forward.sum().backward()
        torch.testing.assert_close(model.grid.grad, torch.ones_like(model.grid))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            export(model, path, 16, 4)
            net, _ = restore(path, 'cpu')
            torch.testing.assert_close(net.grid, forward)
            self.assertTrue(all(len(x.unique())<=16 for x in forward[0]))

    def test_shader_packing(self):
        model = Material('joint', 9)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            for depth in (4,8):
                export(model, path, 18, depth)
                _, bits, data, weights, low, step = pack(path)
                self.assertEqual(bits,depth)
                self.assertEqual(weights.size,297)
                self.assertEqual(data.nbytes,9*9*6*bits//8)
                if depth==4:
                    data = np.stack((data & 15,data >> 4),1).reshape(6,9,9)
                grid = np.array(low)[:,None,None]+np.array(step)[:,None,None]*data
                net, _ = restore(path,'cpu')
                np.testing.assert_allclose(grid,net.grid.detach().numpy()[0],atol=1e-6)

    def test_bc_channels_and_blocks(self):
        x = torch.tensor([.23,.47,.86,.36,-.48,.80,.82,.51,.11])
        tex = x[None,:,None,None].expand(1,9,16,16)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            bcn.encode(tex,16,path)
            self.assertEqual(sum(p.stat().st_size for p in path.iterdir()),3*16**2)
            torch.testing.assert_close(bcn.decode(path,16),tex,rtol=0,atol=.012)
