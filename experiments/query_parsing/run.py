"""Run the query parsing benchmark for selected parser configurations."""

import argparse
from pathlib import Path

from .benchmark.dataset import NAMES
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
        "--dataset", choices=NAMES, help="Run one complete dataset (default: both).",
    )
    parser.add_argument(
        "--budget-usd",
        type=float,
        default=None,
        help="Max Jev budget in USD (default: auto-scaled based on query count)",
    )
    parser.add_argument(
        "--output",
        "--json-output",
        dest="output",
        type=Path,
        default=None,
        help="Path to output JSON checkpoint/results file (default: experiments/query_parsing/results/benchmark_<dataset>.json)",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Ignore existing checkpoint and run selected stages fresh",
    )
    args = parser.parse_args()

    run_benchmark(
        configs=args.configs,
        dataset=args.dataset,
        budget_usd=args.budget_usd,
        output_path=args.output,
        fresh=args.fresh,
    )


if __name__ == "__main__":
    main()
