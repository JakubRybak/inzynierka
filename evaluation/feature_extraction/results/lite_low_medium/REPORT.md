# Feature extraction evaluation

Execution processed all scheduled LLM products: True. Received: 220/220; valid: 220/220.

| Stage | Feature accuracy (all) | Accuracy when assigned | Coverage | Macro-F1 | Weighted F1 | Label micro-F1 |
|---|---:|---:|---:|---:|---:|---:|
| Keywords | 43.80% | 97.85% | 44.76% | 42.61% | 40.19% | 51.97% |
| LLM: missing features | 85.47% | 85.47% | 100.00% | 76.78% | 85.82% | 86.19% |
| Combined | 91.01% | 91.10% | 99.90% | 81.46% | 88.85% | 90.28% |

Known generation cost: $0.374431; uncertain reservations: $0.000000.

Rule assignments are preserved after invalid LLM output; only missing features receive zero credit. A valid product-level rejection yields no final features. Unprocessed calls remain pending. Complete means all scheduled products processed, not that every API response was received.

F1 definitions are embedded in summary.json. Percentage-composition checks use exact-match accuracy, not label F1. Draft annotations have not been independently human-verified. The sample was conditioned on successful main-composition parsing.
