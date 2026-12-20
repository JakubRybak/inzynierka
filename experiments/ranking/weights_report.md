# Weights of the hybrid formula

First stage of the ranking (`hybrid`) on the 311 dev queries of the benchmark, on which the ranking was developed: the formula without each part, with equal weights and with fitted weights. nDCG@10 over the judge's grades, differences paired by query with 95% bootstrap intervals; one query has no relevant or partly relevant product and no nDCG. Each variant shows at most one product without a grade.

| variant | nDCG@10 | vs current | queries better / worse | queries with the part |
| --- | ---: | ---: | ---: | ---: |
| current | 0.824 | | | |
| without description | 0.811 | -0.013 [-0.023, -0.004] | 70 / 113 | 311 |
| without image | 0.800 | -0.024 [-0.037, -0.011] | 67 / 121 | 311 |
| without feature text | 0.830 | +0.006 [-0.002, +0.014] | 97 / 72 | 311 |
| without concepts | 0.813 | -0.011 [-0.017, -0.006] | 13 / 45 | 90 |
| without shades | 0.821 | -0.002 [-0.006, +0.002] | 13 / 18 | 48 |
| without details | 0.808 | -0.016 [-0.025, -0.008] | 5 / 32 | 51 |
| without negation | 0.823 | -0.001 [-0.002, +0.000] | 0 / 1 | 3 |
| image weight 1 instead of 2 for colour queries | 0.824 | +0.000 [-0.002, +0.003] | 14 / 22 | 93 |
| all weights 1 | 0.824 | +0.000 [-0.003, +0.005] | 32 / 44 | |
| fitted weights | 0.834 | +0.010 [+0.001, +0.019] | 103 / 75 | |

The image, the details, the description and the concepts each help. The feature text, the shades and the double image weight make no significant difference here. Negation reaches the ranking in only 3 of these queries; [negation_report.md](negation_report.md) measures it.

## Fitted weights

Logistic regression on pairs of products with different grades, in 5 folds over queries; each query is ranked with the weights fitted on the other folds. Weights fitted on all queries, with the description as 1:

| | description | image | image, extra for colour queries | feature text | concept | shade | detail | negation |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fitted | 1.00 | 1.19 | 1.26 | 0.06 | 1.74 | 0.69 | 1.56 | -0.82 |

The current weights were set by hand and kept: the gain of the fitted ones is small, and it was not measured after the second stage.
