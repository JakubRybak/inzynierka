"""Dataset contracts, fingerprints and feature-level evaluation."""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from ..schema import load_schemas
from .storage import write_json

ROOT = Path(__file__).resolve().parents[3]
BASE = Path(__file__).resolve().parents[1]
DATASET = BASE / 'dataset/products.json'


def read_json(path):
    return json.loads(Path(path).read_text())


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def code_fingerprint():
    paths = [p for p in BASE.rglob('*')
             if p.is_file() and p.suffix in {'.py', '.yaml', '.json', '.txt'}
             and 'results' not in p.relative_to(BASE).parts
             and 'dataset' not in p.relative_to(BASE).parts
             and '__pycache__' not in p.parts]
    return fingerprint({str(p.relative_to(BASE)): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in sorted(paths)})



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
        if set(annotation['features']) != set(schemas[(product['section'], product['category'])]):
            raise ValueError(f'Incomplete annotation: {product["product_id"]}')
    return rows


def freeze_manifest(folder, manifest):
    path = Path(folder) / 'manifest.json'
    if path.exists() and read_json(path) != manifest:
        raise ValueError('Run inputs or code changed; choose a new output directory')
    write_json(path, manifest)


def equal(expected, actual):
    if isinstance(expected, list) and isinstance(actual, list):
        return set(expected) == set(actual)
    if isinstance(expected, dict) and isinstance(actual, dict):
        return expected.keys() == actual.keys() and all(
            abs(expected[k] - actual[k]) < .01 for k in expected)
    return expected == actual


def checks(expected, actual, features, metadata=None):
    return [dict(feature=key, expected=expected[key], predicted=actual.get(key),
                 assigned=key in actual,
                 correct=key in actual and equal(expected[key], actual[key]),
                 source=(metadata or {}).get(key, {}).get('source')) for key in features]


def metrics(records):
    """Keep abstention distinct from accuracy conditional on assignment."""
    groups = defaultdict(Counter)
    for row in records:
        for check in row['checks']:
            for group in ('all', 'category:' + row['category'], 'feature:' + check['feature'],
                          'source:' + str(check.get('source'))):
                groups[group]['total'] += 1
                groups[group]['assigned'] += check['assigned']
                groups[group]['correct'] += check['correct']
    result = {}
    for group, values in groups.items():
        total, assigned, correct = values['total'], values['assigned'], values['correct']
        result[group] = dict(values, coverage=assigned / total if total else None,
                             accuracy_assigned=correct / assigned if assigned else None,
                             accuracy_all=correct / total if total else None)
    return result
