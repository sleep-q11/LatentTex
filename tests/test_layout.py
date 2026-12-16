import unittest

from viewer.wall import layout


class LayoutTests(unittest.TestCase):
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
