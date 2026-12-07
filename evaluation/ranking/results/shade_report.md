# Order of shades: compatibility@10 from a blind pairwise colour judge

Judge anthropic/claude-haiku-5.5, prompt version b133375b0eff; test queries that ask for a shade, with every same-grade pair of their pool asked in both orders: 38 of 38. Means with 95% bootstrap intervals over queries; differences paired by query; p = 0.9 (and 0.8 as a check).

## The judge

- pairs: 2042; the same product chosen in both orders: 824 (40%); ties (same in both, or the orders disagree): 1218 (60%)
- answers over both orders: A 1078, B 1034, same 1972 (a share of A far from the share of B is a bias for a position)
- cost $0.4389

## Closer shade higher

Of the pairs inside a ranking's top 10 with the same grade and a verdict (the same product chosen in both orders), the share it orders as the judge did, the closer shade higher; mean over the queries whose top 10 holds such a pair, differences over the queries where both rankings have one.

| ranking | queries | pairs | closer shade higher | vs combined | wins / losses / ties vs combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 35 | 392 | 0.591 [0.489, 0.695] |  |  |
| hybrid | 31 | 355 | 0.710 [0.621, 0.796] | +0.143 [+0.029, +0.266] | 20 / 8 / 3 (sign test p = 0.036) |
| hybrid_jev_vision | 34 | 387 | 0.699 [0.619, 0.773] | +0.117 [-0.002, +0.238] | 21 / 9 / 3 (sign test p = 0.043) |

## compatibility@10

Grades first, the judge's order of shades inside a grade; 'by grade only' leaves out the comparisons and behaves like nDCG.

### all shade queries (38 queries)

| ranking | compatibility@10 | by grade only | vs combined | vs hybrid | wins / losses / ties vs combined | p = 0.8, vs combined |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| combined | 0.568 [0.491, 0.644] | 0.844 |  | -0.041 [-0.095, +0.012] |  |  |
| hybrid | 0.610 [0.533, 0.687] | 0.854 | +0.041 [-0.012, +0.095] |  | 23 / 13 / 2 (sign test p = 0.132) | +0.046 |
| hybrid_jev_vision | 0.673 [0.608, 0.737] | 0.945 | +0.104 [+0.063, +0.146] | +0.063 [+0.024, +0.103] | 29 / 7 / 2 (sign test p = 0.000) | +0.101 |

### benchmark (20 queries)

| ranking | compatibility@10 | by grade only | vs combined | vs hybrid | wins / losses / ties vs combined | p = 0.8, vs combined |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| combined | 0.557 [0.452, 0.653] | 0.838 |  | -0.032 [-0.109, +0.037] |  |  |
| hybrid | 0.589 [0.487, 0.684] | 0.901 | +0.032 [-0.037, +0.109] |  | 11 / 8 / 1 (sign test p = 0.648) | +0.040 |
| hybrid_jev_vision | 0.632 [0.544, 0.716] | 0.941 | +0.075 [+0.006, +0.141] | +0.043 [+0.015, +0.072] | 14 / 6 / 0 (sign test p = 0.115) | +0.078 |

### catalogue (18 queries)

| ranking | compatibility@10 | by grade only | vs combined | vs hybrid | wins / losses / ties vs combined | p = 0.8, vs combined |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| combined | 0.581 [0.468, 0.688] | 0.850 |  | -0.051 [-0.126, +0.030] |  |  |
| hybrid | 0.632 [0.510, 0.759] | 0.801 | +0.051 [-0.030, +0.126] |  | 12 / 5 / 1 (sign test p = 0.143) | +0.052 |
| hybrid_jev_vision | 0.718 [0.621, 0.806] | 0.950 | +0.136 [+0.095, +0.180] | +0.085 [+0.008, +0.162] | 15 / 1 / 2 (sign test p = 0.001) | +0.126 |

## The judge against a person

100 of 100 test pairs answered blind by a person on the page of `shade_judge.py check` (two photos, the query, the judge's question; sides drawn at random).

| judge | pairs | person chose the judge's product | person chose a product the judge did not | person: same |
| --- | ---: | ---: | ---: | ---: |
| chose a product in both orders | 60 | 28 | 2 | 30 |
| tie | 40 |  | 7 | 33 |

- where both chose a product: the same one in 28 of 30 (93%)
- agreement over the three answers (left, right, same): 61%, Cohen's kappa 0.39

