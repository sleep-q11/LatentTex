import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from scripts.street_report import check_surfaces, summarize


class StreetTests(unittest.TestCase):
    def test_viewport_timing_requires_all_samples_and_counts_wall_time(self):
        meta = dict(trials=[dict(condition=k,round=i,seconds=float(i+1),gpu_ms=[2.0+i]*180)
                            for k in ('rain','wet','sweep','dry') for i in range(3)])
        summary, rows = summarize(meta)
        self.assertEqual(len(rows),2160)
        self.assertEqual(summary['results']['rain']['gpu_ms']['median'],3.)
        self.assertEqual(summary['results']['rain']['measured_fps'],90.)
        meta['trials'][1]['gpu_ms'].pop()
        with self.assertRaises(ValueError):
            summarize(meta)

    def test_independent_time_comparison(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            for i in range(1,5):
                for key,level in [('wet',20),('dry',60),('mid',33),('ends',40)]:
                    Image.new('RGB',(4,4),(level,level,10)).save(root/f'isolated{i}_{key}.png')
            results=check_surfaces(root)
            self.assertAlmostEqual(results['sand']['adaptive_endpoints_mae'],14/3,places=5)
            (root/'isolated3_mid.png').write_bytes((root/'isolated3_ends.png').read_bytes())
            with self.assertRaises(ValueError):
                check_surfaces(root)
