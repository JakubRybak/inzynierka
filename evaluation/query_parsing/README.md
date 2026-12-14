# Query parsing evaluation

A standalone physical copy of the parser from `experiments/query_parsing`, with schemas and feature definitions copied from `feature_extraction/`. Sources and hashes are recorded in `snapshot.json`. The runtime does not import code or prompts from these directories; only API authentication from the root `.env` or environment variables and Python libraries are shared.

The method is fixed in `run.py`: **full_qwen**, which classifies the category using Jev 1.14, then extracts filters and residual using Qwen 3.8 27B on Cerebras, with temperature 0 and reasoning_effort none. Other implementations are retained in the source copy for compatibility; the evaluation runner does not execute them.

The `test_100_seed42.csv` dataset contains 100 queries sampled from the old pool, excluding the previous 50. It is a disjoint text sample, not a newly written dataset independent of earlier development. Expected responses come from the experimental pool. Neither they nor the prompts are changed after reviewing the results. Pre-execution checks reject overlap with few-shot examples.

```bash
# Validate and freeze inputs, without API calls
.venv/bin/python -m evaluation.query_parsing.run
# Paid execution; checkpoint after each query
.venv/bin/python -m evaluation.query_parsing.run --execute
```

Results are in `results/evaluation_100.json`, and the code, prompt, and dataset hashes are in `results/manifest.json`. Resuming reuses saved stages. The USD 1 limit in the copied runner applies to the Jev client; Qwen cost is reported separately and is not covered by this limit. Clients also warm up connections, and the cost of this is excluded from query metrics. Extraction code and prompts remain as in the sources, except for schema and definition locations in `core/catalog.py`.
