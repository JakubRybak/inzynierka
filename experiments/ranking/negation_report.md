# Negated phrases: subtracting embeddings

For "dress without lace" the first stage ranks by the query without the negated phrase and lowers the products that have the detail (`hybrid`). The experiment compares it with subtracting the embedding of the detail from the embedding of the query, with a factor of 0.5 or 1.

Gemini wrote 65 queries, each naming a garment and ruling out one detail ([negation_queries](../../evaluation/ranking/negation_queries/)). Every method ranks all products of the category, without filters; `hybrid` is the search itself, and the subtraction methods always drop the negated phrase from the query. nDCG@10 over the judge's grades, differences paired by query with 95% bootstrap intervals; every shown product has a grade. The last column is the share of the top 10 with the ruled out detail, by Gemini's detail labels. The queries were written from the same labels that `hybrid` uses, which favours it over the similarity of the whole query.

## All queries (65)

| method | nDCG@10 | vs hybrid | queries better / worse | top 10 with the detail |
| --- | ---: | ---: | ---: | ---: |
| similarity of the whole query | 0.409 | -0.454 [-0.526, -0.378] | 2 / 58 | 47% |
| hybrid | 0.863 |  |  | 3% |
| subtraction 0.5 | 0.876 | +0.012 [-0.033, +0.065] | 23 / 22 | 9% |
| subtraction 1 | 0.897 | +0.034 [-0.017, +0.094] | 26 / 17 | 7% |
| hybrid with subtraction 0.5 | 0.918 | +0.055 [+0.026, +0.090] | 30 / 10 | 2% |
| hybrid with subtraction 1 | 0.933 | +0.069 [+0.027, +0.119] | 31 / 10 | 1% |

## Negation left to the ranking by the parser (47)

The parser turns the other 18 negations into filters or loses them, so in the search only these 47 reach the ranking as negations.

| method | nDCG@10 | vs hybrid | queries better / worse | top 10 with the detail |
| --- | ---: | ---: | ---: | ---: |
| similarity of the whole query | 0.431 | -0.430 [-0.516, -0.346] | 1 / 42 | 45% |
| hybrid | 0.861 |  |  | 2% |
| subtraction 0.5 | 0.844 | -0.017 [-0.065, +0.035] | 16 / 18 | 11% |
| subtraction 1 | 0.868 | +0.007 [-0.051, +0.071] | 18 / 14 | 8% |
| hybrid with subtraction 0.5 | 0.899 | +0.038 [+0.011, +0.072] | 20 / 9 | 2% |
| hybrid with subtraction 1 | 0.912 | +0.051 [+0.004, +0.103] | 21 / 9 | 1% |

## Examples

| query | hybrid | hybrid with subtraction 1 | what happens |
| --- | ---: | ---: | --- |
| jeans without faded finish | 0.07 | 0.93 | "faded finish" is read as the colour "faded black" instead of a detail, so 9 of the 10 are faded; the same happens in "denim jacket not faded" |
| polo not having logo embroidery | 0.47 | 1.00 | six products have other embroidery, patches or appliqués, which the label "logo embroidery" does not cover |
| knit sweater not fuzzy | 0.67 | 1.00 | a mohair sweater is fuzzy but has no such label |
| gowns no pleats | 1.00 | 0.72 | subtraction brings in casual T-shirt dresses |

Subtraction was not added to the ranking. On the 47 queries the parser leaves to the ranking subtraction alone changes nDCG@10 by +0.007 [-0.051, +0.071]; together with `hybrid` by +0.051 [+0.004, +0.103], better in 21 queries and worse in 9. Negation is rare in real queries: it reaches the ranking in 3 of the 311 dev queries of the benchmark.
