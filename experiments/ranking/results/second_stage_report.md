# Second-stage variants on the dev queries

311 dev queries of the benchmark with every variant; nDCG@10 with 95% bootstrap intervals, differences paired by query; unjudged products in the top 10: 0. Time: the second-stage call with its photos, run one variant after another for each query with 4 queries at a time; cost: as OpenRouter reports it, per search.

| variant | nDCG@10 | vs hybrid | vs jev_vision_30 | P@1 | errors@10 | time p50 / p95 ms | cost per search | fallbacks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| hybrid (no second stage) | 0.824 [0.798, 0.847] |  | -0.046 [-0.057, -0.037] | 0.851 | 0.069 |  |  |  |
| jev_vision_30 | 0.870 [0.847, 0.892] | +0.046 [+0.037, +0.057] |  | 0.893 | 0.059 | 472 / 760 | $0.00086 | 0 |
| jev_vision_10 | 0.843 [0.819, 0.866] | +0.019 [+0.014, +0.025] | -0.027 [-0.035, -0.020] | 0.893 | 0.069 | 343 / 486 | $0.00033 | 0 |
| jev_text_30 | 0.865 [0.843, 0.887] | +0.041 [+0.032, +0.052] | -0.005 [-0.011, +0.001] | 0.893 | 0.061 | 298 / 396 | $0.00032 | 0 |
| jev_text_10 | 0.839 [0.815, 0.862] | +0.016 [+0.010, +0.021] | -0.031 [-0.040, -0.023] | 0.878 | 0.069 | 263 / 488 | $0.00013 | 0 |
| jev_photo_30 | 0.832 [0.807, 0.855] | +0.008 [-0.002, +0.019] | -0.038 [-0.049, -0.029] | 0.855 | 0.060 | 366 / 618 | $0.00076 | 0 |
| jev_photo_10 | 0.828 [0.803, 0.851] | +0.004 [-0.001, +0.011] | -0.042 [-0.051, -0.033] | 0.859 | 0.069 | 268 / 396 | $0.00029 | 0 |
| haiku_vision_30 | 0.836 [0.812, 0.859] | +0.012 [+0.004, +0.021] | -0.034 [-0.044, -0.025] | 0.863 | 0.066 | 1943 / 3283 | $0.00105 | 0 |
| haiku_vision_10 | 0.829 [0.805, 0.853] | +0.006 [+0.000, +0.011] | -0.041 [-0.051, -0.031] | 0.851 | 0.069 | 1226 / 2266 | $0.00043 | 0 |
| jev_vision_30, earlier run (final.py) | 0.869 [0.847, 0.891] | +0.046 [+0.035, +0.056] | -0.001 [-0.004, +0.002] | 0.893 | 0.057 |  |  |  |
