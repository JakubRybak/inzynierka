"""Evaluate the frozen two_stage_loose_qwen pipeline on the saved 100-query dataset."""
import argparse
from pathlib import Path

from .benchmark.dataset import load_dataset_rows
from .benchmark.run import assert_no_data_leakage, run_benchmark

BASE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true', help='Allow paid API requests')
    parser.add_argument('--fresh', action='store_true', help='Start over and replace the saved evaluation when executing')
    args = parser.parse_args()
    dataset = BASE / 'benchmark' / 'test_100_seed42.csv'
    if not args.execute:
        assert_no_data_leakage(load_dataset_rows(dataset))
        print('Validated 100 queries. No API requests made.')
        return
    run_benchmark(dataset_path=dataset, budget_usd=1., fresh=args.fresh,
                  output_path=BASE / 'results/evaluation_100.json')


if __name__ == '__main__':
    main()
