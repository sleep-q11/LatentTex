import unittest

import numpy as np

from scripts.local_time import fit_peaks, pack, phase_map, tent, trajectory, unpack


class PeakTests(unittest.TestCase):
    def test_packed_partial_edges(self):
        grid = np.array([[1, 7, 15], [5, 14, 1], [1, 2, 3]])
        payload = pack(grid, 16)
        self.assertEqual(len(payload), 6)
        shape = (33, 41, 6)
        codes, block = unpack(payload, shape)
        np.testing.assert_array_equal(codes, grid)
        self.assertEqual(block, 16)
        self.assertEqual(phase_map(payload, shape)[32, 40, 0], 3/16)
        with self.assertRaises(ValueError):
            unpack(payload[:-1], shape)
        with self.assertRaises(ValueError):
            pack([0], 0)

    def test_opposite_changes_and_irregular_spacing(self):
        times = [9, 11, 13, 17, 21, 22, 25]
        phase = np.broadcast_to(np.array([.25, .25, .75])[None, :, None], (2, 3, 1))
        def frame(t):
            u = (t-9)/16
            return 96 + u*16 + tent(u, phase)*np.array([-60, 36])
        data = np.stack([frame(t) for t in times]).astype('u1')
        fits = list(fit_peaks(times, data, block=2))
        _, planes, payload = fits[-1]
        np.testing.assert_array_equal(unpack(payload, data.shape[1:])[0], [[4, 12]])
        fn = trajectory(planes, [9, 25], payload)
        for t in (9, 10.5, 19, 25):
            np.testing.assert_allclose(fn(t), frame(t), atol=1e-4)
        with self.assertRaises(ValueError):
            fn(26)

    def test_projection_never_increases_training_cost(self):
        rng = np.random.default_rng(7)
        data = rng.integers(0, 256, (6, 5, 7, 6), dtype='u1')
        times = [0, 10, 50, 60, 90, 110]
        costs = []
        for _, planes, payload in fit_peaks(times, data, block=3):
            fn = trajectory(planes, [0, 110], payload)
            costs.append(sum(np.sum((fn(t)-x)**2) for t,x in zip(times, data)))
        self.assertGreaterEqual(costs[0], costs[1])
        self.assertGreaterEqual(costs[1], costs[2])
