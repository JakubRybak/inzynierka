# Parts of the query, product by product

Judge Claude Haiku 5.5, one call per query and product: it sees the query, the product's photo and text, never the ranking. Attribute precision@10: share of the shown products that have what the query asks for (yes 1, partly 0.5, no and cannot tell 0); violations@10: share that has what the query rules out. Means over queries with 95% bootstrap intervals; differences paired by query.

## Occasion, style or season (test queries)

Verdicts: yes 1514, partly 1347, no 410.

### all (205 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.656 [0.621, 0.689] |  | -0.026 [-0.040, -0.012] |  | 0% |
| hybrid | 0.682 [0.646, 0.715] | +0.026 [+0.012, +0.040] |  | 84 / 42 / 79 | 0% |
| hybrid_jev_vision | 0.697 [0.661, 0.729] | +0.041 [+0.027, +0.056] | +0.015 [+0.007, +0.023] | 89 / 36 / 80 | 0% |

### benchmark (135 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.629 [0.588, 0.670] |  | -0.025 [-0.042, -0.008] |  | 0% |
| hybrid | 0.653 [0.610, 0.697] | +0.025 [+0.008, +0.042] |  | 51 / 26 / 58 | 0% |
| hybrid_jev_vision | 0.666 [0.623, 0.708] | +0.037 [+0.020, +0.056] | +0.013 [+0.001, +0.024] | 54 / 26 / 55 | 0% |

### catalogue (70 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.709 [0.650, 0.764] |  | -0.029 [-0.051, -0.005] |  | 0% |
| hybrid | 0.737 [0.681, 0.793] | +0.029 [+0.005, +0.051] |  | 33 / 16 / 21 | 0% |
| hybrid_jev_vision | 0.756 [0.699, 0.811] | +0.048 [+0.025, +0.070] | +0.019 [+0.009, +0.030] | 35 / 10 / 25 | 0% |

## Detail (test queries)

Verdicts: yes 1529, partly 293, no 619, cannot tell 355.

### all (191 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.606 [0.556, 0.656] |  | +0.021 [+0.003, +0.040] |  | 11% |
| hybrid | 0.585 [0.532, 0.636] | -0.021 [-0.040, -0.003] |  | 31 / 50 / 110 | 13% |
| hybrid_jev_vision | 0.630 [0.577, 0.681] | +0.024 [+0.010, +0.038] | +0.045 [+0.029, +0.063] | 55 / 34 / 102 | 13% |

### benchmark (97 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.557 [0.485, 0.624] |  | +0.010 [-0.020, +0.038] |  | 11% |
| hybrid | 0.547 [0.476, 0.615] | -0.010 [-0.038, +0.020] |  | 19 / 20 / 58 | 12% |
| hybrid_jev_vision | 0.586 [0.515, 0.658] | +0.029 [+0.008, +0.052] | +0.039 [+0.016, +0.064] | 29 / 15 / 53 | 12% |

### catalogue (94 queries)

| ranking | attribute precision@10 | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.657 [0.587, 0.729] |  | +0.033 [+0.009, +0.059] |  | 11% |
| hybrid | 0.624 [0.554, 0.699] | -0.033 [-0.059, -0.009] |  | 12 / 30 / 52 | 13% |
| hybrid_jev_vision | 0.676 [0.606, 0.747] | +0.018 [+0.001, +0.037] | +0.051 [+0.029, +0.076] | 26 / 19 / 49 | 13% |

## Negation (generated queries, also used to develop the ranking)

Verdicts: has it 373, does not have it 842, cannot tell 158.

### all (65 queries)

| ranking | violations@10 (has what the query rules out) | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |
| --- | ---: | ---: | ---: | ---: | ---: |
| combined | 0.503 [0.434, 0.571] |  | +0.429 [+0.351, +0.502] |  | 7% |
| hybrid | 0.074 [0.035, 0.118] | -0.429 [-0.502, -0.351] |  | 60 / 2 / 3 | 17% |
| hybrid_jev_vision | 0.035 [0.011, 0.068] | -0.468 [-0.542, -0.392] | -0.038 [-0.071, -0.012] | 61 / 2 / 2 | 15% |
