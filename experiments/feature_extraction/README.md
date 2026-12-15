# Feature extraction experiments

The experiment code is a standalone copy of the implementation, frozen on December 6, 2026, and later extended with a standalone embedding builder. It does not import code from the production `feature_extraction/` package or read its configuration, dictionaries, prompts, references, or embeddings. The `config/snapshot.json` file records the source commit and hashes of the copied files.

The archived baseline and LLM results predate the unified image paths. Run keywords first in the new default directory `keywords/results/new_run` before running LLM comparisons. The archived manifests have different input hashes.

Both stages use the same frozen sample: **220 products, 10 for each of the 22 categories**.

```text
feature_extraction/
├── dataset/
│   ├── products.json       # input data, image paths, and annotations
│   └── references/         # local reference bank, metadata, and available embeddings
├── keywords/
│   ├── run.py             # accuracy and coverage
│   ├── engine.py          # frozen copy of the extractor
│   └── definitions/       # local rules
├── llm/
│   ├── run.py             # no references or paid calls by default
│   ├── evaluation.py      # validation and evaluation of missing features only
│   ├── compare.py         # CSV comparison of completed runs
│   └── results/           # separate result directories
├── embeddings/            # standalone image and text embedding generation
├── schema/                # local feature contracts
├── config/                # extraction.yaml, variants.json, snapshot.json
├── requirements.txt       # library dependencies
└── shared/                # data, configuration, validation, storage, and metrics
```

## Data and limitations

`dataset/products.json` is the shared input for both runners. Image paths are relative to the FashionGen directory specified in the local `config/extraction.yaml`; images are not duplicated. Product data and annotations are stored directly in the sample. Test annotations are never sent to the model as examples.

The result is not an unbiased measure of extractor quality across the entire catalog.

## 1. Keywords

From the repository root:

```bash
.venv/bin/python -m experiments.feature_extraction.keywords.run
```

The runner uses a local, frozen copy of `extract_product`. It saves `products.json`, `summary.json`, and `manifest.json` in `keywords/results/baseline`. It evaluates the entire deterministic stage, separating the `keyword`, `parser`, `source_column`, `default`, and `derived_rule` sources. It reports coverage, accuracy of assigned values, and accuracy across all features, including breakdowns by category and feature. An unassigned value is not a correct answer.

Products excluded by keywords remain in the results of this stage with their reasons
for exclusion. They do not block the LLM comparison: the runner skips their calls and
records their count in `plan.json` as `keyword_excluded_products`. The manifest retains all
sample IDs in `product_ids` and the IDs of products scheduled for the LLM in `llm_product_ids`.
LLM stage metrics apply only to features of products passed to that stage.

The new runner does not use old predictions to generate new results. The LLM runner will not start until this stage has been completed.

## 2. LLM without references

Configurations: Flash-Lite 3.5 MINIMAL, LOW, MEDIUM, and Flash 3.8 LOW, each with LOW and MEDIUM media resolution. The LLM receives only features left unresolved in the saved keyword results. The copied definitions, response schema, system instruction, and all product images are retained. The variant without references removes only the reference examples and their introduction. Embeddings are not required.

The commands below show how to prepare and execute a run. A new experiment requires a new output directory and keyword results compatible with the current code. The saved `no_references` run has a historical code hash from before the embedding module was added, so the current runner will refuse to resume it.

First generate keyword results compatible with the current code in a new directory:

```bash
.venv/bin/python -m experiments.feature_extraction.keywords.run \
  --output experiments/feature_extraction/keywords/results/new_run
```

Prepare all prompts **without connecting to the API**:

```bash
.venv/bin/python -m experiments.feature_extraction.llm.run \
  --keywords experiments/feature_extraction/keywords/results/new_run \
  --output experiments/feature_extraction/llm/results/no_references_new_run
```

Subsequent paid execution requires an explicit `--execute`. Use the same keyword
and output directories to resume:

```bash
.venv/bin/python -m experiments.feature_extraction.llm.run \
  --keywords experiments/feature_extraction/keywords/results/new_run \
  --output experiments/feature_extraction/llm/results/no_references_new_run \
  --budget-usd 10 --execute
```

Choose unused directory names for a separate experiment.

The default is 1760 requests if every product has missing features. `--limit-per-category 1` prepares the same deterministic sample of 22 products across all configurations. Use a separate output directory for a pilot run. `--variants lite_medium` and `--resolutions MEDIUM` restrict the comparison. Available variant names are listed in `config/variants.json`.

Results include raw API responses, prompts, response and thinking token usage, cost, time, validation, assignments, and comparisons with annotations. All responses, including invalid ones, count toward the denominator when evaluating missing features. `unusable_product` and `out_of_category` may be structurally valid but receive no credit for features. Keyword assignments remain intact. Complete products are saved only after successful response validation.

## 3. Effect of references

After selecting a configuration, it can be run again with **two independent references**, retaining the dataset, settings, and keyword results. The saved experiment uses Flash-Lite 3.5 LOW / media MEDIUM (`lite_low_medium`).
For a new run, reuse the new keyword results prepared above and choose a new
output directory:

```bash
.venv/bin/python -m experiments.feature_extraction.llm.run \
  --variants lite_low --resolutions MEDIUM --references \
  --keywords experiments/feature_extraction/keywords/results/new_run \
  --output experiments/feature_extraction/llm/results/with_references_new_run \
  --budget-usd 10 --execute
```

References are retrieved from the bank in `dataset/references` using a local copy of the image/text similarity mechanism. Reference catalog metadata and the available embedding export were also copied to this directory. The bank does not grow to include tested products or their predictions. The runner rejects any overlap between the bank and the test sample. Missing or outdated embeddings cause an error before any requests; they are not generated automatically. The local export is complete: it contains image and text embeddings for 660 products (220 test products and 440 references), with 660 vectors per modality. They are generated by the standalone `embeddings/` module. The cost recorded in the export manifest is approximately USD 0.0823 and is separate from LLM costs.

Runs with compatible manifests can be compared as follows:

```bash
.venv/bin/python -m experiments.feature_extraction.llm.compare \
  experiments/feature_extraction/llm/results/no_references_new_run \
  experiments/feature_extraction/llm/results/with_references_new_run \
  --output experiments/feature_extraction/llm/results/comparison_new_run.csv
```

The comparison requires matching dataset and keyword result hashes and identical product IDs. The script recalculates the saved metrics and checks feature scoring. For the same variant name, it requires identical model configuration and target prompts: the system instruction, definitions, response schema, product data, and image contents. When comparing runs with references, it ignores only the explicit reference example block. A difference in the hash of the entire code produces a warning but does not block the export. Historical manifests remain unchanged.

A combined comparison of the saved runs is available in `llm/results/comparison.csv`.

The CSV includes configuration, reference usage, validity, missing-feature accuracy, coverage, mean category accuracy, cost, time, and tokens. The effect of references is compared only between rows with the same configuration.

## Saved results

- `keywords/results/baseline`: 220 products; the deterministic stage correctly assigned 923 of 2080 feature values (100% assignment accuracy, 44.38% coverage on the sample of 220 products).
- `llm/results/no_references`: eight configurations, each with 220 received responses; 1760 responses in total, of which 1758 passed validation. Five missing responses after transport errors were recovered through one-time retries. The original attempts and cost reservations remain in the history; see `retry_log.json` for details.
- `llm/results/with_references`: configuration `lite_low_medium`, 220 received responses, 219 pass validation.

LLM accuracy measures agreement with annotations across all **1157 feature values left unresolved after the deterministic stage**. If the entire response fails validation, all requested features for that product receive no credit. F1 is not currently calculated.

| Flash-Lite 3.5 LOW / media MEDIUM | Accuracy | LLM cost based on tokens |
|---|---:|---:|
| Without references | 89.11% | USD 0.376134 |
| With references | 87.81% | USD 0.532626 |

In this configuration, references reduced accuracy by 1.30 percentage points. The result does not demonstrate an improvement from references. Flash 3.8 LOW / media LOW achieved the highest accuracy without references: 91.01%. Detailed results without references are in `llm/results/no_references/REPORT.md`, `comparison.csv`, and `cost_breakdown.json`; results with references are in the corresponding `summary.json` and `products.json` files in `with_references`.

## Costs, resuming, and versioning

- The standard runner executes requests sequentially. When resuming the saved benchmark without references, up to four configurations were processed in parallel. The default is one attempt per product/configuration, with no automatic paid response repairs.
- `--budget-usd` is a shared limit for all configurations in the run directory, including retained reservations. The cost of the maximum output is reserved before each request. The limit may stop a run before its actual cost reaches the limit.
- Pricing is explicitly listed in `config/variants.json`; update it before a new run. The Flash 3.8 rate is promotional through December 31, 2026. Cost is calculated from token metadata, excluding VAT and embeddings; it is not read from an invoice.
- The manifest prevents changes to the dataset, annotations, code, settings, prompts, or images when resuming. Changes require a new directory. After changing the experiment code, regenerate the keyword results in a new directory as well. Changes to production code do not affect the experiment fingerprint.
- Completed responses are loaded from disk without additional charges. Invalid JSON is retained and scored as incorrect. Transport, authentication, or budget errors stop processing; calls with uncertain outcomes require inspection before resuming.

## Standalone scope

Algorithms and configuration resources are file copies, not symlinks. The copied prompt builder retains the mode without references. Only import connections, configuration locations, and loading of frozen metadata were modified. Production code remains unchanged.

Only the raw images referenced in the datasets are shared. The entire FashionGen dataset is not copied; moving the experiment requires these files and the `dataset` setting in the local configuration. Other requirements are the libraries in `requirements.txt` and Google Cloud authentication when using `--execute`. Running without references does not require embeddings. The local embedding export covers the entire test sample and reference bank.
