# Search and ranking integration notes

These checks cover the ranking code from main at a85bdf9be0 and the parser results in this PR. Resolve the first three items before relying on search results or rerunning the ranking evaluation.

## 1. Translate parser filters at the search boundary

Update [parser_adapter.py](product_search/parser_adapter.py) using the [parser rules](docs/query_parsing/rules.md). Keep the internal condition tree and its SQL operators.

| Parser output | Conversion in product_search |
| --- | --- |
| `contains_exactly` | Map to `match="exact"` as for the old `equals_set`. Apply to colors, main composition and lining composition. |
| `contains_only_one_of` | Replace the colors-only `equals_any_set` branch with an OR of exact singleton conditions on the input feature. Apply to the same three features. |
| Price `min` and `max` | Translate to inclusive `gte` and `lte` before calling conditions.validate. Keep the existing expansion of `around`. |

For example, “black or white dress” allows solid black or solid white and excludes a black-and-white dress. “Cotton or linen” excludes cotton-linen blends. Test both cases and inclusive price endpoints in [test_parser_adapter.py](product_search/tests/test_parser_adapter.py). Keep exclusions as separate conditions combined with AND.

In [ranking/hybrid.py](ranking/hybrid.py), add the two new positive operators to `POSITIVE` so `asks_colour` selects the intended image weight. Keep `contains_none` negative. Update [test_bank.py](ranking/tests/test_bank.py). In [llm_parser.py](product_search/llm_parser.py), replace the stale `full_qwen` display name and fallback with `two_stage_loose_qwen`. The existing `parse_query(query, include_meta=True)` call still works.

**Offline regression check.** Replay each non-null category and its `two_stage_loose_qwen.filters` through `parser_adapter.to_condition`. The current adapter rejects 37 of 88 rows in [experiments](experiments/query_parsing/results/benchmark_two_stage_loose_qwen.json) and 78 of 175 in [evaluation](evaluation/query_parsing/results/benchmark_all.json). First failures across both files were 94 exact sets, 12 alternatives and 9 price filters. Verify all 263 conversions after updating the adapter. Use synthetic cases for SQL semantics.

## 2. Restore the ranking benchmark input

[benchmark_queries.py](product_search/benchmark_queries.py) still scans the removed `experiments/query_parsing/benchmark/queries` directory. This silently leaves `ROWS` empty. It affects ranking evaluation, reporting and the exclusion of held-out phrases and queries during offline preparation.

- For the current experiment, read [datasets](experiments/query_parsing/benchmark/datasets) with 46 rows each in en_simple.csv and en_complex.csv. Columns are `query`, `expected_output` (JSON) and `source`. Handle null categories. Fail explicitly on an empty input.
- Keep the 184 parser evaluation rows held out. Decide whether to freeze the previous ranking benchmark separately for historical comparisons. Switching datasets changes query IDs, eligible examples and dev/test membership of the overall sample. Check coverage against saved judgments before comparing scores.
- Test real file discovery as well as the in-memory CSV fixture in [test_benchmark_queries.py](product_search/tests/test_benchmark_queries.py).

## 3. Repair offline candidate generation

[concept_candidates.py](ranking/offline/concept_candidates.py) imports `KEYWORDS` from [export_query_candidates.py](dataset_preparation/amazon_esci/export_query_candidates.py). That import now breaks phrase_bank and its tests. The exporter provides `TERMS` by language and `match_keywords` for clothing detection. Ranking needs category-specific regular expressions. Keep that mapping in ranking or rebuild it from the previous mapping with explicit category tests. A direct rename to TERMS would supply the wrong keys and value types.

## 4. Refreshing the catalog

The existing pilot can still use its saved files. For a fresh catalog, [ranking/common.py](ranking/common.py) defaults to `data/processed/fashiongen/pilot_9922`. Supply the new products.parquet and matching text and image embeddings separately. Production feature extraction no longer builds embeddings or writes a separate keywords.parquet. Preserve the `status == "ready"` check in [prepare.py](product_search/prepare.py) because rejected products can retain keyword values. Check ID coverage and rebuild the search index and SQLite database together before switching catalogs.

## Test environment

Run `python run_tests.py` with Python 3.11+ for the ranking integration tests, or replace TestCase.enterContext with a Python 3.10-compatible cleanup. On Python 3.10 the merged runner reported eight enterContext errors plus the phrase_bank import error above. No paid calls are required for these checks.
