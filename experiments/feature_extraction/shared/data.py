"""Load the experiment's frozen catalog and reference metadata.

Only image bytes are shared with the external FashionGen dataset. No production
catalog, reference file, code or configuration is read.
"""
import json
from pathlib import Path

from .storage import read_jsonl


def load_inputs(settings, rows):
    """Join the benchmark sample and its disjoint reference bank in memory."""
    ids = sorted(entry['product']['product_id'] for entry in rows)
    references = read_jsonl(settings['references'])
    if set(ids) & {r['product_id'] for r in references}:
        raise ValueError('Test/reference overlap')

    catalog = json.loads((Path(settings['references']).parent / 'catalog.json').read_text())
    source = catalog['products']
    image_rows = catalog['images']
    dataset = Path(settings['dataset'])
    for entry in rows:
        row = entry['product']
        pid = row['product_id']
        source[pid] = row
        image_rows[pid] = [dict(product_id=pid, image_id=f'{pid}_{i}',
                                pose=f'id_gridfs_{i}', image_path=path)
                           for i, path in enumerate(row['images'], 1)]
    images = {pid: [{**row, 'path': str((dataset / row['image_path']).resolve())}
                    for row in rows] for pid, rows in image_rows.items()}
    return ids, source, images, references
