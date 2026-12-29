"""Offline checks for final images and local restart behavior."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from image_processing.pipeline import Pipeline, is_valid_output, save_image


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "images"
        self.output = self.root / "result"
        self.paths = [Path(p) for p in ("1/a.png", "2/b.png", "1/c.png")]
        for path in self.paths:
            (self.source / path).parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (256, 256), "white").save(self.source / path)
        self.pipeline = Pipeline()
        self.pipeline.enhancer = Mock()
        self.pipeline.enhancer.upscale.side_effect = lambda image: image.resize((1024, 1024))
        self.pipeline.mask = Mock(return_value=Image.new("L", (1024, 1024), 0))

    def test_final_webp_and_resume(self):
        src = self.source / self.paths[0]
        dest = self.output / "a.webp"
        self.assertTrue(self.pipeline.process(src, dest))
        self.assertEqual(list(self.output.iterdir()), [dest])
        with Image.open(dest) as result:
            self.assertEqual(result.format, "WEBP")
            self.assertEqual(result.size, (1024, 1024))
            for actual, expected in zip(result.getpixel((0, 0)), (244, 243, 247)):
                self.assertAlmostEqual(actual, expected, delta=3)
        self.assertFalse(Pipeline().process(src, dest))
        self.assertTrue(self.pipeline.process(src, dest, force=True))
        dest.write_bytes(b"broken")
        self.assertTrue(self.pipeline.process(src, dest))
        self.assertTrue(is_valid_output(dest))
        Image.new("RGB", (256, 256)).save(dest)
        self.assertFalse(is_valid_output(dest))

    def test_atomic_failure_and_quality(self):
        dest = self.root / "out.webp"
        image = Mock()
        image.save.side_effect = OSError("disk full")
        with self.assertRaises(OSError):
            save_image(image, dest)
        self.assertEqual(image.save.call_args.kwargs, {"format": "WEBP", "quality": 90})
        self.assertEqual(set(self.root.iterdir()), {self.source})

    def test_models_loaded_once_and_stages_measured(self):
        pipeline = Pipeline("cpu", self.root)
        with patch("image_processing.pipeline.birefnet_checkpoint", return_value=self.root), \
             patch("image_processing.background.model.load_model") as load, \
             patch("image_processing.background.model.predict_mask", return_value=self.pipeline.mask.return_value), \
             patch("image_processing.enhancement.model.Dat2Gfpgan", return_value=self.pipeline.enhancer) as init:
            for path in self.paths:
                pipeline.run([path], self.source, self.output)
                self.assertEqual(set(pipeline.timings), {"enhancement", "segmentation", "encoding"})
            load.assert_called_once_with(self.root, "cpu")
            init.assert_called_once()
