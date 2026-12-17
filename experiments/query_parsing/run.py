"""Run the query parsing benchmark for selected parser configurations."""

import argparse
from pathlib import Path

from .benchmark.dataset import QUERIES, parse_size
from .benchmark.run import run_benchmark
from .parser import CONFIGS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--configs",
        nargs="+",
        default=["all"],
        help=f"Configurations to benchmark (default: all). Choices: {', '.join(CONFIGS.keys())}",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=QUERIES,
        help="Path to test dataset directory or .csv/.jsonl/.json file (default: experiments/query_parsing/benchmark/queries)",
    )
    parser.add_argument(
        "--size",
        type=parse_size,
        default=30,
        help="Stratified sample size or 'all' (default: 30)",
    )
    parser.add_argument(
        "--all-queries",
        action="store_true",
        help="Run all queries from --dataset without sampling (equivalent to --size all)",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed for sampling (default: 42)")
    parser.add_argument(
        "--category",
        action="append",
        default=None,
        help="Restrict benchmark to specific category(ies). Can be repeated.",
    )
    parser.add_argument(
        "--budget-usd",
        type=float,
        default=None,
        help="Max Jev budget in USD (default: auto-scaled based on sample size)",
    )
    parser.add_argument(
        "--output",
        "--json-output",
        dest="output",
        type=Path,
        default=None,
        help="Path to output JSON checkpoint/results file (default: experiments/query_parsing/results/benchmark_<size>_seed<seed>.json)",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Ignore existing checkpoint and run selected stages fresh",
    )
    args = parser.parse_args()

    effective_size = None if args.all_queries else args.size
    run_benchmark(
        configs=args.configs,
        dataset_path=args.dataset,
        size=effective_size,
        seed=args.seed,
        categories=args.category,
        budget_usd=args.budget_usd,
        output_path=args.output,
        fresh=args.fresh,
    )


if __name__ == "__main__":
    main()
