import unittest
import numpy as np

from viewer.render import fuse, vector_weights
from viewer.profile import summary, SIZES


class DecoderTests(unittest.TestCase):
    def test_layout_and_fusion(self):
        rng = np.random.default_rng(42)
        w = rng.normal(size=297).astype('f4')
        scales = rng.uniform(.1,.2,6)
        lows = rng.normal(size=6)
        x = rng.uniform(0,15,(32,6))
        hidden = (x*scales+lows) @ w[:108].reshape(18,6).T + w[108:126]
        expected = np.maximum(hidden,0) @ w[126:288].reshape(9,18).T + w[288:]
        v = vector_weights(fuse(w,lows,scales))
        self.assertEqual(w.nbytes,v.nbytes)
        rows = np.column_stack((v[:256].reshape(16,16),v[256:288].reshape(16,2)))
        y = np.maximum(x @ rows[:6]+rows[6],0) @ rows[7:].T + v[288:]
        np.testing.assert_allclose(expected,y,atol=3e-6,rtol=1e-6)

    def test_time_deltas_paired_before_reduction(self):
        rows = [dict(width=w,bc512=a,fast=b) for w,_ in SIZES
                for a,b in [(1,9),(3,4),(10,11)]]
        result = summary(rows,['fast'])
        self.assertTrue(all(r['delta_bc']==1 and r['p50']==9 for r in result))
