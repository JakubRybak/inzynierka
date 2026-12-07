# Final evaluation of the ranking

The ranking frozen on 2026-12-04, measured once on test queries it was not tuned on. Without `--execute` every script
only prints its plan and a cost estimate. The runs and the grades are kept with those of the dev experiments in
`experiments/ranking/data/`, out of git; the reports are in `results/`.

```bash
python evaluation/ranking/final.py parse --execute              # the real parser on the test queries
python evaluation/ranking/final.py run --split test --execute   # top 10 of every ranking
python evaluation/ranking/final.py judge --execute              # grades of the new pairs
python evaluation/ranking/final.py latency --execute            # 50 catalogue queries one at a time
python evaluation/ranking/final.py terms                        # what each query asks for
python evaluation/ranking/final.py report                       # results/final_report.md
```

## Test sets

- **benchmark**: the test queries of the query parsing benchmark with a category, a residual and at least 2
  candidates, with their reviewed parses, so that the ranking is measured alone;
- **benchmark_parser**: the same queries read by the real parser, for what the parser's mistakes cost;
- **catalogue**: 440 queries, 10 English and 10 Polish per category, read by the real parser: the whole search. A
  chat model (Claude Opus 5.5 on claude.ai, in a new incognito chat) wrote them on 2026-12-04 from
  `catalogue_queries/prompt.md`, which shows only a description of the store and 30 product names per category. The
  CSV it returned is `catalogue_queries/queries.csv`, unchanged.

The rankings are `random`, `combined` (the whole query against the description and the image) and the rankings of
the page, run as the page runs them. The judge of `experiments/ranking/judge.py` grades every pair blind; the grades
of a query are shared by its sets.

## Results

nDCG@10 (`results/final_report.md`):

| Set | random | combined | hybrid | hybrid_jev_vision | sentences_jev_vision |
| --- | ---: | ---: | ---: | ---: | ---: |
| benchmark (320) | 0.593 | 0.854 | 0.873 | 0.918 | 0.931 |
| catalogue (412) | 0.629 | 0.895 | 0.902 | 0.948 | 0.958 |

- With the real parser instead of the reviewed parses, `hybrid_jev_vision` loses 0.013 [-0.028, +0.001] on the
  benchmark; the parser gives the reviewed category for 322 of 326 queries.
- One search with `hybrid_jev_vision` and the real parser takes 1.25 s at the median and 1.62 s at the 95th
  percentile, and costs about $0.0027: $0.0019 the parser and $0.0009 Jev.

## Each part of hybrid

`shade_judge.py` and `attribute_judge.py` judge the top 10 of `combined`, `hybrid` and `hybrid_jev_vision` by one part
of the query at a time. The judge is Claude Haiku 5.5 on OpenRouter: outside the Gemini family that gave the colours,
details and concept scores the ranking uses, and it never sees the ranking.

- **Shades** (38 test queries that ask for a shade). Every pair of products with the same grade is shown as two
  photos with the query, in both orders; the judge names both colours, then answers A, B or same. A pair is decided
  only when both orders agree (40% of 2,042 pairs). Reported: the share of decided pairs inside a top 10 with the
  closer shade higher, and compatibility@10 (Clarke, Vtyurina and Smucker 2021), the RBO of the top 10 against the
  ideal order (by grade, inside a grade by the share of won comparisons) divided by the RBO of the ideal with itself.
- **Occasion, style or season; detail; negation.** Every product is shown alone, with the query, its photo and its
  text. The judge says what it sees of the asked part, then answers yes, partly or no for an occasion, style or
  season; yes, partly, no or cannot tell for a detail; has it, does not have it or cannot tell for what a negation
  query excludes. The negation queries are the 65 generated ones of `experiments/ranking/negation.py`, run here
  through the three rankings.

| Measure (`results/shade_report.md`, `results/attribute_report.md`) | combined | hybrid | hybrid_jev_vision |
| --- | ---: | ---: | ---: |
| decided shade pairs with the closer shade higher | 0.59 | 0.71 | 0.70 |
| top 10 that suits the occasion, style or season (196 queries) | 0.609 | 0.632 | 0.651 |
| top 10 with the asked detail (169 queries) | 0.509 | 0.509 | 0.549 |
| top 10 with the excluded detail (65 negation queries) | 0.488 | 0.123 | 0.045 |

On 100 blind test pairs of the shade judge, a person chose the same photo in 28 of the 30 pairs where both chose one;
in half of the pairs the judge decided, the person saw no difference. The other parts were not checked by a person.
