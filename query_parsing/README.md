# Query parsing

Jev 1.14 via the TypeSafe System One API with zstd compression selects one of 22 categories. For a supported category, Qwen 3.8 27B via Cerebras returns filters, including brand and price, and a list of query fragments for ranking in a single call. Qwen uses a strict JSON schema, and the parser validates the response against the catalog.

Set `TYPESAFE_API_KEY` and `CEREBRAS_API_KEY` as environment variables or in a local `.env` file at the repository root. The package requires Python 3.10+, `requests`, `PyYAML`, and `typesafe-sdk[zstd]`.

```bash
python -m query_parsing "black Nike T-shirt under 40 for travel"
```

```python
from query_parsing import parse_query

result = parse_query("black Nike T-shirt under 40 for travel")
```

The result contains `category`, `filters`, and `residual`. Jev may return a category outside the catalog. In that case, `category` is `null`, both lists are empty, and parsing ends after the first call. The `--meta` CLI option or `include_meta=True` in Python adds timings and an estimated cost.
