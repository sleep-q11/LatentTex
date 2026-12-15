import unittest

from scripts.hybrid import choices, decide, results
from scripts.report_allocation import aggregate, summary
from viewer.allocate import ROOT, read


class WallTests(unittest.TestCase):
    archive = ROOT/'research/2h/measurements'

    def test_threshold(self):
        self.assertEqual(decide('bcf',31.,30.),'adaptive')
        self.assertEqual(decide('qat4',31.001,30.),'qat4')
        with self.assertRaises(ValueError):
            decide('bcf',float('nan'),30.)

    def test_quality_from_raw(self):
        rows = aggregate(self.archive)
        self.assertEqual(len(rows),72)
        self.assertEqual(read(self.archive/'quality.csv'),[{k:str(v) for k,v in r.items()} for r in rows])
        for r,expected in zip(summary(rows),read(self.archive/'summary.csv'),strict=True):
            for key in ('delta','low','high','wins'):
                self.assertAlmostEqual(r[key],float(expected[key]))
        picks = choices(self.archive)
        self.assertEqual([r['selected'] for r in picks],
                         [r['selected'] for r in read(self.archive/'hybrid.csv')])
        for r,expected in zip(results(rows,picks),read(self.archive/'hybrid_stats.csv'),strict=True):
            for key in ('delta','low','high','wins','losses','bytes'):
                self.assertAlmostEqual(r[key],float(expected[key]))

    def test_wall_coverage(self):
        for folder,count in [('wall',6),('mixed',7)]:
            path = self.archive/folder
            checks = read(path/'validation.csv')
            self.assertEqual(len({(r['method'],r['tile']) for r in checks}),36*count)
            self.assertEqual(max(int(r['max_error']) for r in checks),0)
            timings = read(path/'gpu_raw.csv')
            self.assertEqual(len(timings),180)
            for r in timings:
                methods = r['order'].split()
                self.assertEqual(len(set(methods)),count)
                self.assertTrue(all(float(r[m])>0 for m in methods))
