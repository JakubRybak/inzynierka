# Ranking experiments

Development of the ranking (`ranking/`) on the dev queries of the query parsing benchmark, with their reviewed
parses. Without `--execute` every script only prints its plan and a cost estimate. The runs, the judge's grades and
the query embeddings are in `data/`, which git ignores: they were paid for and stay local. The final evaluation on
the test queries is in [evaluation/ranking](../../evaluation/ranking/README.md) and uses the same judge.

| Script | What it does |
| --- | --- |
| `judge.py`, `judge_system.txt` | Gemini 3.5 Flash-Lite grades the pooled (query, product) pairs 0-3 from the query, the product text and its main photo, under shuffled labels, never seeing which ranking returned a product |
| `human_check.py` | 100 dev pairs, 25 per judge grade, graded blind on a page or by a chat model from a PDF; agreement with the judge |
| `evaluate.py`, `baselines.py` | the rankings of the page and the baselines (`text`, `image`, `combined`, `concepts`, `bank`): nDCG@10, MRR and P@1 with bootstrap intervals |
| `weights.py` | the hybrid formula without each of its parts, with equal and with fitted weights |
| `negation.py`, `negation_examples.ipynb` | negated phrases ("dress without lace") on 65 generated queries: the page against subtracting embeddings |
| `second_stage.py` | variants of the second stage: what Jev sees, how many products it regrades, Claude Haiku in its place |
| `cache.py` | the query embeddings on disk (`data/embeddings.sqlite`), so that reruns make no embedding calls |
| `concept_scores.ipynb`, `results.ipynb` | review of the concept scores and of the dev results |
| `test_baselines.py` | unit tests of the baselines |

## Results on dev

- **The judge.** On the 100 pairs of `human_check.py`, Claude models agree with it with quadratic kappa 0.77-0.85.
- **The parts of hybrid** (`weights.py`). Without the image nDCG@10 falls by 0.024, without the details by 0.016,
  without the description by 0.013 and without the concepts by 0.011. Fitted weights gain 0.010 [0.000, 0.019], so
  the weights set by hand stay.
- **Negation** (`negation.py`). The whole query, negation included, reaches nDCG@10 0.415, the page 0.851.
  Subtracting the embeddings of the excluded detail on top of it is not used.
- **The second stage** (`second_stage.py`, 311 queries, `results/second_stage_report.md`):

| Variant | nDCG@10 | Call, p50 | Cost per search |
| --- | ---: | ---: | ---: |
| no second stage (`hybrid`) | 0.824 | | |
| Jev, text and photo, first 30 (the page) | 0.870 | 472 ms | $0.00086 |
| Jev, text only, first 30 | 0.865 | 298 ms | $0.00032 |
| Jev, text and photo, first 10 | 0.843 | 343 ms | $0.00033 |
| Jev, photo only, first 30 | 0.832 | 366 ms | $0.00076 |
| Claude Haiku 5.5, text and photo, first 30 | 0.836 | 1,943 ms | $0.00105 |
