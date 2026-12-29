"""Selection, mask and WebP integration checks on tiny synthetic images."""
import csv
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageColor

from image_processing.background_color.composite import BACKGROUND_TINT, tint_background
from image_processing.catalog import select_images


class ImageIOTests(unittest.TestCase):
    def image(self):
        image = Image.new('RGB', (3, 1))
        image.putdata([(100, 150, 200), (255, 255, 255), (0, 17, 255)])
        return image

    def pixels(self, image):
        return [image.getpixel((x, y)) for y in range(image.height) for x in range(image.width)]

    def expected_tint(self, pixel):
        return tuple(channel * tint // 255 for channel, tint in zip(pixel, ImageColor.getrgb(BACKGROUND_TINT)))

    def test_selects_only_requested_main_or_all_images(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            catalog = folder / 'catalog'
            catalog.mkdir()
            rows = [dict(product_id=pid, pose=pose, image_path=f'images/{pid}_{pose}.png')
                    for pid, pose in [('a', 'id_gridfs_1'), ('a', 'id_gridfs_3'),
                                      ('b', 'id_gridfs_1'), ('unselected', 'id_gridfs_1')]]
            for row in rows:
                path = catalog / row['image_path']
                path.parent.mkdir(exist_ok=True)
                path.touch()
            with (catalog / 'images.csv').open('w', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=['product_id', 'pose', 'image_path'])
                writer.writeheader(); writer.writerows(rows)
            self.assertEqual(select_images(['b', 'a'], catalog, all_images=False),
                             [Path('images/b_id_gridfs_1.png'), Path('images/a_id_gridfs_1.png')])
            self.assertEqual(select_images(['a'], catalog, all_images=True),
                             [Path('images/a_id_gridfs_1.png'), Path('images/a_id_gridfs_3.png')])
            with self.assertRaisesRegex(ValueError, 'No main images'):
                select_images(['missing'], catalog, all_images=False)
            (catalog / 'images/a_id_gridfs_1.png').unlink()
            with self.assertRaises(FileNotFoundError):
                select_images(['a'], catalog, all_images=False)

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

    def test_partial_mask_blends_edges_and_rejects_incompatible_masks(self):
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
        for invalid in [Image.new('RGB', image.size), Image.new('L', (1, 1))]:
            with self.subTest(mode=invalid.mode, size=invalid.size), self.assertRaisesRegex(ValueError, 'mask'):
                tint_background(image, invalid)
