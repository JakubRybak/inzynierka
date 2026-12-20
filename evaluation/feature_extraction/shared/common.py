"""Fixed datasets and safe run directories."""
import fcntl
import json
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from ..schema import load_schemas
from .storage import write_json
from .validation import validate_features

BASE = Path(__file__).resolve().parents[1]
DATASET = BASE / 'dataset/products.json'


def read_json(path):
    return json.loads(Path(path).read_text())


def load_dataset(path=DATASET):
    rows = read_json(path)
    schemas, _ = load_schemas()
    ids = [r['product']['product_id'] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate product IDs')
    counts = Counter(r['product']['category'] for r in rows)
    if len(rows) != 220 or len(counts) != 22 or set(counts.values()) != {10}:
        raise ValueError('Expected 220 products: ten per each of 22 categories')
    for row in rows:
        product, annotation = row['product'], row['annotation']
        if annotation['product_id'] != product['product_id'] or annotation['category'] != product['category']:
            raise ValueError('Annotation identity mismatch')
        schema = schemas[(product['section'], product['category'])]
        try:
            validate_features(annotation['features'], schema, complete=True)
        except ValueError as exc:
            raise ValueError(f'Invalid annotation for {product["product_id"]}: {exc}') from exc
    return rows


def add_dataset_args(parser):
    parser.add_argument('--dataset', type=Path, default=DATASET)
    parser.add_argument('--output', type=Path, default=BASE / 'results',
                        help='Run directory containing keywords/ and llm/')


@contextmanager
def run_lock(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / '.run.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def save_once(path, value, label):
    if path.exists():
        if read_json(path) != value:
            raise ValueError(f'Saved {label} differs at {path}. Use --output with a new directory.')
    else:
        write_json(path, value)
