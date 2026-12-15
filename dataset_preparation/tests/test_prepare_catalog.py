"""Taxonomy, catalog and lossless-image I/O checks using tiny local fixtures."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

import h5py
import numpy as np
from PIL import Image

from dataset_preparation.fashiongen.migrate_catalog import migrate
from dataset_preparation.fashiongen.prepare_catalog import (
    build, classify, load_taxonomy, write_csv, write_png,
)


class PrepareCatalogTests(unittest.TestCase):
    def taxonomy(self, folder, taxonomy=None, excluded=None):
        path = folder / 'taxonomy.yaml'
        path.write_text(json.dumps({
            'taxonomy': taxonomy or {'Tops': {'T-shirts': ['TOPS / T-SHIRTS']}},
            'excluded': excluded or {},
        }), encoding='utf-8')
        return path

    def test_category_mapping_prioritizes_name_rule_and_respects_description_exclusion(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.taxonomy(Path(directory), {
                'Tops': {
                    'T-shirts': ['TOPS / T-SHIRTS'],
                    'Polos': [{'from': 'TOPS / T-SHIRTS', 'name': 'polo', 'desc_not': 'costume'}],
                },
            })
            rules, exclusions, _ = load_taxonomy(path)
            cases = [
                ('White POLO', 'Cotton pique', 'Polos'),
                ('White tee', 'Cotton jersey', 'T-shirts'),
                ('White polo', 'Halloween COSTUME', 'T-shirts'),
            ]
            for name, description, expected in cases:
                with self.subTest(name=name, description=description):
                    product = dict(category='TOPS', subcategory='T-SHIRTS', name=name, description=description)
                    self.assertEqual(classify(product, rules, exclusions), ('Tops', expected, ''))

    def test_explicit_exclusion_is_distinct_from_unmapped_category(self):
        with tempfile.TemporaryDirectory() as directory:
            rules, exclusions, _ = load_taxonomy(self.taxonomy(
                Path(directory), excluded={'accessory': ['ACCESSORIES / BELTS']}))
            self.assertEqual(classify(dict(category='ACCESSORIES', subcategory='BELTS'), rules, exclusions),
                             ('', '', 'accessory'))
            with self.assertRaisesRegex(ValueError, 'Unmapped source category'):
                classify(dict(category='UNKNOWN', subcategory='UNKNOWN'), rules, exclusions)

    def test_invalid_taxonomy_rejects_duplicate_and_conflicting_assignments(self):
        cases = [
            ({'Tops': {'T-shirts': ['TOPS / T-SHIRTS'], 'Polos': ['TOPS / T-SHIRTS']}}, {},
             'Duplicate unconditional'),
            ({'Tops': {'T-shirts': ['TOPS / T-SHIRTS']}}, {'skip': ['TOPS / T-SHIRTS']},
             'Conflicting assignment'),
            ({'Tops': {'T-shirts': ['TOPS / T-SHIRTS']}}, {'skip': ['ACCESSORIES', 'ACCESSORIES']},
             'Duplicate exclusions'),
        ]
        for taxonomy, excluded, message in cases:
            with self.subTest(message=message), tempfile.TemporaryDirectory() as directory:
                path = self.taxonomy(Path(directory), taxonomy, excluded)
                with self.assertRaisesRegex(ValueError, message):
                    load_taxonomy(path)

    def test_csv_roundtrip_preserves_ids_unicode_quotes_commas_and_newlines(self):
        rows = [dict(product_id='000123', name='Biała, "koszulka"',
                     description='Pierwszy wiersz\nDrugi wiersz — café'),
                dict(product_id='other-id', name='日本語', description='')]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'products.csv'
            write_csv(path, rows, ['product_id', 'name', 'description'])
            with path.open(encoding='utf-8', newline='') as stream:
                self.assertEqual(list(csv.DictReader(stream)), rows)

    def test_png_roundtrip_preserves_rgb_pixels_and_dimensions(self):
        pixels = np.array([[[0, 17, 255], [128, 1, 73]],
                           [[255, 255, 255], [11, 22, 33]],
                           [[9, 8, 7], [100, 101, 102]]], dtype=np.uint8)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'new' / 'image.png'
            write_png(path, pixels)
            with Image.open(path) as image:
                self.assertEqual((image.format, image.mode, image.size), ('PNG', 'RGB', (2, 3)))
                np.testing.assert_array_equal(np.asarray(image), pixels)

    def test_png_rejects_invalid_dtype_channels_dimensions_and_empty_images(self):
        cases = {
            'float RGB': np.zeros((2, 3, 3), dtype=np.float32),
            'grayscale': np.zeros((2, 3), dtype=np.uint8),
            'RGBA': np.zeros((2, 3, 4), dtype=np.uint8),
            'one-dimensional': np.zeros(3, dtype=np.uint8),
            'empty height': np.zeros((0, 3, 3), dtype=np.uint8),
            'empty width': np.zeros((2, 0, 3), dtype=np.uint8),
        }
        for name, pixels in cases.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'invalid.png'
                with self.assertRaises(ValueError):
                    write_png(path, pixels)
                self.assertFalse(path.exists())

    def test_migration_preserves_bytes_without_split_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / 'unified'
            for split, pid in [('train', '1803713'), ('validation', '002')]:
                key = f'{pid}_pose'
                path = Path('images') / split / pid / f'{key}.png'
                (root / path).parent.mkdir(parents=True)
                (root / path).write_bytes(pid.encode())
                product = dict(product_id=pid, image_count=1, description='Original')
                image = dict(product_id=pid, image_id=key, pose='pose', image_path=str(path))
                write_csv(root / f'products_{split}.csv', [product], list(product))
                write_csv(root / f'images_{split}.csv', [image], list(image))
            migrate(root, output)
            with (output / 'images.csv').open(newline='') as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual([r['source_split'] for r in rows], ['train', 'validation'])
            for row in rows:
                pid = row['product_id']
                self.assertEqual(row['image_path'], f'images/{pid}/{pid}_pose.png')
                self.assertEqual((output / row['image_path']).read_bytes(), pid.encode())
            self.assertEqual({p.name for p in (output / 'images').iterdir()}, {'1803713', '002'})
            with self.assertRaisesRegex(ValueError, 'must be empty'):
                migrate(root, output)

    def test_hdf5_to_catalog_keeps_products_and_multiple_poses_linked(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            taxonomy = self.taxonomy(folder)
            source = folder / 'tiny.h5'
            pixels = np.array([[[[255, 0, 0], [1, 2, 3]]],
                               [[[0, 255, 0], [4, 5, 6]]],
                               [[[0, 0, 255], [7, 8, 9]]]], dtype=np.uint8)
            metadata = {
                'productID': ['001', '001', '002'],
                'category': ['TOPS'] * 3,
                'subcategory': ['T-SHIRTS'] * 3,
                'pose': ['id_gridfs_1', 'id_gridfs_3', 'id_gridfs_1'],
                'name': ['Biała koszulka', 'Biała koszulka', 'Blue tee'],
                'brand': ['Brand'] * 3, 'gender': ['Women', 'Women', 'Men'],
                'composition': ['100% cotton.'] * 3,
                'description': ['Opis, z przecinkiem\ni nową linią'] * 2 + ['Blue shirt'],
            }
            inputs = [('train', source), ('validation', folder / 'validation.h5')]
            for (_, path), subset in zip(inputs, (slice(2), slice(2, None))):
                with h5py.File(path, 'w') as stream:
                    for key, values in metadata.items():
                        stream.create_dataset('input_' + key, data=np.asarray([v.encode() for v in values[subset]]))
                    stream.create_dataset('input_image', data=pixels[subset])
            output = folder / 'catalog'
            (output / 'pilot_9922').mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, 'multiple inputs'):
                build([('train', source), ('validation', source)], taxonomy, output)
            build(inputs, taxonomy, output)
            with (output / 'products.csv').open(encoding='utf-8', newline='') as stream:
                products = list(csv.DictReader(stream))
            with (output / 'images.csv').open(encoding='utf-8', newline='') as stream:
                images = list(csv.DictReader(stream))
            self.assertEqual([p['source_split'] for p in products], ['train', 'validation'])
            self.assertEqual([i['source_split'] for i in images], ['train', 'train', 'validation'])
            self.assertEqual([p['product_id'] for p in products], ['001', '002'])
            self.assertEqual([p['image_count'] for p in products], ['2', '1'])
            self.assertEqual(products[0]['name'], 'Biała koszulka')
            self.assertEqual(products[0]['description'], metadata['description'][0])
            self.assertTrue(all(p['section'] == 'Tops' and p['category'] == 'T-shirts' for p in products))
            self.assertEqual([(i['product_id'], i['pose']) for i in images],
                             [('001', 'id_gridfs_1'), ('001', 'id_gridfs_3'), ('002', 'id_gridfs_1')])
            for row, expected in zip(images, pixels):
                self.assertTrue(row['image_path'].startswith(f"images/{row['product_id']}/"))
                with Image.open(output / row['image_path']) as image:
                    np.testing.assert_array_equal(np.asarray(image), expected)
            # A second build cannot overwrite a previously generated catalog.
            previous = (output / 'products.csv').read_bytes()
            with self.assertRaisesRegex(ValueError, 'must be empty'):
                build([('train', source)], taxonomy, output)
            self.assertEqual((output / 'products.csv').read_bytes(), previous)


if __name__ == '__main__':
    unittest.main()
