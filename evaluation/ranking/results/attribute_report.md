# Parts of the query, product by product

Judge anthropic/claude-haiku-5.5, one call per query and product: it sees the query, the product's photo and text, never the ranking. Attribute precision@10: share of the shown products that have what the query asks for (yes 1, partly 0.5, no and cannot tell 0); violations@10: share that has what the query rules out. Means over queries with 95% bootstrap intervals; differences paired by query.

## Occasion, style or season (test queries)

Verdicts: yes 1167, partly 1402, no 426.

### all (196 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.607 [0.573, 0.641] |  | -0.023 [-0.034, -0.012] |  | 0% |
| hybrid | 0.630 [0.594, 0.664] | +0.023 [+0.012, +0.034] |  | 71 / 37 / 88 | 0% |
| hybrid_jev_vision | 0.648 [0.613, 0.682] | +0.041 [+0.029, +0.054] | +0.018 [+0.011, +0.027] | 93 / 31 / 72 | 0% |

### benchmark (124 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.573 [0.531, 0.613] |  | -0.019 [-0.033, -0.004] |  | 0% |
| hybrid | 0.593 [0.548, 0.635] | +0.019 [+0.004, +0.033] |  | 42 / 28 / 54 | 0% |
| hybrid_jev_vision | 0.606 [0.564, 0.649] | +0.033 [+0.017, +0.048] | +0.014 [+0.004, +0.024] | 52 / 23 / 49 | 0% |

### catalogue (72 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.664 [0.610, 0.719] |  | -0.029 [-0.044, -0.013] |  | 0% |
| hybrid | 0.693 [0.641, 0.746] | +0.029 [+0.013, +0.044] |  | 29 / 9 / 34 | 0% |
| hybrid_jev_vision | 0.719 [0.665, 0.774] | +0.056 [+0.035, +0.075] | +0.026 [+0.014, +0.039] | 41 / 8 / 23 | 0% |

## Detail (test queries)

Verdicts: yes 1021, partly 306, no 779, cannot tell 289.

### all (168 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.509 [0.457, 0.562] |  | +0.000 [-0.015, +0.015] |  | 10% |
| hybrid | 0.509 [0.458, 0.561] | -0.000 [-0.015, +0.015] |  | 33 / 42 / 93 | 11% |
| hybrid_jev_vision | 0.550 [0.500, 0.603] | +0.041 [+0.027, +0.056] | +0.041 [+0.028, +0.055] | 58 / 18 / 92 | 10% |

### benchmark (80 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.468 [0.392, 0.545] |  | +0.015 [-0.002, +0.034] |  | 9% |
| hybrid | 0.453 [0.379, 0.529] | -0.015 [-0.034, +0.002] |  | 14 / 22 / 44 | 10% |
| hybrid_jev_vision | 0.490 [0.415, 0.562] | +0.022 [+0.006, +0.039] | +0.037 [+0.021, +0.054] | 26 / 12 / 42 | 9% |

### catalogue (88 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.547 [0.479, 0.620] |  | -0.013 [-0.035, +0.008] |  | 11% |
| hybrid | 0.561 [0.491, 0.634] | +0.013 [-0.008, +0.035] |  | 19 / 20 / 49 | 11% |
| hybrid_jev_vision | 0.605 [0.534, 0.675] | +0.058 [+0.037, +0.081] | +0.045 [+0.028, +0.065] | 32 / 6 / 50 | 11% |

## Negation (generated queries, also used to develop the ranking)

Verdicts: has it 377, does not have it 847, cannot tell 142.

### all (65 queries)

| ranking | violations@10 (has what the query rules out) | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.488 [0.418, 0.557] |  | +0.388 [+0.317, +0.454] |  | 7% |
| hybrid | 0.100 [0.060, 0.149] | -0.388 [-0.454, -0.317] |  | 58 / 2 / 5 | 13% |
| hybrid_jev_vision | 0.034 [0.009, 0.072] | -0.454 [-0.528, -0.377] | -0.066 [-0.098, -0.038] | 59 / 1 / 5 | 12% |
