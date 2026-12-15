# Dataset preparation

## Download raw data

Run either script from the repository root with Python 3.10+ and curl.
No credentials are required.

```sh
python3 dataset_preparation/amazon_esci/download.py
python3 dataset_preparation/fashiongen/download.py
```

The [Amazon ESCI](https://github.com/amazon-science/esci-data) script downloads
the examples Parquet (~51 MB) to `data/raw/amazon_esci/`. The Fashion-Gen script
downloads both HDF5 files from a [third-party mirror](https://huggingface.co/datasets/hieupth/fashiongen)
to `data/raw/fashiongen/`. Use `--split train` (~14.39 GB) or `--split validation`
(~1.79 GB) to download just one.

Both scripts accept `--output DIR` for the dataset directory. Rerun to resume
a partial download or verify existing files. Each script checks the size and
SHA-256 against its pinned source before publishing the file. If a checksum
fails, move the reported file aside before retrying.

## Fashion-Gen catalog

`fashiongen/prepare_catalog.py` reads the original HDF5 datasets, selects clothing products,
assigns project categories using `fashiongen/fashiongen_taxonomy.yaml`, and exports
product/image CSV manifests and lossless PNG images. Train and validation remain
separate. Product descriptions and other metadata come from the first row of each
product; each source image is linked by product ID and pose.

The taxonomy defines source category mappings, conditional name/description rules
and source exclusions. Product feature extraction is handled by `feature_extraction/`.

### Run

Use Python 3.10 or newer. Dependencies are `h5py`, `numpy`, and `PyYAML`.
On first setup, create the environment from the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install h5py numpy PyYAML
```

After downloading both Fashion-Gen files, activate the environment and run:

```sh
source .venv/bin/activate
python dataset_preparation/fashiongen/prepare_catalog.py \
  --train data/raw/fashiongen/fashiongen_256_256_train.h5 \
  --validation data/raw/fashiongen/fashiongen_256_256_validation.h5
```

The default taxonomy is resolved next to the script. The default output is
`data/processed/fashiongen/` relative to the repository root, regardless of the
shell's working directory. Explicit command-line paths are relative to the shell's
working directory unless absolute paths are supplied.

Use `--taxonomy PATH` and `--output PATH` to override the defaults. Provide either
or both input splits. `--metadata-only` skips PNG export and leaves image paths empty.

### Output

```text
data/processed/fashiongen/
├── products.csv
├── images.csv
└── images/<product_id>/<image_id>.png
```

Both manifests record the original HDF5 partition in `source_split` for provenance.
All consumers join on `product_id`. The output can contain the tracked pilot and
repository placeholders. Existing catalogs are never overwritten.

The product CSV contains one row per product. `section` and `category` use the
project taxonomy; `original_section` and `original_category` retain the source
category and subcategory. Image manifests connect PNG files to their product ID,
pose and image ID. Source HDF5 files stay in `data/raw/fashiongen/`.

### Migrating an existing local catalog

Instead of exporting HDF5 again, copy the four old CSVs and their PNGs into
the new checkout with the offline converter. Pass the original catalog directory
as the first argument. The destination must be separate from the source.

```sh
python dataset_preparation/fashiongen/migrate_catalog.py \
  /path/to/old/data/processed/fashiongen data/processed/fashiongen
```

The converter checks product IDs, image counts and SHA-256 of every copied PNG.
It leaves the original files untouched. Remove `splits` from local production
settings. To restrict a run, use a selection CSV of product IDs.

Both PNG export and migration create relative directory symlinks for the frozen
experiment, reference and evaluation samples under `images/{train,validation}/`.
These links require symlink support and preserve the original JSON paths without
duplicating images. Use `images.csv` for enumeration. Historical results, input
JSON and embeddings remain unchanged. Production run checkpoints include code
and absolute paths in their fingerprints. Resume an unfinished pre-migration run
in its original checkout, keeping its original catalog and code.

## Amazon ESCI query candidates

`amazon_esci/export_query_candidates.py` reads only the `query` column from the
ESCI Parquet file. It exports a one-column CSV of keyword matches, keeping the
first occurrence of each distinct query.

Install `pandas` and `pyarrow` in the project environment. From the repository root:

```sh
source .venv/bin/activate
pip install pandas pyarrow
python dataset_preparation/amazon_esci/export_query_candidates.py \
  data/raw/amazon_esci/shopping_queries_dataset_examples.parquet \
  data/processed/amazon_esci/bodysuit_matches.csv \
  --category bodysuits
```

Available keyword groups are `t-shirts` (the default), `polos`, `tank-tops`, and
`bodysuits`. Pass the input Parquet and output CSV paths as positional arguments.
