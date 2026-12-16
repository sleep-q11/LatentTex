import json
from pathlib import Path
import unittest

import numpy as np
import torch

from models.material import sample as reference
from scripts.fit_native import pad,quant,sample
from scripts.native4k import SLOTS,decode,encode,sizes
from scripts.report_native import summary
from scripts.film_report import read
from viewer.native import LABELS,files

RAW = Path(__file__).resolve().parents[1]/'research/2m/measurements'


class NativeTests(unittest.TestCase):
    def test_tail_blocks(self):
        for n in sizes(8):
            for pixel in ([32,147,75],[9,218]):
                a = np.broadcast_to(np.uint8(pixel),(n,n,len(pixel)))
                b = encode(a)
                self.assertEqual(len(b),max(n,4)**2)
                np.testing.assert_allclose(decode(b,n,len(pixel)==2)[...,:len(pixel)],a,atol=2)

    def test_sampler_and_quant(self):
        for n in sizes(32):
            x = torch.linspace(0,1,n*n).reshape(1,1,n,n).requires_grad_()
            u = torch.tensor([[0.,0.],[.5,.6],[.999,1.]])
            torch.testing.assert_close(sample(pad(x),u*2-1),reference(x,u))
            q = quant(x)
            (q.sum()).backward()
            torch.testing.assert_close(x.grad,torch.ones_like(x))
            torch.testing.assert_close(q*255,(x*255).round())

    def test_frozen_resources(self):
        info = json.loads((RAW/'run.json').read_text())
        for label in LABELS:
            size = 0
            for i in SLOTS:
                for k,w,paths in files(Path('.'),i,label):
                    self.assertEqual(len(paths),w.bit_length())
                    for n,path in zip(sizes(w),paths):
                        if path.suffix=='.bc':
                            size += max(4,n)**2
                        else:
                            size += n*n*dict(xy=2,color=3,arm=3,z=1)[k]
                if label in ('neural','head') and i!=2:
                    size += 146*4
            self.assertEqual(info['payload'][label],size+6*(3*8+20))
        for r in read(RAW/'memory.csv'):
            self.assertEqual(int(r['payload']),info['payload'][r['label']])

    def test_paired(self):
        report = summary(RAW)
        scores = read(RAW/'scores.csv')
        for i,row in enumerate(read(RAW/'coverage.csv')):
            valid = sum(int(row[str(s)]) for s in SLOTS)
            current = [r for r in scores if int(r['view'])==i]
            self.assertCountEqual([r['label'] for r in current],LABELS[1:])
            self.assertTrue(all(int(r['pixels'])==valid and int(r['id_diff'])==0 for r in current))
        self.assertEqual(report['top'][0],0)
        self.assertGreater(report['top'][4],40)
        plans = report['plans']
        self.assertAlmostEqual(plans['bc4k']['total']-plans['neural']['total'],104.875)
        self.assertAlmostEqual(plans['neural']['avg']['psnr']-plans['bc4k']['avg']['psnr'],-.75905837,places=5)
