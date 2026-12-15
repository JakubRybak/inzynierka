# Fashion-Gen clothing search

This repository contains catalog preparation, product feature extraction, query
parsing, image processing, and their experiments and evaluations. The product
taxonomy is defined in
[categories_and_features.md](docs/catalog/categories_and_features.md).

## Workflow

1. [Dataset preparation](dataset_preparation/README.md) selects clothing products
   from Fashion-Gen HDF5, assigns project categories, and exports images and CSV
   manifests in one catalog with source provenance for each row.
   It also exports query candidates from Amazon ESCI.
2. [Feature extraction](feature_extraction/README.md) assigns attributes using
   keyword rules and completes missing values with Gemini structured output.
3. Image processing [enhances photos](image_processing/enhancement/README.md),
   [generates foreground masks](image_processing/background/README.md), and
   [tints backgrounds](image_processing/background_color/README.md).
4. [Query parsing](query_parsing/README.md) converts search text into a category,
   structured filters, and residual concepts for ranking.

Experiments compare [feature extraction](experiments/feature_extraction/README.md),
[query parsing](experiments/query_parsing/README.md),
[upscaling](experiments/image_processing/enhancement/README.md),
[foreground masking](experiments/image_processing/background/README.md), and
[background shades](experiments/image_processing/background_color/README.md).
Standalone evaluations cover [feature extraction](evaluation/feature_extraction/README.md)
and [query parsing](evaluation/query_parsing/README.md).

```text
dataset_preparation/      Fashion-Gen catalog and Amazon ESCI query preparation
feature_extraction/       Keyword rules, LLM prompts, embeddings and extraction
query_parsing/            Search query classification and filter extraction
image_processing/         Photo enhancement, foreground masks and background tint
experiments/              Method comparisons and saved experimental results
evaluation/               Standalone evaluation code, datasets and results
data/raw/fashiongen/       Original Fashion-Gen HDF5 files
data/raw/amazon_esci/      Original Amazon ESCI query Parquet
data/processed/fashiongen/ Generated catalog CSVs and images
data/processed/amazon_esci/ Exported Amazon ESCI query candidates
```

Use Python 3.10 or newer. Follow the module README files for environment setup,
dependencies and commands. Catalog preparation is local. Paid embedding and
feature extraction requests require GCP credentials and an explicit `--execute`
flag.

## Current scope

Catalog preparation maps all 22 project categories. Keyword definitions and LLM
prompts cover all of them. The default extraction configuration enables T-shirts,
Dresses, and Tank tops & Camisoles. It has no default product selection: set
`selection` in the configuration, pass `--selection CSV`, or explicitly use
`--all-products`. Extraction uses only target product evidence, with no reference
examples or embedding requirement. The default batch mode submits all unresolved
products in one job. Online execution, budgets and recovery behavior are described
in the feature extraction README.

Human-readable extraction rules are in
[feature_extraction/docs/extraction_rules/](feature_extraction/docs/extraction_rules/).
Shared feature contracts are in `feature_extraction/schema/`. Executable keyword
rules and model-facing prompts are stored separately inside the extraction module.

## Local data

Raw datasets and generated catalog manifests are ignored, except for the published
[pilot of 9,922 products](data/processed/fashiongen/pilot_9922/README.md).
Git tracks its selection, product records, summary, enhanced photos, foreground
masks, and embedding exports. Embedding Parquet files use Git LFS. After cloning,
install Git LFS and fetch their contents from the repository root:

```sh
git lfs install
git lfs pull
```

Before running feature extraction experiments, evaluation or the full test suite,
follow the [download and catalog instructions](dataset_preparation/README.md).
Use both Fashion-Gen inputs and export PNGs. The two HDF5 files produce a single
`products.csv`, a single `images.csv` and `images/<product_id>/` directories.
The pilot alone lacks the original images required by the evaluation tests.
The repository includes the annotated samples for both research tasks.

`feature_extraction/artifacts/` contains local
outputs, request logs, and embedding caches and is also ignored.

On the original workspace, the previous project layout is preserved in the
ignored `archive/extraction_clean_previous/` backup. Historical annotated products
are in `feature_extraction/artifacts/runs/pilot_900_original/`. Transfer required
local data separately, or rebuild it using the documented commands.


## Color extraction

Product colors are assigned exclusively by the LLM from catalog text and all product
images. Keyword extraction leaves colors unresolved in every category, even when
the product name contains a color. Small localized logos, lettering and graphics
are ignored on a single-color base; large/repeated prints and contrasting panels
contribute to the color set. The exact instruction is in
`feature_extraction/llm/prompts/common.json`.

Existing extraction outputs and reference annotations may contain historical
keyword color assignments. They retain their original provenance. Run extraction
under a new run name to regenerate product colors with the current rules; the
pipeline checks inputs and configuration on resume. Use a new run name after changing algorithms.
Manual annotations are retained as historical data and are not used by extraction.

## Automated tests

Tests use Python's standard `unittest` and live next to their modules. From the repository root:

```bash
# Production code plus experiment/evaluation tooling
.venv/bin/python run_tests.py

# Production modules only
.venv/bin/python run_tests.py --suite production

# Experiment/evaluation tooling only
.venv/bin/python run_tests.py --suite tooling
```

The runner blocks network connections and DNS calls: API replies are simulated, and tests do not download model weights or require GPU access. Tiny catalog/image fixtures are created in temporary directories. Test dependencies come from the module requirements (including h5py, NumPy, Pillow, PyArrow, PyYAML, google-auth, requests and typesafe-sdk[zstd]); use the project's configured virtual environment. One existing regression test inspects the local pilot cache when its configuration is available and otherwise reports a skip.

For a fresh environment, install the lightweight test dependencies and the parser,
extraction, and evaluation requirements from the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install h5py numpy Pillow pyarrow PyYAML
.venv/bin/python -m pip install -r query_parsing/requirements.txt \
  -r feature_extraction/requirements.txt \
  -r experiments/query_parsing/requirements.txt \
  -r experiments/feature_extraction/requirements.txt \
  -r evaluation/feature_extraction/requirements.txt \
  -r evaluation/query_parsing/requirements.txt
```

Each invocation writes `test_reports/unittest.log` and `test_reports/summary.json`, including test counts per module, failures, errors, skipped tests, duration and test-source hashes. Reports are generated locally and ignored by Git. Use `--report-dir <directory>` to retain separate runs. The command exits nonzero when tests fail. Counts refer to test methods; methods using `subTest` cover multiple inputs.

Production suites are in `query_parsing/tests/`, `dataset_preparation/tests/`, `image_processing/tests/` and `feature_extraction/tests/`. Tooling suites remain in `experiments/query_parsing/tests/`, `experiments/feature_extraction/tests/`, `evaluation/feature_extraction/tests/` and `evaluation/query_parsing/tests/`; these are reported separately by module and do not imply coverage of production copies.
