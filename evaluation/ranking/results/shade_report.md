# Order of colour shades

Judge Claude Haiku 5.5: two photos and the query, never the ranking. 50 test queries that ask for a shade, with every pair of their shown relevant products of the same grade, in both orders of the photos. Means with 95% bootstrap intervals over queries; differences paired by query.

- pairs: 3656; the same product chosen in both orders: 1193 (33%), the others are ties
- answers over both orders: A 1699, B 1625, same 3988

## Closer shade higher

Of the decided pairs inside a ranking's top 10, the share with the closer shade higher; over the queries whose top 10 holds such a pair.

| ranking | queries | pairs | closer shade higher | vs combined | wins / losses / ties vs combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 45 | 475 | 0.597 [0.512, 0.678] |  |  |
| hybrid | 46 | 391 | 0.656 [0.559, 0.747] | +0.072 [-0.019, +0.173] | 22 / 15 / 7 (sign test p = 0.324) |
| hybrid_jev_vision | 45 | 473 | 0.596 [0.506, 0.680] | +0.027 [-0.039, +0.092] | 20 / 13 / 9 (sign test p = 0.296) |

## compatibility@10

Overlap of the top 10 with the ideal order: by grade, and inside a grade by the judge's order of shades. 'By grade only' leaves the shades out and behaves like nDCG.

### all (50 queries)

| ranking | compatibility@10 | by grade only | vs combined | vs hybrid | wins / losses / ties vs combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.554 [0.487, 0.621] | 0.874 |  | -0.001 [-0.064, +0.064] |  |
| hybrid | 0.554 [0.489, 0.623] | 0.865 | +0.001 [-0.064, +0.064] |  | 25 / 23 / 2 (sign test p = 0.885) |
| hybrid_jev_vision | 0.595 [0.535, 0.654] | 0.936 | +0.042 [-0.016, +0.098] | +0.041 [+0.003, +0.079] | 30 / 16 / 4 (sign test p = 0.054) |

### benchmark (29 queries)

| ranking | compatibility@10 | by grade only | vs combined | vs hybrid | wins / losses / ties vs combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.526 [0.439, 0.608] | 0.842 |  | -0.061 [-0.136, +0.014] |  |
| hybrid | 0.587 [0.507, 0.667] | 0.878 | +0.061 [-0.014, +0.136] |  | 18 / 11 / 0 (sign test p = 0.265) |
| hybrid_jev_vision | 0.599 [0.530, 0.668] | 0.911 | +0.073 [+0.007, +0.138] | +0.012 [-0.040, +0.066] | 21 / 7 / 1 (sign test p = 0.013) |

### catalogue (21 queries)

| ranking | compatibility@10 | by grade only | vs combined | vs hybrid | wins / losses / ties vs combined |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.592 [0.483, 0.704] | 0.919 |  | +0.082 [-0.016, +0.191] |  |
| hybrid | 0.510 [0.407, 0.625] | 0.847 | -0.082 [-0.191, +0.016] |  | 7 / 12 / 2 (sign test p = 0.359) |
| hybrid_jev_vision | 0.591 [0.488, 0.704] | 0.969 | -0.001 [-0.098, +0.093] | +0.081 [+0.039, +0.124] | 9 / 9 / 3 (sign test p = 1.000) |
