"""Reproduce the fixed selection using raw catalog CSVs and the documented eligibility screen."""
import argparse
import csv
import json
import random
import re
import collections

from .eligibility import check
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[1]


def select(dataset, manifest):
    excluded = set(manifest['excluded_experiment_ids']) | set(manifest['excluded_reference_ids'])
    images, groups = {}, {}
    for split in ('train', 'validation'):
        with (dataset / f'images_{split}.csv').open(newline='') as stream:
            for row in csv.DictReader(stream):
                images.setdefault(row['product_id'], []).append(row['image_path'])
        with (dataset / f'products_{split}.csv').open(newline='') as stream:
            for row in csv.DictReader(stream):
                pid = row['product_id']
                if row['category'] not in manifest['eligible_counts'] or pid in excluded:
                    continue
                row.update(split=split, images=images.get(pid, []))
                if row['images'] and all((dataset / p).is_file() for p in row['images']):
                    groups.setdefault(row['category'], []).append(row)
    rng = random.Random(manifest['seed'])
    initial = [p for category in sorted(groups)
               for p in rng.sample(sorted(groups[category], key=lambda p: p['product_id']), 10)]
    if not manifest.get('replacements'):
        return initial
    if [p['product_id'] for p in initial] != manifest['initial_selected_product_ids']:
        raise ValueError('Initial selection no longer matches the recorded catalog')
    initial_ids = {p['product_id'] for p in initial}
    replaced = {r['old_id'] for r in manifest['replacements']}
    needed = collections.Counter(p['category'] for p in initial if p['product_id'] in replaced)
    rng = random.Random(manifest['replacement_seed'])
    chosen = {}
    for category, count in sorted(needed.items()):
        candidates = [p for p in groups[category] if p['product_id'] not in initial_ids
                      and re.fullmatch(r'100\s*%\s*(?:cotton|virgin wool|wool|nylon|polyamide|polyester|silk|viscose)\s*\.?',
                                       p['composition'].strip(), re.I)
                      and check(p)['eligible_for_llm']]
        chosen[category] = rng.sample(sorted(candidates, key=lambda p: p['product_id']), count)
    return [chosen[p['category']].pop(0) if p['product_id'] in replaced else p for p in initial]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=ROOT / 'data/processed/fashiongen')
    parser.add_argument('--output', type=Path, help='Optional new file; never overwrites existing annotations')
    args = parser.parse_args()
    manifest = json.loads((BASE / 'dataset/selection_manifest.json').read_text())
    products = select(args.dataset, manifest)
    if [p['product_id'] for p in products] != manifest['selected_product_ids']:
        raise ValueError('Selection differs from frozen manifest; inspect catalog changes')
    if args.output:
        with args.output.open('x') as stream:
            json.dump([{'product': p, 'annotation': None} for p in products], stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    print('Reproduced 220 product IDs; main-composition eligibility checked; no model calls made.')


if __name__ == '__main__':
    main()
