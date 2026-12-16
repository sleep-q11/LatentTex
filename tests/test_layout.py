import unittest
from pathlib import Path

from src.allocation import select_for_memory
from scripts.report_layout import aggregate, choice_stats
from viewer.wall import layout


class LayoutTests(unittest.TestCase):
    def test_memory_budget(self):
        best = dict(color=128,xy=128,arm=128,bytes=49152,mse=.01)
        alt = dict(color=192,xy=112,arm=32,bytes=50432,mse=.0105)
        costs = {('bc7',128):4,('bc5',128):4,('bc7',192):6,('bc5',112):3,('bc7',32):1}
        options = [alt,best,dict(alt,bytes=50464,mse=.009)]
        self.assertEqual(select_for_memory(options,costs),(best,alt,12,10))
        self.assertEqual(select_for_memory(options,costs,.20)[1],best)
        with self.assertRaises(ValueError):
            select_for_memory(options,costs,-1)

    def test_archived_run(self):
        folder = Path(__file__).resolve().parents[1]/'research/2j/measurements'
        mem,gpu = aggregate(folder)
        stats,picks = choice_stats(folder,mem)
        self.assertEqual((len(mem),len(gpu),len(picks)),(8,24,36))
        self.assertEqual(stats['changed'],23)
        self.assertAlmostEqual(stats['savings'],.078175896)
        self.assertEqual(stats['plane_over']+stats['sphere_over'],53)

    def test_interleaved_and_repeated(self):
        images = [(0x8E8C,8,bytes(64)),(0x8DBD,8,bytes(64)),(0x8E8C,4,bytes(16)),
                  (0x8E8C,8,bytes(64)),(0x83F0,8,bytes(32))]
        for layered in (True,False):
            buckets,slots = layout(images,layered,32)
            self.assertEqual(len(buckets),4 if layered else 5)
            self.assertEqual(slots[3],(0,1) if layered else (3,0))
            for (fmt,w,payload),(idx,z) in zip(images,slots):
                typ,side,parts = buckets[idx]
                self.assertEqual((typ,side,parts[z]),(fmt,w,payload))

    def test_layer_limit_preserves_triplets(self):
        images = [(0,4,bytes([i])*48) for i in range(5)]
        b,s = layout(images,True,7)
        self.assertEqual(s,[(0,0),(0,3),(1,0),(1,3),(2,0)])
        self.assertEqual([len(parts) for _,_,parts in b],[2,2,1])
        with self.assertRaises(ValueError):
            layout(images,True,2)

    def test_reject_bad_data(self):
        for item in [(0x8E8C,5,bytes(25)),(0x83F0,8,bytes(64)),(0,4,bytes(16))]:
            with self.assertRaises(ValueError):
                layout([item],True,100)
