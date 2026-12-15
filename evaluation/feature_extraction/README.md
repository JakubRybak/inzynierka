# Feature extraction evaluation dataset

`dataset/products.json` contains **220 products, 10 for each of the 22 categories**, with a complete set of 2080 feature values. The `product` record contains the title, description, raw composition, gender, category, and paths to all images. The `annotation` record contains independently assigned labels, notes, and paths to the two views inspected (the first and third, or the last available view).

## Input data

Like the experiments, the runner loads the existing `dataset/products.json` through
`shared.common.load_dataset`. It checks ID uniqueness, dataset size (220 products,
10 per category), annotation identity consistency, and completeness of feature names against
the schema. It does not sample or replace products, nor does it check before extraction
whether composition is parseable or a product will pass the keyword stage.

The file preserves exactly the existing evaluation products, source data, and annotations.
Results apply to this dataset and are not an unbiased measure of system quality
across the entire catalog.

Composition is analyzed during actual keyword extraction, using the same
rules as in the experiments. A product rejected by the extractor remains in
`keywords/products.json` with `exclusion_reasons` and increments the `excluded` count.
It is not passed to the LLM; in `combined/products.json`, it retains the `excluded` status,
and its final features receive no credit.

## Annotations

Labels and substantive notes are in `annotation.features` and
`annotation.notes` of each record in `dataset/products.json`.

Label definitions are physical copies of the contracts (`schema/`) and descriptions
(`annotation_definitions/`) from the experimental dataset. Images remain
in `data/processed/fashiongen`. The evaluation runtime does not import production
or experimental code.

## Running the evaluation

An independent copy of the code is in `keywords/`, `llm/`, and `shared/`. Source file hashes and the commit are recorded in `code_snapshot.json`. The configuration in `config/extraction.json` was copied from the saved `lite_low_medium` experiment: Gemini 3.5 Flash-Lite, thinking LOW, media resolution MEDIUM, temperature 0, no references, and a maximum of 32768 output tokens (including thinking). The client, rules, prompts, response schema, and validation are physical copies; changes to production or experiments do not change the evaluation.

```bash
# Run and evaluate keywords, save LLM prompts; no API connection
.venv/bin/python -m evaluation.feature_extraction.run

# Keywords followed by paid completion of missing features only
.venv/bin/python -m evaluation.feature_extraction.run --execute

# A different new results directory and a limit for the entire run, including reservations
.venv/bin/python -m evaluation.feature_extraction.run \
  --output evaluation/feature_extraction/results/new_run \
  --budget-usd 2 --execute

# Offline tests; test results are written only to temporary directories
.venv/bin/python -m unittest evaluation.feature_extraction.tests.test_pipeline
```

The default directory is `results/lite_low_medium_unified`. The original
`results/lite_low_medium` run predates the unified image paths and is retained
for comparison. Start a fresh run with the new dataset fingerprint. Each run contains:

- `manifest.json`: hashes of the dataset, annotations, code, prompts, images, and rule predictions, plus configuration and budget. Changes to these inputs block resuming; retain the old run and select a new directory.
- `keywords/products.json` and `keywords/summary.json`: predictions, assignment sources, rule accuracy, and coverage. Results are not used to change annotations.
- `llm/prompts/` and `llm/requests/`: exact prompts and a persistent record of every API attempt, response, tokens, and cost.
- `llm/products.json` and `llm/summary.json`: evaluation of only the features missing after keywords; counts of received and valid responses, accuracy, F1, and costs.
- `combined/products.json` and `combined/summary.json`: features after both stages and evaluation of all features, including keyword errors. The LLM does not overwrite previously determined values.
- `summary.json` and `REPORT.md`: a combined summary, generated after the LLM phase runs, including on interruption or error. An incomplete run has `complete: false`.

After an invalid LLM response, rule assignments are retained and missing features receive no credit. A structurally valid product-level refusal (`out_of_category`, `unusable_product`) means the product has no final features. Calls with unresolved outcomes remain in the history with a cost reservation. There are no automatic paid repairs or retries for transport errors or invalid responses. When resuming, successfully completed calls are reused from disk without additional charges. `complete` means all scheduled products have been processed, rather than a valid response having been received for each; separate counters show missing responses and validation errors.

The default limit is USD 2. Reservations account for maximum output, so they may stop a run before actual usage reaches USD 2. Cost known from tokens is reported separately from reservations for calls with uncertain costs. Prices come from the frozen experiment configuration and are not read from an invoice.

### Metric definitions

Feature accuracy requires an exact match: lists are compared as sets, and material composition percentages have a tolerance of less than 0.01 percentage points for each value. The report shows accuracy across all requested features, accuracy conditional on assignment, and coverage.

F1 splits list values into labels. Macro-F1 is the mean across features of the macro-F1 calculated for classes present in each feature's annotations. Weighted F1 is the mean across features of the F1 weighted by class frequency. Label micro-F1 aggregates TP/FP/FN across all labels. `outside_schema` is an incorrect predicted label (FP and FN for the missing correct value), while a missing value adds only FN. Composition percentage mappings are excluded from F1 and evaluated using accuracy. The number of mappings omitted from F1 is explicitly reported. These definitions match the Flash-Lite variant comparison calculations; the scope of evaluated features differs between stages, so their F1 results are not directly interchangeable.

Offline tests verify the code using all 220 products and simulated responses.
