"""Evaluate the frozen full_qwen pipeline on the saved 100-query dataset."""
import argparse
import hashlib
import json
from pathlib import Path

from .benchmark.dataset import load_dataset_rows
from .benchmark.run import assert_no_data_leakage, run_benchmark

BASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true', help='Allow paid API requests')
    args = parser.parse_args()
    dataset = BASE / 'test_100_seed42.csv'
    rows = load_dataset_rows(dataset, size=None)
    assert len(rows) == 100 and len({r['query_id'] for r in rows}) == 100
    assert_no_data_leakage(rows)
    frozen = {
        str(p.relative_to(BASE)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(BASE.rglob('*'))
        if p.is_file() and p.suffix in {'.py', '.yaml', '.json', '.txt', '.csv'}
        and 'results' not in p.relative_to(BASE).parts and '__pycache__' not in p.parts
    }
    manifest = {'method': 'full_qwen', 'files': frozen, 'queries': len(rows)}
    folder = BASE / 'results'
    folder.mkdir(exist_ok=True)
    path = folder / 'manifest.json'
    if path.exists() and json.loads(path.read_text()) != manifest:
        raise ValueError('Frozen evaluation inputs changed; preserve this run and use a new directory')
    path.write_text(json.dumps(manifest, indent=2) + '\n')
    if not args.execute:
        print('Validated 100 queries and frozen inputs. No API requests made.')
        return
    run_benchmark(configs=['full_qwen'], dataset_path=dataset, size=None,
                  budget_usd=1., output_path=folder / 'evaluation_100.json')


if __name__ == '__main__':
    main()
