# Feature extraction — without references

220 products, 10 per category. Accuracy measures agreement with the frozen assistant-reviewed annotations for the 1157 features left after rule extraction. Annotations have not been independently human-verified. The dataset was selected for agreement with keyword rules; it is not an unbiased test of their general precision.

All eight configurations use the same products, prompts, images and frozen code. Four configurations were processed concurrently on resume. Completed requests were reused. The five missing transport responses were retried once following explicit user authorization. Successful second attempts replace missing predictions in the same products.json files. Original attempt_1 records and their uncertain cost reservations remain unchanged; retry_log.json identifies the replacements. The two received responses with validation errors were not retried.

| Variant | Feature accuracy | Valid responses | Known cost, USD | Uncertain reservation, USD | Unresolved transport failures | Common-subset accuracy |
|---|---:|---:|---:|---:|---:|---:|
| lite_minimal_low | 89.37% | 219/220 | 0.300065 | 0.084038 | 0 | 89.37% |
| lite_minimal_medium | 87.81% | 220/220 | 0.376392 | 0.000000 | 0 | 87.81% |
| lite_low_low | 89.02% | 220/220 | 0.299730 | 0.000000 | 0 | 89.02% |
| lite_low_medium | 89.11% | 220/220 | 0.376134 | 0.000000 | 0 | 89.11% |
| lite_medium_low | 88.68% | 220/220 | 0.490058 | 0.000000 | 0 | 88.68% |
| lite_medium_medium | 88.25% | 219/220 | 0.634677 | 0.000000 | 0 | 88.25% |
| flash_low_low | 91.01% | 220/220 | 0.707763 | 0.256316 | 0 | 91.01% |
| flash_low_medium | 90.92% | 220/220 | 0.892629 | 0.258977 | 0 | 90.92% |

All variants now have received responses for all 220 products. No products are excluded from the comparison.

Known token-based estimated cost: **$4.077447**. Additional conservative reservation for requests with unknown billing: **$0.599332**. Total accounted: **$4.676779**, below the $10 cap. These are estimates using frozen configuration prices, not a reconciled provider invoice.

The original interruption is retained in lite_minimal_low/error.json. Per-request records, validation failures, token usage and predictions remain available in each variant directory. No reference-enabled experiment was executed.
