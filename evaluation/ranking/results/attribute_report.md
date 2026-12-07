# Parts of hybrid, product by product: a blind judge per module

Judge anthropic/claude-haiku-5.5, one call per (query, product), the query, the product's photo and text, never the ranking. Attribute precision@10: share of the top 10 that has what the query asks for (yes 1, partly 0.5, no and cannot tell 0); violations@10: share that has what the query rules out. Means over queries with 95% bootstrap intervals; differences paired by query.

## Occasion, style or season (test)

Verdicts: {'partly': 1353, 'yes': 1141, 'no': 418}; cost $0.2986.

### all (196 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.609 [0.574, 0.643] |  | -0.024 [-0.035, -0.012] |  | 0% |
| hybrid | 0.632 [0.597, 0.668] | +0.024 [+0.012, +0.035] |  | 72 / 37 / 87 | 0% |
| hybrid_jev_vision | 0.651 [0.615, 0.684] | +0.042 [+0.030, +0.055] | +0.018 [+0.011, +0.027] | 91 / 31 / 74 | 0% |

### benchmark (124 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.573 [0.531, 0.613] |  | -0.019 [-0.033, -0.004] |  | 0% |
| hybrid | 0.593 [0.548, 0.635] | +0.019 [+0.004, +0.033] |  | 42 / 28 / 54 | 0% |
| hybrid_jev_vision | 0.608 [0.563, 0.651] | +0.034 [+0.019, +0.050] | +0.015 [+0.006, +0.025] | 50 / 23 / 51 | 0% |

### catalogue (72 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.669 [0.616, 0.722] |  | -0.031 [-0.047, -0.015] |  | 0% |
| hybrid | 0.700 [0.643, 0.751] | +0.031 [+0.015, +0.047] |  | 30 / 9 / 33 | 0% |
| hybrid_jev_vision | 0.725 [0.668, 0.776] | +0.056 [+0.035, +0.075] | +0.024 [+0.011, +0.038] | 41 / 8 / 23 | 0% |

## Detail (test)

Verdicts: {'cannot tell': 283, 'yes': 1008, 'no': 755, 'partly': 301}; cost $0.2528.

### all (169 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.509 [0.458, 0.562] |  | +0.000 [-0.014, +0.015] |  | 11% |
| hybrid | 0.509 [0.457, 0.560] | -0.000 [-0.015, +0.014] |  | 34 / 43 / 92 | 11% |
| hybrid_jev_vision | 0.549 [0.500, 0.601] | +0.041 [+0.026, +0.056] | +0.041 [+0.028, +0.055] | 55 / 18 / 96 | 11% |

### benchmark (80 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.468 [0.392, 0.545] |  | +0.015 [-0.002, +0.034] |  | 9% |
| hybrid | 0.453 [0.379, 0.529] | -0.015 [-0.034, +0.002] |  | 14 / 22 / 44 | 10% |
| hybrid_jev_vision | 0.490 [0.416, 0.563] | +0.022 [+0.004, +0.041] | +0.037 [+0.022, +0.053] | 23 / 12 / 45 | 10% |

### catalogue (89 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.546 [0.473, 0.617] |  | -0.013 [-0.034, +0.007] |  | 12% |
| hybrid | 0.559 [0.489, 0.631] | +0.013 [-0.007, +0.034] |  | 20 / 21 / 48 | 12% |
| hybrid_jev_vision | 0.603 [0.532, 0.673] | +0.057 [+0.035, +0.081] | +0.044 [+0.023, +0.068] | 32 / 6 / 51 | 12% |

## Negation (the 65 queries of negation.py, dev)

Verdicts: {'does not have it': 801, 'has it': 373, 'cannot tell': 131}; cost $0.1340.

### all (65 queries)

| ranking | violations@10 (has what the query rules out) | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.488 [0.418, 0.557] |  | +0.365 [+0.294, +0.434] |  | 7% |
| hybrid | 0.123 [0.074, 0.182] | -0.365 [-0.434, -0.294] |  | 56 / 3 / 6 | 12% |
| hybrid_jev_vision | 0.045 [0.012, 0.089] | -0.443 [-0.515, -0.366] | -0.078 [-0.118, -0.045] | 58 / 1 / 6 | 11% |

