"""Copy an existing split catalog into a separate unified catalog, offline."""
import argparse
import csv
import hashlib
from collections import Counter
from pathlib import Path

if __package__:
    from .prepare_catalog import prepare_output, write_catalog, link_frozen_samples
else:
    from prepare_catalog import prepare_output, write_catalog, link_frozen_samples


def migrate(source, output):
    products, images = [], []
    expected, counts = {}, Counter()
    seen_images = set()
    for split in ('train', 'validation'):
        with (source / f'products_{split}.csv').open(encoding='utf-8', newline='') as stream:
            for row in csv.DictReader(stream):
                pid = row['product_id']
                if not pid.isdecimal() or pid in expected:
                    raise ValueError(f'Invalid or repeated product ID: {pid}')
                expected[pid] = split, int(row['image_count'])
                products.append(dict(row, source_split=split))
        with (source / f'images_{split}.csv').open(encoding='utf-8', newline='') as stream:
            for row in csv.DictReader(stream):
                pid, key = row['product_id'], row['image_id']
                if (pid not in expected or expected[pid][0] != split or key in seen_images
                        or '/' in key or '\\' in key or key != f"{pid}_{row['pose']}"
                        or row['image_path'] != f'images/{split}/{pid}/{key}.png'):
                    raise ValueError(f'Invalid image record: {key}')
                seen_images.add(key)
                counts[pid] += 1
                images.append(dict(row, source_split=split, image_path=f'images/{pid}/{key}.png'))
    if not products or counts != {pid: n for pid, (_, n) in expected.items()}:
        raise ValueError('Product and image counts do not match')
    prepare_output(output)
    for row in images:
        relative = Path(row['image_path'])
        original = source / 'images' / row['source_split'] / relative.parent.name / relative.name
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        content = original.read_bytes()
        with target.open('xb') as stream:
            stream.write(content)
        if hashlib.sha256(content).digest() != hashlib.sha256(target.read_bytes()).digest():
            raise ValueError(f'Copy verification failed: {target}')
    write_catalog(output, products, images)
    link_frozen_samples(output, products)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    migrate(args.source, args.output)
