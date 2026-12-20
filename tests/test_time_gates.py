import unittest

import numpy as np

from scripts.time_gates import choose, fit_table, predictor


class ResponseTests(unittest.TestCase):
    def test_removing_static_component(self):
        rng = np.random.default_rng(18)
        z = rng.normal(size=(320, 8))
        x = rng.integers(0, 120, (320, 5, 6))
        static = rng.integers(0, 60, (320, 1, 6))
        np.testing.assert_array_equal(choose(z, x, 'motion'), choose(z, x+static, 'motion'))

    def test_constant_codes_and_parameters(self):
        q = np.full((4, 4, 8), 10, dtype='u1')
        x = np.full((3, 4, 4, 6), 80, dtype='u1')
        for variant in ['linear', 'fixed', 'motion', 'absolute']:
            meta = dict(frames=[3, 8, 22], **fit_table(q, x, variant))
            f = predictor(q, meta)
            np.testing.assert_allclose(f(5), x[0])
            with self.assertRaises(ValueError):
                f(1)

    def test_local_non_linear_response_and_irregular_knots(self):
        # Two halves have opposite sensitivity to the same elapsed time.
        q = np.zeros((16, 16, 8), dtype='u1')
        q[:, :, 0] = np.arange(256).reshape(16, 16)
        base = np.full((16, 16, 6), 64, 'u1')
        h = np.maximum(q[:, :, :1].astype(int)-128, 0).astype('u1')
        x = np.stack((base, base+h, base))
        err = {}
        for variant in ('linear','motion'):
            meta = fit_table(q, x, variant)
            self.assertEqual(meta['table'].dtype, np.float16)
            f = predictor(q, dict(frames=[0, 4, 19], **meta))
            err[variant] = np.mean((f(4)-x[1])**2)
            np.testing.assert_allclose(f(7), .8*f(4)+.2*f(19), atol=3e-5)
        self.assertLess(err['motion'], err['linear']/100)
