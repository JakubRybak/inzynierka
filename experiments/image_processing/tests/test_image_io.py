"""Offline image I/O checks using synthetic samples and classical methods."""
import base64
from functools import partial
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageColor

from experiments.image_processing.background_color import composite
from experiments.image_processing.enhancement.superres import paths
from experiments.image_processing.enhancement.superres.upscaling import create_upscaler, run_upscaler


ROOT = Path(__file__).resolve().parents[1]
BACKGROUND_TINT = "#F4F3F7"
tint_background = partial(composite.tint_background, shade=BACKGROUND_TINT)


class ImageIOTests(unittest.TestCase):
    def image(self):
        image = Image.new('RGB', (3, 1))
        image.putdata([(100, 150, 200), (255, 255, 255), (0, 17, 255)])
        return image

    def pixels(self, image):
        return [image.getpixel((x, y)) for y in range(image.height) for x in range(image.width)]

    def expected_tint(self, pixel):
        return tuple(channel * tint // 255 for channel, tint in zip(pixel, ImageColor.getrgb(BACKGROUND_TINT)))

    def test_white_mask_preserves_foreground_pixels_and_source(self):
        image = self.image()
        original = image.tobytes()
        result = tint_background(image, Image.new('L', image.size, 255))
        self.assertEqual(result.tobytes(), original)
        self.assertEqual(image.tobytes(), original)
        self.assertEqual((result.mode, result.size), ('RGB', image.size))

    def test_black_mask_applies_background_tint_to_every_pixel(self):
        image = self.image()
        result = tint_background(image, Image.new('L', image.size, 0))
        self.assertEqual(self.pixels(result), [self.expected_tint(pixel) for pixel in self.pixels(image)])

    def test_partial_mask_blends_edges(self):
        image = self.image()
        mask = Image.new('L', image.size)
        mask.putdata([255, 0, 128])
        original = self.pixels(image)
        expected = []
        for pixel, opacity in zip(original, [255, 0, 128]):
            background = self.expected_tint(pixel)
            expected.append(tuple((a * opacity + b * (255 - opacity) + 127) // 255
                                  for a, b in zip(pixel, background)))
        self.assertEqual(self.pixels(tint_background(image, mask)), expected)

    def color_sample(self, folder):
        (folder / "sample.csv").write_text("product_id\na\n", encoding="utf-8")
        (folder / "a").mkdir()
        self.image().save(folder / "a/a_id_gridfs_1.webp", lossless=True)
        return folder / "a/a_id_gridfs_1.png"

    def compare_colors(self, folder):
        return subprocess.run(
            [sys.executable, str(ROOT / "background_color/compare.py"),
             "--sample", "sample.csv", "--images", ".", "--masks", ".",
             "--output", "report.html", "--timings", "timings.json"],
            cwd=folder, capture_output=True, text=True,
        )

    def test_mask_validation_rejects_wrong_mode_size_corruption_and_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            path = self.color_sample(folder)
            for mask, error in (
                (None, "FileNotFoundError"),
                (b"not an image", "UnidentifiedImageError"),
                (Image.new("RGB", (3, 1)), "must be grayscale"),
                (Image.new("L", (1, 1)), "match the photo size"),
            ):
                with self.subTest(error=error):
                    if isinstance(mask, bytes):
                        path.write_bytes(mask)
                    elif mask is not None:
                        mask.save(path)
                    result = self.compare_colors(folder)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(error, result.stderr)
                    self.assertFalse((folder / "report.html").exists())

    def test_report_uses_selected_main_photo_and_embeds_webp_previews(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            mask = self.color_sample(folder)
            Image.new("L", (3, 1), 128).save(mask)
            (folder / "a/a_id_gridfs_3.webp").write_bytes(b"not selected")
            result = self.compare_colors(folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            timings = json.loads((folder / "timings.json").read_text())
            self.assertEqual([r["product_id"] for r in timings["per_product"]], ["a"])
            shades = timings["summary_by_shade"]
            self.assertIn(BACKGROUND_TINT, shades)
            html = (folder / "report.html").read_text()
            previews = re.findall(r'data:image/webp;base64,([^"]+)', html)
            self.assertEqual(len(previews), 1 + len(shades))
            for preview in previews:
                with Image.open(BytesIO(base64.b64decode(preview))) as image:
                    image.load()
                    self.assertEqual((image.format, image.size), ("WEBP", (270, 450)))

    def test_grabcut_mask_preserves_size_and_separates_foreground(self):
        # Isolate GrabCut's process-wide random seeds and determinism settings.
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "photo.png"
            output = Path(directory) / "mask.png"
            image = Image.new("RGB", (64, 96), "white")
            image.paste("black", (16, 16, 48, 80))
            image.save(source)
            subprocess.run(
                [sys.executable, "-c",
                 "import sys; from PIL import Image; from experiments.image_processing.background.grabcut import grabcut_mask; "
                 "grabcut_mask(Image.open(sys.argv[1])).save(sys.argv[2])",
                 str(source), str(output)],
                cwd=ROOT.parents[1], check=True,
            )
            with Image.open(output) as mask:
                self.assertEqual((mask.mode, mask.size), ("L", image.size))
                self.assertEqual(mask.getpixel((32, 48)), 255)
                self.assertEqual(mask.getpixel((0, 0)), 0)

    def test_selects_sorted_png_samples_only(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in ("b.png", "a.png", "other.webp"):
                self.image().save(folder / name)
            with patch.object(paths, "SAMPLE_IMAGES_DIR", folder):
                self.assertEqual(paths.list_sample_images(), [folder / "a.png", folder / "b.png"])

    def test_lanczos_writes_four_times_larger_webp_and_resumes(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            photo = folder / "sample.png"
            self.image().save(photo)
            method = create_upscaler("lanczos")
            stats = run_upscaler(method, [photo], folder)
            self.assertEqual((stats.processed, stats.skipped), (1, 0))
            output = folder / "lanczos/sample.webp"
            with Image.open(output) as image:
                image.load()
                self.assertEqual((image.format, image.mode, image.size), ("WEBP", "RGB", (12, 4)))
            stats = run_upscaler(method, [photo], folder)
            self.assertEqual((stats.processed, stats.skipped), (0, 1))
            stats = run_upscaler(method, [photo], folder, force=True)
            self.assertEqual((stats.processed, stats.skipped), (1, 0))
