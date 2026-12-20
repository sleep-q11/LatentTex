import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import json

import numpy as np

from scripts.rust_demo import coefficients
from scripts.rust_pca import interpolate, synthesize, write_surface
from src.ntc import rgb
from scripts.weather_fit import adaptive, read_source, split


class WeatherTests(unittest.TestCase):
    def test_even_and_odd_capture_counts(self):
        for length in (11,14,17,32):
            times = [i*i for i in range(length)]
            pool, test, five = split(times)
            self.assertEqual(len(set(five)),5)
            self.assertEqual((five[0],five[-1]),(0,times[-1]))
            self.assertFalse(set(test) & set(pool))
            self.assertEqual(sorted(test+pool),times)
            self.assertTrue(set(five)<=set(pool))

    def test_selects_a_short_transition(self):
        values = [0,1,2,66,68,70,72,74,76]
        pool = {t:np.full((2,2,6),v,'u1') for t,v in enumerate(values)}
        self.assertEqual(adaptive(pool,4),[0,2,3,8])

    def test_fixed_staf_conversion(self):
        with TemporaryDirectory() as d:
            path = Path(d)
            (path/'info.json').write_text(json.dumps(dict(model='TS',times=[0],size=2)))
            a = np.broadcast_to([0.,1.,.25,1.,1024.], (1,2,2,5)).copy()
            a[0,1,0,3:]=[-.1,-2]
            np.save(path/'linear.npy', a)
            info,x = read_source(path)
            self.assertEqual(x[0,0,0].tolist(), [0,255,137,128,255,0])
            self.assertEqual(x[0,1,0,3:].tolist(), [0,0,0])
            self.assertEqual(info['out_of_range']['Ks'], .25)
            write_surface(x[0],'TS-v1',path)
            with np.load(path/'reflectance.npz') as maps:
                np.testing.assert_allclose(maps['Kd'][0,0],[0,1,.25],atol=.003)
                self.assertAlmostEqual(float(maps['Ks'][0,0]),1,delta=.01)
                self.assertAlmostEqual(float(maps['Sigma'][0,0]),1024,delta=.001)

    def test_sand_uses_nonmetal_arm(self):
        with TemporaryDirectory() as d:
            for profile,metal in [('ggx-v1',0),('rust',255)]:
                out=Path(d)/profile
                out.mkdir()
                write_surface(np.full((4,4,6),128,'f4'),profile,out)
                self.assertEqual(rgb(out/'arm.png')[0,0].tolist(), [255,128,metal])

    def test_local_state_equals_independent_queries(self):
        rng = np.random.default_rng(4)
        frames = [0,191,546,8116,41170]
        meta = dict(frames=frames, mean=rng.normal(size=30), basis=rng.normal(size=(8,30)),
                    lo=rng.normal(size=8), step=rng.random(8))
        q = rng.integers(0,256,size=(2,2,8))
        table = coefficients(meta)
        for (y,x),t in np.ndenumerate([[0,111],[8000,41170]]):
            w = interpolate(frames,table,t)
            local = q[y,x] @ w[:,:8].T + 255*w[:,8]
            global_map = synthesize(q*meta['step']+meta['lo'],meta,t)
            np.testing.assert_allclose(local,global_map[y,x],atol=.0002)
