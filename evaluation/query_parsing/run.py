"""Evaluate the frozen full_qwen pipeline on the saved 100-query dataset."""
import argparse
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
    if not args.execute:
        print('Validated 100 queries. No API requests made.')
        return
    folder = BASE / 'results'
    folder.mkdir(exist_ok=True)
    run_benchmark(configs=['full_qwen'], dataset_path=dataset, size=None,
                  budget_usd=1., output_path=folder / 'evaluation_100.json')


if __name__ == '__main__':
    main()
