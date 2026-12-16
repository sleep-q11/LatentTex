"""2N offline regression checks, without NVIDIA binaries or assets."""
from itertools import product
from pathlib import Path
import tempfile
import unittest

import numpy as np

from scripts.ntc_fit import prepare, weights
from scripts.report_ntc import load, read, report, PANELS
from src.ntc_select import solve


class SelectionTests(unittest.TestCase):
    def test_against_exhaustive_search(self):
        rows = [{'a': (2, 3), 'b': (6, 8)}, {'a': (1, 2), 'b': (3, 4)},
                {'a': (1, 1), 'b': (4, 5)}]
        pairs = [tuple(map(sum, zip(*(r[k] for r, k in zip(rows, path)))))
                 for path in product('ab', repeat=3)]
        for cap in range(4, 14):
            cost, picks = solve(rows, 'ab', cap)
            score = sum(r[k][1] for r, k in zip(rows, picks))
            self.assertEqual((score, -cost), max((v, -c) for c, v in pairs if c <= cap))
            self.assertEqual(solve(rows, 'ab', cap, 6)[0], 4)

    def test_ties_and_infeasible(self):
        rows = [{'a': (2, 3), 'b': (2, 3)}]
        self.assertEqual(solve(rows, 'ab', 3), (2, ('a',)))
        with self.assertRaises(ValueError):
            solve(rows, 'ab', 1)
        with self.assertRaises(ValueError):
            solve(rows, 'ab', 3, 4)
        with self.assertRaises(ValueError):
            solve([{'a': (1, float('nan'))}], 'a', 3)

    def test_weights_and_manifest(self):
        maps = [np.full((10, 10, 3), k, dtype=np.uint8) for k in (255, 128, 0)]
        w = weights(maps)
        self.assertEqual(len(w), 8)
        self.assertTrue(np.isfinite(w).all() and min(w) > 0)
        self.assertAlmostEqual(np.mean(w), 1., places=5)
        maps[1][:, :, 2] = 255
        self.assertEqual(weights(maps), w)
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'case'
            prepare('case', path, maps)
            normal = load(path/'weighted.json')['textures'][1]
            self.assertEqual(normal['channelSwizzle'], 'RG')
            self.assertEqual(normal['lossFunctionScale'], w[3:5]+[1.])
            self.assertNotIn('lossFunctionScale', load(path/'plain.json')['textures'][1])


class ArchivedResults(unittest.TestCase):
    root = Path(__file__).resolve().parents[1]/'research/2n/measurements'

    def test_frozen_choices_and_measurements(self):
        result = report(self.root)
        seen = set(load(self.root/'dev/freeze.json')['sources'])
        self.assertEqual(len(seen), 6)
        for group in PANELS:
            frozen = load(self.root/group/'freeze.json')
            self.assertTrue(seen.isdisjoint(frozen['sources']))
            seen.update(frozen['sources'])
            for plan in frozen['plans'].values():
                self.assertLessEqual(plan['bytes'], frozen['cap'])
        self.assertEqual(len(seen), 24)
        s = result['summary']
        self.assertEqual(s['sensitivity'], s['combined'])
        self.assertEqual(s['stock']['bytes'], s['combined']['bytes'])
        self.assertEqual(s['combined']['bytes'], 30292648)
        self.assertEqual(s['combined']['delta']['psnr'][3:], [18, 0])
        self.assertEqual(s['combined']['delta']['flip'][3:], [2, 16])
        self.assertEqual(sum(a['psnr'] > b['psnr'] for d in result['data']
                             for a, b in zip(d['stats']['weighted']['views'],
                                             d['stats']['mid']['views'])), 71)
        self.assertEqual(len(read(self.root/'timing.csv')), 54)
        self.assertEqual(set(result['long']), {min(load(self.root/g/'freeze.json')['sources'])
                                               for g in PANELS})
        for row in result['long'].values():
            self.assertGreater(row['weighted']['psnr'], row['mid']['psnr'])
            self.assertLess(row['weighted']['flip'], row['mid']['flip'])
