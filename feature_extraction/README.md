# Product feature extraction

Keyword rules and Gemini complete the fixed product taxonomy. Keyword rules, LLM
definitions and output validation cover all 22 categories. `extraction.yaml`
sets the dataset and categories. The default categories are T-shirts, Dresses, and
Tank tops & Camisoles. The reference file contains 20 reviewed products per category.
Select the products explicitly before running extraction or building embeddings.

## Layout

- `run.py` exposes the extraction command and `pipeline.py` manages the job.
- `schema/` defines category features, allowed values, single/multi choice and constraints.
- `keywords/` contains only matching/parsing instructions and their YAML definitions.
- `validation.py` validates feature values and dependencies for all extraction methods.
- `config_io.py` reads YAML safely and rejects duplicate keys.
- `llm/` contains the Vertex client, prompt builder, response validation and reference retrieval.
- `llm/prompts/system.txt`, `common.json` and `categories/*.json` are prompt sources.
- `embeddings/` builds separate main-image and description embeddings.
- `docs/extraction_rules/` documents the extraction rules; `reference/` holds manual labels.
- `artifacts/` holds local generated datasets, embedding caches, requests and run logs.
- `tests/` contains offline regression tests.

The source taxonomy is documented in [categories_and_features.md](../docs/catalog/categories_and_features.md).
Processed products and images stay at `data/processed/fashiongen/`.

## Category-specific prompt definitions

`llm/prompts/common.json` defines `colors` and `pattern` once for all categories.
`llm/prompts/categories/*.json` contains one file per category, with a `category`
name and a `features` dictionary. Each feature has an `instruction` and label
descriptions under `values`. For example, T-shirts and Dresses each define
`neckline` independently. The system instruction is shared across categories.

Category-specific definitions take precedence over common definitions for the
entire feature. A category can override a shared feature by defining its complete
instruction and values locally. Otherwise, changes to `common.json` apply to
every category using that feature. Gender is assigned from the dataset and has no
LLM prompt definition. Run fingerprints include JSON files in category subfolders.

The builder selects the category first, then includes only unresolved features.
Allowed labels come from `schema/common.yaml` and `schema/categories/*.yaml` and must
all have descriptions in that category's prompt definition. An unsupported
category or a missing feature definition raises an error. To add an LLM category,
add its feature definitions explicitly and enable it in the extraction config.

For matching features, category-specific entries use the same wording and label
descriptions. Polos has colors, pattern, sleeve length and fit. Bodysuits adds
neckline and shoulder construction/strap width to colors, pattern and sleeve
length. Skirts has colors, pattern, skirt silhouette, skirt type and rise. Skirt
length is assigned exclusively from `original_category`; it is never an LLM task.

Sweaters reuse the existing colors, pattern, sleeve length, fit and top-length
wording. Hood presence is defined per category. Neckline labels follow each
category's schema; Hoodies & Zipups has no neckline feature. Closure type is
LLM-only and single choice: Pullover/Zip/Half-Zip/Other for Hoodies & Zipups and
Button/Open Front/Other for Cardigans. Knit Sweaters and Sweatshirts have no
closure feature. Half-Zip includes quarter-zip; cardigan zippers map to Other.
The 80 Sweaters references include 10 Men and 10 Women per category. Existing
keyword assignments are preserved, and missing features were assigned by Codex
from catalog descriptions and images, with `source: manual` metadata. These
references are marked `user_verified: false`; they are not independent human gold.

Pants, Shorts, Shirts, Blouses and Jackets & Coats reuse existing wording where a
feature already exists: sleeve length, fit and length from T-shirts, neckline from
Dresses and rise labels from Skirts. Shirts and Blouses add a shirt-tail note to length,
and Shorts shares fit, rise and waistband type with Pants. Their 240 references keep
keyword assignments; missing features were assigned by Claude from catalog descriptions
and images, with `source: manual` metadata. They are also marked `user_verified: false`.

The composition is added to the target and reference payloads only when `insulation` is
requested, because fill materials are often stated nowhere else.

## Shared feature schema and keyword rules

`schema/common.yaml` defines shared features; `schema/categories/*.yaml` lists the
complete, ordered feature set for each category and references shared definitions
with `use`. Each feature declares `type` (`single_choice`, `multi_choice` or
`composition`) and `values`. Multi choice also declares `max_items` and
`exclusive_values`; compositions declare `total`, `tolerance` and optional scalar
`special_values` such as `Unlined` and `Unknown`. `value_dependency` defines an
if-and-only-if relation between single-choice values, including strap width.
`on_unresolved: exclude` declares an exclusion policy independently of the extractor.

The LLM response builder and the shared validator read this schema directly.
They do not import keyword configurations or infer types from keyword strategies.
For example, `closure_type` has no keyword rule: it is multi choice in Jackets &
Coats, but single choice in Hoodies & Zipups and Cardigans.

`keywords/definitions/` contains only extraction instructions: input columns,
phrases, source mappings, matching strategies, composition sections and fallbacks.
`main_section_patterns` optionally matches complete normalized section labels with
regular expressions; lining accepts `lining [0-9]+`, including numbers above 4.
There is no `llm` strategy, no empty keyword lists, and no duplicate allowed-value
or cardinality declarations. A feature with no keyword rule remains `undefined`
unless its schema dependency derives the value. It can then be completed by the
LLM if that category has prompt definitions. The metadata field `strategy` is
`null` when no keyword rule exists; its source is `derived_rule` if a dependency
assigned the value, otherwise `null` until another extractor fills it.

For example:

```yaml
# schema/categories/<category>.yaml
closure_type:
  type: multi_choice
  values: [Zip, Button, Press-Stud, Double-Breasted, Belted, Open Front, Other]
  max_items: 5
  exclusive_values: [Open Front, Other]
```

No corresponding keyword entry is needed. The keyword loader validates all rule
outputs against the schema, including mappings, defaults and fallback values.
`validation.py` checks actual scalar/list/composition values and dependencies;
`llm/validation.py` additionally checks response status, requested keys and reasons.

## Install and configure

Run from the repository root with Python 3.10 or newer:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r feature_extraction/requirements.txt
```

Create the environment only on first setup; activate the existing environment
on later runs.

For paid calls, install the Google Cloud CLI and configure Application Default
Credentials for the project selected in `extraction.yaml`:

```sh
gcloud auth application-default login
gcloud auth application-default set-quota-project YOUR_PROJECT_ID
```

The account needs permission to call Vertex AI in that project. Replace
`YOUR_PROJECT_ID` with the configured project ID.

Edit `feature_extraction/extraction.yaml` to select the dataset, category
scope, sample, references, embeddings, model, Vertex project, generation settings,
timeouts, retry policy and estimated USD budgets. Relative paths resolve against
the repository root. A custom config file can be passed with `--config`.

Set `selection` in the configuration or pass `--selection CSV` to choose a sample.
Pass `--all-products` to process every product in the configured categories.
The loader supports train and validation manifests and rejects duplicate IDs.
Current extraction outputs combine selected splits in a single dataset and do
not retain a split column. The reference bank is shared across selected splits.
Generated outputs retain `brand`, `section`, `category`, `features`,
`feature_metadata`, `status`, and `exclusion_reasons`, plus LLM status and provenance.

## Commands

Use one command to prepare embeddings and run feature extraction for the same
product selection and references:

```sh
python -m feature_extraction.run --config PATH --run-name sample --build-embeddings
python -m feature_extraction.run --config PATH --run-name sample --build-embeddings --execute
```

Without `--execute`, the command reports missing vectors and stops if any are
needed. With a complete cache it prepares the export and inference requests
locally. With `--execute`, it computes missing vectors and runs inference using
their respective budget guards. Add `--mode batch --batch-size N` to use the batch
backend with a configured bucket. The same `--limit` applies to both stages.

This option keeps the shared embedding cache and writes a separate export under
`artifacts/runs/<run_name>/embeddings/`. Use the same command to resume. Once
the extraction configuration has been saved, the run reuses its export and
existing inference state.

Keyword-only extraction for an explicit sample:

```sh
python -m feature_extraction.run --selection PATH_TO_SELECTION.csv --stage keywords --run-name keywords_sample
```

Prepare prompts for all selected products with existing embeddings:

```sh
python -m feature_extraction.run --selection PATH_TO_SELECTION.csv --run-name extraction_sample
```

This mode makes no API calls. It saves keyword results, prompt previews and the
initial manual records. Its summary reports planned calls and `complete: false`.
For a new run, preparation uses the manual bank. When resuming, previously saved
ready results can also enter the bank. A paid sequential run extends the bank
after each valid result and may select different examples later.

Execute the same run only after reviewing its configuration and budget:

```sh
python -m feature_extraction.run --selection PATH_TO_SELECTION.csv --run-name extraction_sample --execute
```

The `--stage llm` command also computes keyword inputs before completing missing
features. `--stage all` is the default. `--limit N` restricts the selected product
list for a new run. Use the same inputs and limit when resuming a run.

Inspect the embedding cache offline:

```sh
python -m feature_extraction.embeddings.build --selection PATH_TO_SELECTION.csv
```

Compute missing vectors with explicit paid execution:

```sh
python -m feature_extraction.embeddings.build --selection PATH_TO_SELECTION.csv --execute
```

Embeddings use the first source image (`id_gridfs_1`) and, separately, the verbatim
product description. Manual references are always included in embedding inputs.
Choose a new embedding folder when changing the model or input recipe.

## Run files and resuming

Runs are stored under the configured `artifacts` directory in `runs/<run_name>/`.
The default is `feature_extraction/artifacts/runs/<run_name>/`.

| File | Keyword-only stage | LLM preparation or execution |
| --- | --- | --- |
| `config.json` | Settings, selected IDs and fingerprint | Settings, selected IDs and fingerprint |
| `keywords.jsonl` | All selected keyword results, including exclusions | Same keyword inputs |
| `products.jsonl`, `products.parquet` | All selected keyword records | Saved records only; preparation may contain just manual, excluded or keyword-complete records |
| `requests/*_prompt.json` | — | Prompt for each prepared product |
| `requests/*_attempt_*.json` | — | Paid attempt journals with responses, usage, costs and status |
| `reference_bank.jsonl` | — | Current bank of complete examples |
| `summary.json` | Keyword counts and statuses | Progress, bank size and estimated cost |

Parquet is written when at least one result record exists. Use a distinct run
name for keyword-only exploration once a run has prepared LLM requests.

Reusing a run name resumes saved products. A completed API response saved before
an interruption can be replayed locally. Changed source evidence, code, configuration,
references, shared schemas or existing embedding exports require a new run name. JSONL and Parquet
files are each written through temporary files, with JSONL serving as the resume source.

Paid inference requires `--execute` and Application Default Credentials for the
configured GCP project. Model API credentials are obtained through google-auth.
Online HTTP 429 responses have bounded retries. Confirmed HTTP rejections release
their cost reservations and allow resuming with the same command, including
during embedding preparation. Uncertain transport outcomes and server failures
keep their cost reservations for inspection. A saved successful online response
can be replayed after an interruption before parsing. Increase `api.budget_usd`
to resume after reaching the online budget limit.

Structured output requests only missing features. Existing keyword values remain
immutable. A parsed response rejected by the local feature validator is saved as
`needs_review` with `product_status: processing_error`. A valid response reporting
`out_of_category` or `unusable_product` is also saved as `needs_review`, preserving
the model's reason and the features assigned before the call. `outside_schema`
leaves the product `pending`.

Transport failures, exhausted HTTP retries, malformed JSON, missing usage, and
incomplete output such as `MAX_TOKENS` stop the run. Attempt journals preserve the
response or error for inspection; these failures do not automatically produce a
`needs_review` product record. Input/configuration errors and budget limits also
stop execution. Resume after inspecting the saved state.

A complete, valid `ready` product with the required image poses can join the bank.
`ready` means schema and dependency validation passed; it is not a manual accuracy label.

## Online and batch inference

Online inference is the default and sends one product at a time. Batch inference
uses the same prompts, structured output, keyword protection and product exports.
Set `batch.bucket` in the extraction config to an existing private Cloud Storage
bucket. The caller must be able to upload and read objects, and the Vertex AI
service agent must be able to read batch inputs and write outputs there.

```sh
# Online, with an explicit product selection
python -m feature_extraction.run --selection PATH_TO_SELECTION.csv --run-name online-pilot --mode online --execute

# One Vertex job for a small sample
python -m feature_extraction.run --selection PATH_TO_SELECTION.csv --run-name batch-smoke --mode batch --limit 5 --execute

# Entire catalog in adaptive batches, after configuring embeddings and budget
python -m feature_extraction.run --run-name batch-catalog --mode batch --all-products --all-categories --execute
```

Omit `--execute` to prepare the first outstanding part locally, without
uploading data or calling Vertex. See `summary.json` for the planned request
count and reservation. The full catalog requires image and text embeddings for all selected
products and manual references. To prepare embeddings for the same scope, use a
config with all required categories and explicitly pass `--all-products` with
`python -m feature_extraction.embeddings.build --config PATH --all-products`.

Without `--batch-size`, each new job uses the current total number of reference
products to determine its request limit.

| References in the bank | Maximum requests per job |
| ---: | ---: |
| 0–499 | 50 |
| 500–999 | 100 |
| 1,000–1,999 | 200 |
| 2,000–4,999 | 500 |
| 5,000–9,999 | 1,000 |
| 10,000–19,999 | 2,000 |
| 20,000 or more | 5,000 |

Pass `--batch-size N` to use a fixed limit. Both modes count products requiring
Gemini after keyword processing and seed reuse. The next job is prepared after
the current job's eligible `ready` products enter the bank.

Batch manifests, input JSONL and job IDs live under
`artifacts/runs/<run-name>/batch/`. Re-run the same command to resume the
current job by its saved ID. An ambiguous submission is looked up in Vertex
before any further progress. If a unique match cannot be found, the run stops
for inspection. After an explicit HTTP 400, 401, 403, 404 or 429 rejection,
re-run the command once the cause is resolved. Per-product errors in returned output are
saved as `needs_review`. For a partial job, the run saves the available rows
and stops. If Vertex confirms that the returned rows account for every processed
request, resume submits only the outstanding products. This includes an
unsuccessful job with zero processed requests and no output. If the count is
missing or the output is incomplete, resume checks the saved job again. Both
modes write `products.jsonl` and `products.parquet` to the run folder.

Batch uses its own token rates and budget. Before submission, it reserves the
configured input token allowance and maximum output tokens per request at those
rates. This is a planning estimate, including a conservative output allowance.
After collection, the reservation is replaced by usage estimates where Vertex
reports usage. A budget or polling interval change can be used to resume the
same batch run. With the checked-in settings, 200 requests reserve about
$8.79, above the default $5 budget. The full 900-product pilot in one job
reserves about $36.93 for 840 requests. Check a dry run and set
`batch.budget_usd` to cover the next reservation plus usage already recorded
for the run, or choose a smaller part size before starting it. Cloud Storage
charges are separate.

## Preserved data

Existing embeddings are in `artifacts/embeddings/`. The original 900 annotated
products are in `artifacts/runs/pilot_900_original/products.jsonl` and `.parquet`.
Historical prompts, calls and summaries are in `artifacts/runs/legacy/`.
The original keyword outputs are in `artifacts/runs/keywords_original/`.
These files keep their historical provenance unchanged.

The previous `poc/` and `extraction/` trees were moved into the local ignored backup
`archive/extraction_clean_previous/`. That backup also preserves unrelated query/UI
experiments and local model files. Generated artifacts and the backup are ignored
by Git. Keep a separate copy when transferring the project to another machine.

## Offline verification

```sh
python -m unittest discover -s feature_extraction/tests -v
```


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
