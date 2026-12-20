# Order of colour shades

Judge anthropic/claude-haiku-5.5: two photos and the query, never the ranking. 38 test queries that ask for a shade, with every pair of their shown relevant products of the same grade, in both orders of the photos. Means with 95% bootstrap intervals over queries; differences paired by query.

- pairs: 2044; the same product chosen in both orders: 834 (41%), the others are ties
- answers over both orders: A 1082, B 1047, same 1959

## Closer shade higher

Of the decided pairs inside a ranking's top 10, the share with the closer shade higher; over the queries whose top 10 holds such a pair.

| ranking | queries | pairs | closer shade higher | vs combined | wins / losses / ties vs combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 35 | 392 | 0.591 [0.489, 0.695] |  |  |
| hybrid | 31 | 355 | 0.710 [0.621, 0.796] | +0.143 [+0.029, +0.266] | 20 / 8 / 3 (sign test p = 0.036) |
| hybrid_jev_vision | 34 | 386 | 0.726 [0.648, 0.799] | +0.145 [+0.027, +0.266] | 21 / 9 / 3 (sign test p = 0.043) |

## compatibility@10

Overlap of the top 10 with the ideal order: by grade, and inside a grade by the judge's order of shades. 'By grade only' leaves the shades out and behaves like nDCG.

### all (38 queries)

| ranking | compatibility@10 | by grade only | vs combined | vs hybrid | wins / losses / ties vs combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.563 [0.489, 0.636] | 0.844 |  | -0.038 [-0.091, +0.014] |  |
| hybrid | 0.601 [0.526, 0.677] | 0.854 | +0.038 [-0.014, +0.091] |  | 22 / 14 / 2 (sign test p = 0.243) |
| hybrid_jev_vision | 0.643 [0.580, 0.707] | 0.935 | +0.080 [+0.036, +0.124] | +0.042 [+0.001, +0.084] | 27 / 8 / 3 (sign test p = 0.002) |

### benchmark (20 queries)

| ranking | compatibility@10 | by grade only | vs combined | vs hybrid | wins / losses / ties vs combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.544 [0.449, 0.639] | 0.838 |  | -0.030 [-0.105, +0.037] |  |
| hybrid | 0.574 [0.480, 0.660] | 0.901 | +0.030 [-0.037, +0.105] |  | 11 / 8 / 1 (sign test p = 0.648) |
| hybrid_jev_vision | 0.605 [0.522, 0.686] | 0.935 | +0.061 [-0.009, +0.130] | +0.030 [-0.011, +0.070] | 13 / 6 / 1 (sign test p = 0.167) |

### catalogue (18 queries)

| ranking | compatibility@10 | by grade only | vs combined | vs hybrid | wins / losses / ties vs combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.584 [0.473, 0.689] | 0.850 |  | -0.046 [-0.120, +0.034] |  |
| hybrid | 0.631 [0.507, 0.759] | 0.801 | +0.046 [-0.034, +0.120] |  | 11 / 6 / 1 (sign test p = 0.332) |
| hybrid_jev_vision | 0.685 [0.593, 0.777] | 0.935 | +0.101 [+0.056, +0.146] | +0.055 [-0.016, +0.130] | 14 / 2 / 2 (sign test p = 0.004) |
