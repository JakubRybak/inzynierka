"""Selection, mask and WebP integration checks on tiny synthetic images."""
import csv
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageColor

from image_processing.background.catalog import select_photos
from image_processing.background.storage import save_mask, valid_mask
from image_processing.background_color.composite import BACKGROUND_TINT, tint_background
from image_processing.background_color.render import render_webp
from image_processing.enhancement.catalog import select_images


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
            for split, subset in [('train', rows[:2]), ('validation', rows[2:])]:
                with (catalog / f'images_{split}.csv').open('w', newline='') as stream:
                    writer = csv.DictWriter(stream, fieldnames=['product_id', 'pose', 'image_path'])
                    writer.writeheader(); writer.writerows(subset)
            self.assertEqual(select_images(['b', 'a'], catalog, all_images=False),
                             [Path('images/b_id_gridfs_1.png'), Path('images/a_id_gridfs_1.png')])
            self.assertEqual(select_images(['a'], catalog, all_images=True),
                             [Path('images/a_id_gridfs_1.png'), Path('images/a_id_gridfs_3.png')])
            selection = folder / 'selection.csv'
            selection.write_text('product_id\na\n', encoding='utf-8')
            enhanced = folder / 'enhanced'
            (enhanced / 'a').mkdir(parents=True)
            for name in ['a_id_gridfs_1.webp', 'a_id_gridfs_3.webp']:
                (enhanced / 'a' / name).touch()
            self.assertEqual(select_photos(selection, enhanced, main_only=True),
                             [enhanced / 'a/a_id_gridfs_1.webp'])
            self.assertEqual(select_photos(selection, enhanced, main_only=False),
                             [enhanced / 'a/a_id_gridfs_1.webp', enhanced / 'a/a_id_gridfs_3.webp'])
            with self.assertRaisesRegex(ValueError, 'No main images'):
                select_images(['missing'], catalog, all_images=False)
            (catalog / 'images/a_id_gridfs_1.png').unlink()
            with self.assertRaises(FileNotFoundError):
                select_images(['a'], catalog, all_images=False)

    def test_mask_validation_rejects_wrong_mode_size_format_corruption_and_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            good = folder / 'good.png'
            Image.new('L', (3, 2), 128).save(good)
            rgb = folder / 'rgb.png'
            Image.new('RGB', (3, 2)).save(rgb)
            size = folder / 'size.png'
            Image.new('L', (2, 2)).save(size)
            jpeg = folder / 'not-png.png'
            Image.new('L', (3, 2)).save(jpeg, format='JPEG')
            corrupt = folder / 'corrupt.png'
            corrupt.write_bytes(b'not an image')
            self.assertTrue(valid_mask(good, (3, 2)))
            for path in [rgb, size, jpeg, corrupt, folder / 'missing.png']:
                with self.subTest(path=path.name):
                    self.assertFalse(valid_mask(path, (3, 2)))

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

    def test_mask_save_roundtrip_and_failed_write_leave_no_temporary_files(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / 'new' / 'nested' / 'mask.png'
            mask = Image.new('L', (2, 2))
            mask.putdata([0, 85, 170, 255])
            save_mask(mask, destination)
            with Image.open(destination) as actual:
                self.assertEqual((actual.format, actual.mode, actual.size), ('PNG', 'L', (2, 2)))
                self.assertEqual(actual.tobytes(), mask.tobytes())
            original = destination.read_bytes()
            self.assertEqual(list(destination.parent.iterdir()), [destination])
            def failed_save(image, handle, **kwargs):
                handle.write(b'incomplete')
                raise OSError('simulated disk failure')
            with patch.object(Image.Image, 'save', new=failed_save), self.assertRaisesRegex(OSError, 'disk failure'):
                save_mask(mask, destination)
            self.assertEqual(destination.read_bytes(), original)
            self.assertEqual(list(destination.parent.iterdir()), [destination])

    def test_render_webp_reads_photo_mask_and_returns_lossless_decodable_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            photo, mask_path = folder / 'photo.png', folder / 'mask.png'
            image = self.image()
            image.save(photo)
            mask = Image.new('L', image.size)
            mask.putdata([255, 0, 128])
            mask.save(mask_path)
            encoded = render_webp(photo, mask_path)
            self.assertIsInstance(encoded, bytes)
            with Image.open(BytesIO(encoded)) as decoded:
                self.assertEqual((decoded.format, decoded.size), ('WEBP', image.size))
                pixels = self.pixels(image)
                background = self.expected_tint(pixels[2])
                edge = tuple((a * 128 + b * 127 + 127) // 255 for a, b in zip(pixels[2], background))
                self.assertEqual(self.pixels(decoded.convert('RGB')),
                                 [pixels[0], self.expected_tint(pixels[1]), edge])
            with self.assertRaises(FileNotFoundError):
                render_webp(folder / 'missing.png', mask_path)


if __name__ == '__main__':
    unittest.main()
