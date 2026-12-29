"""Generate final Fashion-Gen WebP photos from the processed catalog."""

import argparse
from pathlib import Path

from .catalog import CATALOG, catalog_paths
from .pipeline import Pipeline


def model_options(parser):
    parser.add_argument("--weights-dir", type=Path, help="Model checkpoint cache")
    parser.add_argument("--device", choices=("auto", "cuda", "mps", "cpu"), default="auto")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    model_options(parser)
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--selection", type=Path, help="CSV, JSONL or Parquet with product_id")
    parser.add_argument("--photos", choices=("main", "all"), default="all")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    paths = catalog_paths(args.catalog, args.selection, args.photos)
    pipeline = Pipeline(args.device, args.weights_dir)
    failures = pipeline.run(paths, args.catalog / "images", args.output or args.catalog / "images_processed", args.force)
    if failures:
        parser.exit(1, f"Failed to process {len(failures)} photos. Fix the inputs and resume.\n")


if __name__ == "__main__":
    main()
