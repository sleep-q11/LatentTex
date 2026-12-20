import struct
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest

import numpy as np

from scripts.godot_pack import cooked_channels, dds_check, pca_table, progress_curve
from scripts.godot_report import stats
from scripts.rust_pca import synthesize


class GodotPipeline(unittest.TestCase):
    def test_blocks(self):
        x = np.arange(6,dtype='u1').reshape(1,1,6)
        a,b = cooked_channels(x,False)
        self.assertEqual(a.ravel().tolist(),[0,1,2,5])
        self.assertEqual(b.ravel().tolist(),[3,4])
        a,b = cooked_channels(x,True)
        self.assertEqual(a.ravel().tolist(),[0,1,2,3])
        self.assertEqual(int(b[0,0,0]),4)

    def test_mix_fit_uses_signed_differences(self):
        wet = np.array([250,10],dtype='u1')
        dry = np.array([10,250],dtype='u1')
        np.testing.assert_allclose(progress_curve([wet,[190,70],dry]),[0,.25,1])

    def test_shader_table_interpolation(self):
        rng = np.random.default_rng(11)
        frames = [0,7,20]
        meta = dict(frames=frames, mean=rng.normal(size=18),basis=rng.normal(size=(8,18)),
                    lo=rng.normal(size=8),step=rng.random(8))
        q = rng.integers(0,256,size=(3,3,8))
        a = np.frombuffer(pca_table(meta),'<f4').reshape(-1,57)
        np.testing.assert_allclose(a[:,0],[0,.35,1])
        row = .75*a[1,1:] + .25*a[2,1:]
        shader = q @ row[:48].reshape(6,8).T + 255*row[48:54]
        actual = synthesize(q*meta['step']+meta['lo'],meta,10.25)
        np.testing.assert_allclose(shader,actual,atol=.0002)

    def test_full_mips_and_invalid_telemetry(self):
        # A 12x12 texture uses (3x3,2x2,1x1,1x1) BC7 blocks.
        d = bytearray(148+15*16)
        d[:4]=b'DDS '
        d[84:88]=b'DX10'
        struct.pack_into('<II8xI',d,12,12,12,4)
        struct.pack_into('<I',d,128,98)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'a.dds'
            path.write_bytes(d)
            dds_check(path,12,98)
            path.write_bytes(d[:-1])
            with self.assertRaises(ValueError):
                dds_check(path,12,98)
        with self.assertRaises(ValueError):
            stats([0.,0.])
