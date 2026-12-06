"""Load the experiment's frozen catalog and reference metadata.

Only image bytes are shared with the external FashionGen dataset. No production
catalog, reference file, code or configuration is read.
"""
import csv
import json
from pathlib import Path

from ..keywords.engine import load_config
from ..schema import load_schemas
from .settings import BASE
from .storage import read_jsonl


def load_inputs(settings, limit=None):
    schemas, _ = load_schemas()
    configs, _ = load_config(BASE / 'keywords/definitions', schemas)
    categories = set(settings['categories'])
    references = [r for r in read_jsonl(settings['references']) if r['category'] in categories]
    catalog = json.loads((Path(settings['references']).parent / 'catalog.json').read_text())
    source = {pid: row for pid, row in catalog['products'].items() if row['category'] in categories}
    image_rows = {pid: rows for pid, rows in catalog['images'].items() if pid in source}
    dataset = Path(settings['dataset'])
    # The reference bank needs target text and the first target image for hash checks.
    for entry in json.loads(Path(settings.get('sample', BASE / 'dataset/products.json')).read_text()):
        row = entry['product']; pid = row['product_id']
        if row['category'] not in categories:
            continue
        source[pid] = row
        image_rows[pid] = [dict(product_id=pid, image_id=f'{pid}_{i}',
                                pose=f'id_gridfs_{i}', image_path=path)
                           for i, path in enumerate(row['images'], 1)]
    images = {pid: [{**row, 'path': str((dataset / row['image_path']).resolve())}
                    for row in rows] for pid, rows in image_rows.items()}
    if settings.get('selection'):
        with Path(settings['selection']).open(newline='') as stream:
            ids = [row['product_id'] for row in csv.DictReader(stream)]
    else:
        ids = list(source)
    if len(ids) != len(set(ids)) or set(ids) - source.keys():
        raise ValueError('Duplicate or missing selected products')
    return ids[:limit] if limit is not None else ids, source, images, references, configs, schemas
