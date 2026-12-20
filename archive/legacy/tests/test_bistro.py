import json
from pathlib import Path
import unittest

import numpy as np

from scripts.bistro_fit import PANEL, convert
from scripts.report_budget import summarize
from scripts.report_street import stats
from src.bistro import transform
from viewer.bistro import Camera
from viewer.street import CAMERAS, camera
from viewer.bench_street import metrics


class BistroTests(unittest.TestCase):
    def test_transform(self):
        node = dict(translation=[2,0,0],scale=[3,1,2],rotation=[0,0,2**-.5,2**-.5])
        np.testing.assert_allclose(transform(node)@[1,0,0,1],[2,3,0,1],atol=1e-6)

    def test_conversion(self):
        diffuse = np.array([[.3,.3,.3],[0,0,0]])
        spec = np.array([[.04,.04,.04],[.8,.8,.8]])
        base,metal = convert(diffuse,spec)
        self.assertTrue(np.isfinite(base).all())
        np.testing.assert_allclose(metal,[0,1],atol=1e-6)

    def test_poses(self):
        c = Camera()
        for i,(eye,target) in enumerate(CAMERAS):
            c.reset(i)
            a,b = c.pose()
            np.testing.assert_allclose(camera(a,b,1.7),camera(eye,target,1.7),atol=1e-6)
        c.move(400,900,1,1,0,1)
        self.assertAlmostEqual(np.linalg.norm(c.pos-eye),1)
        self.assertTrue(np.isfinite(camera(*c.pose(),1.7)).all())

    def test_visible_only(self):
        a = np.zeros((2,2,4),'u1')
        a[0,0,3] = PANEL[0]+1
        b = a.copy()
        b[0,0,:3] = 255
        res = metrics(a,b,[PANEL[0]+1])
        self.assertEqual((res['pixels'],res['neural'],res['different_id']),(1,1,0))
        self.assertAlmostEqual(res['full'],6.0206,places=4)
        self.assertAlmostEqual(res['visible'],0)

    def test_frozen_bistro(self):
        folder = Path(__file__).resolve().parents[1]/'research/2l/measurements'
        panel = json.loads((folder/'sources.json').read_text())['materials']
        self.assertEqual(len({m['source'] for m in panel.values()}),36)
        summary,details,pairs = summarize(folder)
        self.assertEqual((len(summary),len(details)),(13,468))
        pair, = [r for r in pairs if r['label']=='mix_2048']
        self.assertAlmostEqual(pair['delta'],.593356924)
        rows,means = stats(folder)
        self.assertEqual(len(rows),18)
        self.assertAlmostEqual(means[1]['full']-means[0]['full'],1.515534599)
        self.assertEqual(sum(int(r['different_id']) for r in rows if r['label']=='mix_2048'),4)
