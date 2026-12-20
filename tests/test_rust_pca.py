import unittest

import numpy as np

from scripts.rust_pca import interpolate, maps, pca, quantize, synthesize


class RustPCA(unittest.TestCase):
    def test_temporal_order_and_random_access(self):
        rng = np.random.default_rng(3)
        video = rng.integers(0, 256, size=(10, 8, 18), dtype=np.uint8)
        mean, basis, scores, cumulative = pca(video, 18)
        meta = dict(frames=[0, 2, 10], mean=mean, basis=basis)
        self.assertAlmostEqual(float(cumulative[-1]), 1)
        np.testing.assert_allclose(synthesize(scores, meta, 10), video[:, :, 12:], atol=.001)
        mid = .75 * video[:, :, 6:12] + .25 * video[:, :, 12:]
        np.testing.assert_allclose(synthesize(scores, meta, 4), mid, atol=.001)
        with self.assertRaises(ValueError):
            interpolate(meta['frames'], video, -1)

    def test_constant_channels_and_scaling(self):
        scores = np.array([[[-2., 0.], [1., 0.], [5., 0.]]], dtype='f4')
        q, lo, step = quantize(scores)
        self.assertTrue(np.all(np.abs(q*step+lo-scores) <= step*.501))
        self.assertEqual(q.dtype, np.uint8)
        colors, xy, arm = maps(np.array([[[-2., 0., 280., 10., 14., 32.]]]))
        self.assertEqual(colors.tolist(), [[[0, 0, 255]]])
        self.assertEqual(xy.tolist(), [[[10, 14]]])
        self.assertEqual(arm.tolist(), [[[255, 32, 255]]])
