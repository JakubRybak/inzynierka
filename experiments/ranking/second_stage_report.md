# Variants of the second stage

The second stage regrades the first products of `hybrid` with Jev 1.14. Compared on the 311 dev queries of the benchmark: 30 or 10 products, the text and the photo or one of them, and Claude Haiku 5.5 instead of Jev. nDCG@10 over the judge's grades with 95% bootstrap intervals, differences paired by query; errors@10: share of the first 10 products with grade 0. Every shown product has a grade and no call failed. Time: the call of the second stage with 4 queries at a time; cost: per search. Jev was called at TypeSafe, Claude Haiku through OpenRouter.

| variant | nDCG@10 | vs hybrid | vs Jev, 30, text and photo | P@1 | errors@10 | time p50 / p95 ms | cost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| hybrid, no second stage | 0.824 [0.798, 0.847] | | -0.047 [-0.057, -0.038] | 0.851 | 0.069 | | |
| Jev, 30, text and photo | 0.871 [0.848, 0.893] | +0.047 [+0.038, +0.057] | | 0.901 | 0.057 | 355 / 409 | $0.00083 |
| Jev, 10, text and photo | 0.844 [0.819, 0.866] | +0.020 [+0.014, +0.026] | -0.027 [-0.035, -0.020] | 0.897 | 0.069 | 267 / 329 | $0.00032 |
| Jev, 30, text | 0.866 [0.843, 0.888] | +0.042 [+0.032, +0.052] | -0.005 [-0.011, +0.000] | 0.889 | 0.059 | 234 / 270 | $0.00032 |
| Jev, 10, text | 0.839 [0.814, 0.862] | +0.015 [+0.009, +0.021] | -0.032 [-0.041, -0.024] | 0.874 | 0.069 | 204 / 249 | $0.00013 |
| Jev, 30, photo | 0.831 [0.806, 0.855] | +0.007 [-0.002, +0.017] | -0.040 [-0.051, -0.030] | 0.851 | 0.061 | 341 / 404 | $0.00073 |
| Jev, 10, photo | 0.827 [0.801, 0.850] | +0.004 [-0.002, +0.010] | -0.044 [-0.053, -0.035] | 0.855 | 0.069 | 261 / 305 | $0.00028 |
| Claude Haiku, 30, text and photo | 0.836 [0.813, 0.860] | +0.012 [+0.004, +0.021] | -0.035 [-0.045, -0.026] | 0.863 | 0.066 | 1943 / 3283 | $0.00105 |
| Claude Haiku, 10, text and photo | 0.829 [0.806, 0.854] | +0.006 [+0.000, +0.011] | -0.042 [-0.052, -0.033] | 0.851 | 0.069 | 1226 / 2266 | $0.00043 |

The search uses Jev with 30 products, their text and photo. Without the photo nDCG@10 is 0.005 lower, at the edge of significance, and the call is faster and cheaper. A second run of the chosen variant gave 0.869, a difference of -0.002 [-0.004, +0.001].
