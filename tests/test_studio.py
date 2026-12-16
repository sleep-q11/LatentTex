import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts.studio_job import ARMS, inputs, save, scores, validate
from viewer.studio_preview import Preview
from viewer.studio_channels import decompose


class StudioTest(unittest.TestCase):
    def test_channel_order_and_weights(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            colors = [(1, 2, 3), (4, 5, 250), (6, 7, 8)]
            for path, color in zip(inputs(d), colors):
                Image.new("RGB", (16, 16), color).save(path)
            rows = decompose(d, [i / 4 for i in range(1, 9)])
            self.assertEqual([im.getpixel((0, 0)) for im, _ in rows], colors)
            self.assertEqual([(im.mode, im.getpixel((0, 0)), value)
                              for _, channels in rows for im, value in channels],
                             [("L", i, i / 4) for i in range(1, 9)])

    def test_shapes_and_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for path in inputs(d):
                Image.new("RGB", (256, 256)).save(path)
            validate(inputs(d))
            Image.new("RGB", (256, 512)).save(inputs(d)[1])
            with self.assertRaises(ValueError):
                validate(inputs(d))
            save(d/"scores.json", [dict(arm=a, psnr=30+i, ssim=.9, flip=.03)
                                   for a in ARMS for i in range(4)])
            self.assertEqual(scores(d)["weighted"]["psnr"], 31.5)

    def test_split_bindings(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for folder, color in zip([d] + [d/a/"decoded" for a in ARMS], ("red","green","blue")):
                folder.mkdir(parents=True, exist_ok=True)
                for path in inputs(folder):
                    Image.new("RGB", (16,16), color).save(path)
            view = Preview()
            view.load(d, "weighted")
            params = dict(model=0, channel=1, zoom=1., pan=(0.,0.), lightAngle=0., split=.5)
            for mode, left in [(2,(255,0,0)), (4,(0,128,0))]:
                im = view.frame((64,64), viewMode=mode, **params)
                self.assertEqual(im.getpixel((10,32)), left)
                self.assertEqual(im.getpixel((48,32)), (0,0,255))
            view.load(d, "mid")
            im = view.frame((64,64), viewMode=1, **params)
            self.assertEqual(im.getpixel((48,32)), (0,128,0))
            view.ctx.release()
