import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.allocation import CAP, FLOOR, candidates, select, widths, save_selected
from src.bcn import MAPS
from viewer.render import Renderer


class AllocationTests(unittest.TestCase):
    def test_search(self):
        combos = candidates()
        self.assertEqual(len(set(combos)),301)
        self.assertIn((128,)*3,combos)
        for w in combos:
            self.assertTrue(FLOOR<=sum(t*t for t in w)<=CAP)
            self.assertTrue(all(t%4==0 for t in w))

    def test_select_and_save(self):
        rows = [dict(color=a,xy=b,arm=c,bytes=a*a+b*b+c*c,mse=1.)
                for a,b,c in candidates()]
        target = max(rows,key=lambda r:r['bytes'])
        target['mse'] = .1
        self.assertEqual(select(rows,CAP),target)
        self.assertEqual(select(rows,49588)['bytes'],FLOOR)
        with self.assertRaises(ValueError):
            select(rows,FLOOR-1)
        cache = {(w,k):bytes(w*w) for w,k in zip(widths(target),MAPS)}
        with TemporaryDirectory() as d:
            folder = Path(d)/'package'
            save_selected(cache,target,folder)
            self.assertEqual(sum(p.stat().st_size for p in folder.iterdir()),target['bytes'])
            with self.assertRaises(FileExistsError):
                save_selected(cache,target,folder)

    def test_invalid_upload(self):
        with self.assertRaises(ValueError):
            Renderer.upload_bc(None,[bytes(25)]*3,[5]*3)
        with self.assertRaises(ValueError):
            Renderer.upload_bc(None,[bytes(16)]*3,[4,4,8])
