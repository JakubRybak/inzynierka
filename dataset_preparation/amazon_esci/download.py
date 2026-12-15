"""Download Amazon ESCI query examples using curl and verify SHA-256."""

import argparse
from pathlib import Path
import sys

if __package__:
    from .._download import download
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _download import download

OUTPUT = Path(__file__).resolve().parents[2] / "data/raw/amazon_esci"
NAME = "shopping_queries_dataset_examples.parquet"
URL = (
    "https://media.githubusercontent.com/media/amazon-science/esci-data/"
    "7916cdf6ab75a462e77f20ab40428a10923998d5/shopping_queries_dataset/"
    + NAME
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Destination directory")
    args = parser.parse_args()
    download(URL, args.output / NAME, 51286808,
             "4a735b693b4a424a6fc67f5be6e4c811495c488bbf66d02a602d308b2744263a")


if __name__ == "__main__":
    main()
