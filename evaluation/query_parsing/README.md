# Query parsing evaluation

This standalone evaluation runs only **full_qwen**. Jev 1.14 classifies each
query. For queries inside the catalog, Qwen 3.8 27B on Cerebras extracts filters,
brand, price and residual concepts with temperature 0 and reasoning effort
`none`. An outside prediction skips Qwen and returns empty filters and residuals.
Prompts, examples, schemas and feature definitions are local to this directory.

The 100 annotated queries in `test_100_seed42.csv` were sampled from the
experimental pool after excluding the previous 50 queries. The samples are
disjoint by text but share the same source. The runner checks uniqueness and
rejects overlap with few-shot examples.

From the repository root, install the dependencies and validate the sample offline.

```sh
.venv/bin/python -m pip install -r evaluation/query_parsing/requirements.txt
.venv/bin/python -m evaluation.query_parsing.run
```

For paid execution, set `TYPESAFE_API_KEY` and `CEREBRAS_API_KEY` in the
environment or the repository's `.env` file.

```sh
.venv/bin/python -m evaluation.query_parsing.run --execute
```

The runner saves each completed stage to `results/evaluation_100.json`.
A complete checkpoint, including the published one, reuses all responses and
recalculates the metrics without API requests. To start a new measurement,
preserve the existing file elsewhere first. A mismatched checkpoint is rejected.
The USD 1 budget applies to Jev only. Qwen costs are reported separately.
Warmup calls are excluded from per-query metrics.
