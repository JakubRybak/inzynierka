"""Download Fashion-Gen HDF5 files using curl and verify SHA-256."""

import argparse
from pathlib import Path
import sys

if __package__:
    from .._download import download
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _download import download

OUTPUT = Path(__file__).resolve().parents[2] / "data/raw/fashiongen"
BASE = (
    "https://huggingface.co/datasets/hieupth/fashiongen/resolve/"
    "9bf51a5ce3b9485827ab94e4388aa08d1df53ab3/"
)
SPLITS = {
    "train": (14387677469, "bb55646511c2656bf59cb09aec3f188697f9bf2f635c3feef61bc626fbc8f81f"),
    "validation": (1793119395, "f96d7630301328ef8b8a8e84c6fbdbb17e7c4fea8c2cd1186cde1133e4eff689"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Destination directory")
    parser.add_argument("--split", choices=[*SPLITS, "both"], default="both")
    args = parser.parse_args()
    for split in SPLITS if args.split == "both" else [args.split]:
        name = f"fashiongen_256_256_{split}.h5"
        download(BASE + name, args.output / name, *SPLITS[split])


if __name__ == "__main__":
    main()
