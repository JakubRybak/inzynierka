# Fashion-Gen clothing search

The `extraction_clean` branch contains catalog preparation and product feature
extraction. The product taxonomy is defined in
[categories_and_features.md](docs/catalog/categories_and_features.md).

## Workflow

1. [Dataset preparation](dataset_preparation/README.md) selects clothing products
   from Fashion-Gen HDF5, assigns project categories, and exports images and CSV
   manifests while preserving train and validation as separate source files.
   It also exports query candidates from Amazon ESCI.
2. [Feature extraction](feature_extraction/README.md) assigns attributes using
   keyword rules and completes missing values with Gemini structured output.
3. [Ranking](ranking/README.md) orders the products that pass the filters of a
   query: the similarity of the query to the product embeddings, corrected by its
   phrases with concept scores, colours and details, then regraded by Jev.
4. [Search UI](search_ui/README.md) runs the whole search on the pilot: the parser
   of `query_parsing/`, the filters and the ranking, with suggestions while a query
   is typed.

```text
dataset_preparation/      Fashion-Gen catalog and Amazon ESCI query preparation
feature_extraction/       Keyword rules, LLM prompts, embeddings and extraction
ranking/                  Ranking signals, phrase bank and their offline data
search_ui/                Search page: parser, filters, ranking and suggestions
experiments/ranking/      Ranking development on the dev queries
evaluation/ranking/       Final ranking evaluation on the test queries
evaluation/suggestions/   Evaluation of the search bar suggestions
evaluation/unit_tests/    Unit test report of the repository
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

Catalog preparation maps all 22 project categories. Keyword definitions, LLM prompts
and 20 reviewed references per category cover all of them (440 references). The default
extraction config still selects the original 900-product pilot and uses 60
references across T-shirts, Dresses, and Tank tops & Camisoles. Additional
categories need a matching selection and embedding coverage before paid runs.
The current pipeline still needs scaling and recovery improvements before a
full-catalog LLM run.

Human-readable extraction rules are in
[feature_extraction/docs/extraction_rules/](feature_extraction/docs/extraction_rules/).
Shared feature contracts are in `feature_extraction/schema/`. Executable keyword
rules and model-facing prompts are stored separately inside the extraction module.

## Local data

Git stores the folder placeholders under `data/`, but ignores dataset contents.
`feature_extraction/artifacts/` contains local outputs, request logs and embedding
caches and is also ignored. These files are not included in a fresh clone.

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
pipeline rejects resuming an old run after code/configuration changes.
Manually annotated reference products remain examples and retain their labels.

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

The runner blocks network connections and DNS calls to every host but the loopback interface, where tests may start a local server: API replies are simulated, and tests do not download model weights or require GPU access. Tiny catalog/image fixtures are created in temporary directories. Test dependencies come from the module requirements (including h5py, NumPy, Pillow, PyArrow, PyYAML, google-auth and requests); use the project's configured virtual environment. One existing regression test inspects the local pilot cache when its configuration is available and otherwise reports a skip.

Each invocation writes `test_reports/unittest.log` and `test_reports/summary.json`, including test counts per module, failures, errors, skipped tests, duration and test-source hashes. Reports are generated locally and ignored by Git. Use `--report-dir <directory>` to retain separate runs. The command exits nonzero when tests fail. Counts refer to test methods; methods using `subTest` cover multiple inputs.

Production suites are in `query_parsing/tests/`, `dataset_preparation/tests/`, `image_processing/tests/`, `feature_extraction/tests/`, `ranking/tests/` and `search_ui/tests/`. Tooling suites remain in `experiments/query_parsing/tests/`, `evaluation/feature_extraction/tests/`, `experiments/ranking/` and `evaluation/ranking/`; these are reported separately by module and do not imply coverage of production copies.
