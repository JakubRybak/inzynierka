# Product feature extraction

Keyword rules and Gemini complete the fixed product taxonomy. Keyword rules, LLM
definitions and output validation cover all 22 categories. `extraction.yaml`
sets the dataset and categories. The default categories are T-shirts, Dresses, and
Tank tops & Camisoles. Each LLM request uses only the target product.
Select the products explicitly before running extraction or building embeddings.

## Layout

- `run.py` exposes the extraction command and `pipeline.py` manages the job.
- `schema/` defines category features, allowed values, single/multi choice and constraints.
- `keywords/` contains only matching/parsing instructions and their YAML definitions.
- `validation.py` validates feature values and dependencies for all extraction methods.
- `config_io.py` reads YAML safely and rejects duplicate keys.
- `llm/` contains the Vertex client, prompt builder, response validation.
- `llm/prompts/system.txt`, `common.json` and `categories/*.json` are prompt sources.
- `embeddings/` builds separate main-image and description embeddings.
- `docs/extraction_rules/` documents the extraction rules.
  `reference/` holds historical manual annotations, unused by extraction.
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


Pants, Shorts, Shirts, Blouses and Jackets & Coats reuse existing wording where a
feature already exists: sleeve length, fit and length from T-shirts, neckline from
Dresses and rise labels from Skirts. Shirts and Blouses add a shirt-tail note to length,
and Shorts shares fit, rise and waistband type with Pants.

The composition is added to the target payload only when `insulation` is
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

Edit `feature_extraction/extraction.yaml` to select the dataset, categories, model,
Vertex project and budget. Set `batch.bucket` to an existing Cloud Storage bucket;
the caller and Vertex service agent need access to its inputs and outputs.

## Run extraction

Select products explicitly with `--selection CSV` or `--all-products`.
The selection CSV must contain a `product_id` column. Use `--all-categories`
with `--all-products` to include all supported categories.

```sh
# Preview one batch without paid API calls
python -m feature_extraction.run --selection PATH_TO_SELECTION.csv --run-name preview

# Execute one batch for all selected products requiring LLM features
python -m feature_extraction.run --all-products --all-categories --run-name catalog --execute

# Keyword extraction only
python -m feature_extraction.run --selection PATH_TO_SELECTION.csv --run-name keywords --stage keywords

# Optional online inference for debugging
python -m feature_extraction.run --selection PATH_TO_SELECTION.csv --run-name online-smoke --mode online --limit 5 --execute
```

Batch is the default mode. All unresolved products go into a single Vertex job
under `batch/000001/`. Products completed or excluded by keyword rules are saved
without an LLM request. One batch contains separate requests per product; it does
not combine the catalog into a single prompt. There is no `--batch-size` option,
adaptive sizing, reference retrieval, growing bank, or dependency between responses
and later prompts. Manual annotations do not replace extraction results.

Only the target name, description and images are sent, with composition included
when insulation is requested. Prompts request only features unresolved by rules.
Response validation, merging, request identity, budget guards and JSONL/Parquet
exports remain in place.

Re-run the same command and run name to resume the same job. A saved manifest and
job identity prevent duplicate submission. Returned rows are preserved even when
results are incomplete; resume reads the same job again. No additional job is
created automatically for missing rows. A terminal job with permanently missing
rows requires inspection and an explicitly selected new run for recovery.

The full job reservation must fit `batch.budget_usd` before submission. Adjust the
budget or polling interval while resuming; changed inputs, prompts or extraction
configuration require a new run name. Runs created with references require new
run names after this change.

## Outputs

Outputs live under `artifacts/runs/<run-name>/`:

| File | Content |
| --- | --- |
| `config.json` | Input fingerprint and run configuration |
| `keywords.jsonl` | Initial rule extraction |
| `products.jsonl`, `products.parquet` | Merged product records |
| `summary.json` | Progress, statuses and accounted cost |
| `batch/000001/` | Single job inputs, manifest and durable job state |
| `requests/` | Online prompt and attempt records, when online mode is used |

No reference bank or neighbor metadata is written. Historical annotations and
embedding caches are retained on disk. Embeddings are independent optional tooling
(`python -m feature_extraction.embeddings.build`), operate only on selected products,
and are neither built nor loaded by extraction. `--build-embeddings` was removed.

Run offline regression tests with:

```sh
python -m unittest discover -s feature_extraction/tests -v
```
