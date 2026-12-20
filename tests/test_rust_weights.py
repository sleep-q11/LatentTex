import unittest

import numpy as np

from scripts.eval_rust_weights import TIMES, change_mse
from scripts.rust_demo import coefficients, shader_sources
from scripts.rust_pca import FRAMES, MID, interpolate, synthesize
from scripts.rust_timing import compare, crossing
from scripts.rust_weights import normalize, scales


class DynamicMaterial(unittest.TestCase):
    def test_disjoint_times(self):
        self.assertFalse(set(TIMES).intersection(FRAMES + MID))
        for a, b in zip(FRAMES, FRAMES[1:]):
            self.assertEqual(sum(a<t<b for t in TIMES), 2)

    def test_probe_is_per_view_and_per_time(self):
        samples = [dict(full=[1,10], isolated=[[.25,5],[.75,5]]),
                   dict(full=[4,2], isolated=[[2,1.5],[2,.5]])]
        share, cost = scales(samples, [2,4])
        np.testing.assert_allclose(share, [.5,.5])
        np.testing.assert_allclose(cost, [.25,.125])
        for arr in [[0,0], [1e-8,10.,0.]]:
            w = normalize(arr)
            self.assertTrue((w>0).all())
            self.assertAlmostEqual(w.mean(), 1.)

    def test_interpolated_webgl_table(self):
        rng = np.random.default_rng(7)
        meta = dict(frames=[0,5,33], mean=rng.random(18)*255, basis=rng.normal(size=(8,18)),
                    lo=rng.normal(size=8)*100, step=rng.random(8))
        q = rng.integers(0,256,size=(3,5,8),dtype=np.uint8)
        for t in [0,1,5,6.75,33]:
            w = interpolate(meta['frames'], coefficients(meta), t)
            expected = synthesize(q*meta['step']+meta['lo'], meta, t)
            np.testing.assert_allclose(q@w[:,:8].T + 255*w[:,8], expected, atol=.0002)
        for shader in shader_sources():
            self.assertTrue(shader.startswith('#version 300 es\n'))

    def test_timing_and_missing_events(self):
        frames = [0,5,15,17]
        samples = np.array([[0,10,0,0],[4,2,0,0],[8,0,0,8],[5,10,0,0]],dtype='u1')
        ref = crossing(frames,samples,6)
        np.testing.assert_allclose(ref,[10,0,np.nan,12.5],equal_nan=True)
        s = compare(ref,np.array([7,0,8,np.nan]))
        self.assertEqual((s['matches'],s['missed'],s['extra']), (2,1,1))
        self.assertEqual(s['mae'],1.5)
        self.assertEqual(s['bias'],-1.5)

    def test_constant_display_error_cancels(self):
        mask = np.array([[True,False]])
        a = np.array([[[8,8,8],[12,1,2]]],dtype='i2')
        self.assertEqual(change_mse(a,a,mask),0)
        self.assertEqual(change_mse(a,-a,mask),256)
