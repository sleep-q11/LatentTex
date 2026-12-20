import unittest

import numpy as np

from scripts.report_views import paired, records, summarize
from scripts.views_data import STUDY
from src.view_metrics import mask_for, quality
from src.view_policy import CANDIDATES, choose, policies
from viewer.allocate import read
from viewer.views import VIEWS


class ViewTests(unittest.TestCase):
    def test_archived_results(self):
        folder = STUDY/'measurements'
        rows,ranks = records(folder)
        self.assertEqual(len(ranks),36)
        self.assertEqual(len(read(folder/'test/views.csv')),1008)
        for values,filename in [(summarize(rows),'summary.csv'),(paired(rows),'paired.csv')]:
            expected = read(folder/filename)
            for row,ref in zip(values,expected,strict=True):
                for key,value in row.items():
                    if isinstance(value,str):
                        self.assertEqual(value,ref[key])
                    else:
                        self.assertAlmostEqual(value,float(ref[key]),places=8)

    def test_bc_readback_and_deployment(self):
        folder = STUDY/'measurements'
        previews = {r['material']:float(r['mse']) for r in read(folder/'preview/views.csv')
                    if r['method']=='adaptive' and r['index']=='0'}
        self.assertEqual(len(previews),12)
        for r in read(folder/'picks.csv'):
            self.assertGreater(float(r['mse']),0.)
            self.assertAlmostEqual(previews[r['material']],float(r['mse']),places=9)
        checks = read(folder/'deployment/check.csv')
        self.assertEqual(len({(r['policy'],r['slot']) for r in checks}),252)
        self.assertEqual(max(int(r['max_error']) for r in checks),0)
        self.assertEqual(len(read(folder/'deployment/gpu.csv')),60)

    def test_conditions(self):
        self.assertEqual([len(VIEWS[k]) for k in ('preview','test')],[8,12])
        self.assertEqual(len({tuple(row) for views in VIEWS.values() for row in views}),20)
        self.assertTrue({'wave','tilt'}.isdisjoint(v[0] for v in VIEWS['preview']))
        self.assertTrue(all(mask_for(v,256).any() for v in VIEWS['test']))

    def test_quality(self):
        a = np.zeros((64,64,3),np.uint8)
        mask = mask_for(('sphere',0,.8),64)
        b = a.copy()
        b[~mask] = 255
        self.assertEqual(quality(a,b,mask,perceptual=False)['mse'],0)
        s = quality(a,a,mask)
        self.assertAlmostEqual(s['ssim'],1.,places=5)
        self.assertLess(s['flip'],1e-4)
        s = quality(a,255-a,mask)
        self.assertLess(s['ssim'],.01)
        self.assertGreater(s['flip'],.1)
        self.assertEqual(s['psnr'],0.)

    def test_selection(self):
        scores = dict(adaptive=30.,qat4=31.,bcf=31.)
        self.assertEqual(choose(scores),'qat4')
        self.assertEqual(choose(scores,1.),'adaptive')
        preview = [dict(split='preview',method=m,seed=42,index=i,psnr=scores[m])
                   for m in CANDIDATES for i in range(8)]
        attr = [dict(seed=42,method=m,loss=.1) for m in CANDIDATES]
        self.assertEqual(policies(preview,attr)['view8'],'qat4')
        with self.assertRaises(ValueError):
            policies(preview[1:],attr)
        preview[0]['split']='test'
        with self.assertRaises(ValueError):
            policies(preview,attr)
