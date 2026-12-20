import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch

from scripts.fit_qat import train
from src.material import restore
from src.prefit import FEATURES, describe, fit, predict


class SelectionTests(unittest.TestCase):
    def test_rank_and_flat(self):
        x = torch.zeros(1,9,256,256)
        self.assertTrue(np.all(describe(x)==0))
        x[0,0,:,::2] = 1
        x[0,3,::2,:] = 1
        self.assertAlmostEqual(describe(x)[-1],0)
        x[0,6,::2,::2] = 1
        self.assertGreater(describe(x)[-1],0)
        with self.assertRaises(ValueError):
            describe(x[:,:3])

    def test_constant_features_tie_and_direction(self):
        x = np.zeros((3,len(FEATURES)))
        x[:,0] = [-1,0,1]
        model = fit(x,[-2,0,2])
        self.assertEqual([predict(model,row)[1] for row in x],['qat4','qat4','bcf'])
        with self.assertRaises(ValueError):
            predict(model, np.full(len(FEATURES), np.nan))

    def test_single_fit_no_control(self):
        cfg = dict(materials=['test'],size=16,grid=8,samples=32,grid_lr=.04,head_lr=.01,
                   final_lr_factor=.05,steps=4,warmup=2)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            dev = torch.device('cpu')
            train(cfg,[torch.rand(1,9,16,16)],42,root,dev,paired=False)
            mat = root/'42/test'
            self.assertEqual([d.name for d in mat.iterdir()],['qat4'])
            restore(mat/'qat4',dev)
