# Ranking experiments

Offline evaluation of the rankings of the search page (`search_ui/`). Without `--execute` every script only prints
its plan and a cost estimate. Outputs go to `data/`, which git ignores: the runs and the judge's grades were paid for
and stay local.

## Scripts

| script | what it does |
| --- | --- |
| `judge.py`, `judge_system.txt` | Gemini 3.5 Flash-Lite grades (query, product) pairs 0-3 from the query, the product text and its main photo, never seeing the ranking |
| `human_check.py` | 100 dev pairs, 25 per judge grade, graded blind on a page or by a chat model from a PDF; agreement with the judge |
| `evaluate.py`, `baselines.py` | development on the dev queries of the benchmark: rankings, baselines, nDCG@10, MRR, P@1 with bootstrap intervals |
| `weights.py` | the hybrid formula without each of its parts, with equal weights and with fitted weights |
| `negation.py`, `negation_examples.ipynb` | negated phrases ("dress without lace") on 65 generated queries, against subtracting embeddings |
| `second_stage.py` | variants of the second stage on dev: Jev with text and photo, text only or photo only, 30 or 10 products, Claude Haiku in its place |
| `catalogue_queries.py`, `catalogue_queries/` | 440 test queries (10 English and 10 Polish per category) written by a chat model from the assortment (`prompt.md`) |
| `final.py` | the final evaluation of the frozen ranking: parse, run, judge, latency, terms, report |
| `shade_judge.py` | the order of colour shades: a blind pairwise judge of two photos, compatibility@10 and the share of pairs with the closer shade higher |
| `attribute_judge.py` | each part of hybrid on its own: occasion, style or season, detail and negation, judged product by product |
| `cache.py` | the query embeddings on disk (`data/embeddings.sqlite`), so that reruns make no embedding calls |
| `concept_scores.ipynb`, `results.ipynb` | review of the concept scores and of the dev results |
| `test_baselines.py`, `test_metrics.py` | unit tests of the baselines and the metrics |

The final evaluation, in order:

```bash
python experiments/ranking/final.py parse --execute              # the real parser on the test queries
python experiments/ranking/final.py run --split test --execute   # top 10 of every ranking
python experiments/ranking/final.py judge --execute              # grades of the new pairs
python experiments/ranking/final.py latency --execute            # 50 catalogue queries one at a time
python experiments/ranking/final.py terms                        # what each query asks for
python experiments/ranking/final.py report                       # data/final_report.md
```

## Results

Test queries unless marked. nDCG@10 against the judge:

| set | random | combined | hybrid | hybrid_jev_vision | sentences_jev_vision |
| --- | ---: | ---: | ---: | ---: | ---: |
| benchmark, reviewed parses (320) | 0.593 | 0.854 | 0.873 | 0.918 | 0.931 |
| catalogue, real parser (412) | 0.629 | 0.895 | 0.902 | 0.948 | 0.958 |

- With the real parser instead of the reviewed parses, hybrid_jev_vision on the benchmark loses 0.013
  [-0.028, +0.001]; the parser gives the reviewed category for 322 of 326 queries.
- One search (hybrid_jev_vision, real parser): p50 1.25 s, p95 1.62 s; about $0.0027 ($0.0019 the parser, $0.0009
  Jev).
- The judge: on the 100 pairs of `human_check.py`, Claude models agree with it with quadratic kappa 0.77-0.85.

Each part of hybrid, by a blind judge outside the Gemini family (Claude Haiku 5.5):

| measure | combined | hybrid | hybrid_jev_vision |
| --- | ---: | ---: | ---: |
| closer shade higher, 38 shade queries | 0.59 | 0.71 | 0.70 |
| top 10 that suits the occasion, style or season, 196 queries | 0.609 | 0.632 | 0.651 |
| top 10 with the asked detail, 169 queries | 0.509 | 0.509 | 0.549 |
| top 10 with the excluded detail, 65 negation queries (dev) | 0.488 | 0.123 | 0.045 |

On 100 blind pairs of the shade judge, a person chose the same photo in 28 of the 30 pairs where both chose one; in
half of the pairs the judge decided, the person saw no difference.

Second stage on the 311 dev queries (nDCG@10, time of the call p50, cost per search): Jev with text and photo on the
first 30, as the page runs it, 0.870, 472 ms, $0.00086; text only 0.865, 298 ms, $0.00032; the first 10 only 0.843;
photo only 0.832; Claude Haiku 5.5 0.836, 1.9 s.
