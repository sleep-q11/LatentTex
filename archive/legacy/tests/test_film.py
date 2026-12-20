import json
from pathlib import Path
import unittest

import numpy as np

from scripts.film_report import read
from viewer.bench_film import PAIR, PLANS, extremes
from viewer.bistro import Camera
from viewer.film import SHOTS
from viewer.street import camera

RAW = Path(__file__).resolve().parents[1]/'research/2l_film/measurements'


class FilmTests(unittest.TestCase):
    def test_film_camera_replay(self):
        c = Camera(SHOTS)
        for i,shot in enumerate(SHOTS):
            c.reset(i)
            np.testing.assert_allclose(camera(*c.pose(),16/9,55),camera(*shot,16/9,55),atol=1e-6)

    def test_tile_centers_and_sign(self):
        delta = np.array([[0.,-3.,2.],[7.,0.,1.]])
        self.assertEqual(extremes(delta.repeat(4,0).repeat(4,1),4),[[2,6,7.],[6,2,-3.]])

    def test_paired_data(self):
        scores = read(RAW/'scores.csv')
        times = read(RAW/'gpu.csv')
        audit = read(RAW/'audit.csv')
        self.assertEqual(len(scores),54)
        self.assertEqual(len(times),90)
        for t in times:
            self.assertCountEqual(t['order'].split(),['original',*PLANS])
        for i in range(6):
            v = {r['label']:r for r in scores if int(r['view'])==i}
            self.assertCountEqual(v,PLANS)
            a = [r for r in audit if int(r['view'])==i]
            self.assertEqual(int(a[0]['pixels']),int(v[PAIR[1]]['neural']))
            for label,field in zip(PAIR,('bc_mse','mix_mse')):
                n = int(v[label]['pixels'])
                self.assertEqual(n,sum(int(r['pixels']) for r in a))
                mse = sum(int(r['pixels'])*float(r[field]) for r in a)/n
                self.assertAlmostEqual(float(v[label]['visible']),10*np.log10(255**2/mse),places=5)
            for k,r in v.items():
                self.assertLessEqual(int(r['different_id']),1920*1080*.0001)
                self.assertEqual(float(r['ms']),np.median([float(t[k]) for t in times if int(t['view'])==i]))

    def test_memory_accounting(self):
        run = json.loads((RAW/'run.json').read_text())
        history = read(RAW.parents[1]/'2l/measurements/memory.csv')
        for plan in run['plans']:
            for t,key in enumerate(('actual','repeat')):
                usage = {int(r['copies']):int(r['usage']) for r in history
                         if r['method']==plan['name'] and int(r['pass_id'])==t}
                self.assertEqual((usage[33]-usage[1])/32/1024,float(plan[key]))
        self.assertEqual(len(read(RAW/'resident.csv')),4)
