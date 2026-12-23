"""Evaluate two_stage_loose_qwen on the fixed English and Polish benchmarks."""
import argparse
from pathlib import Path

from .benchmark.dataset import NAMES, load_dataset_rows
from .benchmark.run import run_benchmark


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=NAMES, help="Run one complete dataset (default: all four).")
    parser.add_argument("--budget-usd", type=float, help="Max Jev budget in USD (default: scaled by query count).")
    parser.add_argument("--output", "--json-output", type=Path, help="Override results/benchmark_<dataset>.json.")
    parser.add_argument("--execute", action="store_true", help="Allow paid API requests.")
    parser.add_argument("--fresh", action="store_true", help="Ignore an existing checkpoint.")
    args = parser.parse_args()
    if not args.execute:
        rows = load_dataset_rows(args.dataset)
        print(f"Validated {len(rows)} queries. No API requests made.")
        return
    run_benchmark(dataset=args.dataset, output_path=args.output, budget_usd=args.budget_usd, fresh=args.fresh)


if __name__ == "__main__":
    main()
