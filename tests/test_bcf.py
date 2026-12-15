import struct
import unittest

import numpy as np
import texture2ddecoder
import torch

from src.bcf import BCFeatures, encode_blocks


class Blocks(unittest.TestCase):
    def test_swaps_equal_and_order(self):
        rgb = np.zeros((2,3,1,3),int)
        rgb[0,0,0,0] = rgb[1,0,0,1] = 31
        codes = np.broadcast_to(np.arange(16)[:,None,None]%4,(16,1,3))
        data = encode_blocks(rgb,codes)
        self.assertEqual(struct.unpack('<6I',data),(0xf800,0x78787878,0xf800,0x2d2d2d2d,0,0))

    def test_ste_and_real_blocks(self):
        torch.manual_seed(42)
        net = BCFeatures(2,16)
        values = net()
        self.assertEqual(tuple(values.shape),(2,6,16,16))
        values.square().mean().backward()
        for param in net.parameters():
            self.assertTrue(torch.isfinite(param.grad).all() and param.grad.abs().sum()>0)
        for i in range(2):
            for j in range(2):
                rgb = (net.endpoints.sigmoid()*net.levels).round()[i,j].detach().numpy()
                a = (net.alpha.sigmoid()*3).round()[i,j].long().numpy()
                raw = encode_blocks(rgb,a)
                self.assertEqual(len(raw),128)
                ref = np.frombuffer(texture2ddecoder.decode_bc1(raw,16,16),np.uint8)
                ref = ref.reshape(16,16,4)[:,:,[2,1,0]]/255
                x = values[i,3*j:3*j+3].detach().permute(1,2,0).numpy()/4+.5
                np.testing.assert_allclose(ref,x,rtol=0,atol=2/255)
