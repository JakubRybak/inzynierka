# Negated phrases: subtracting embeddings

For "dress without lace" the first stage ranks by the query without the negated phrase and lowers the products that have the detail (`hybrid`). The experiment compares it with subtracting the embedding of the detail from the embedding of the query, with a factor of 0.5 or 1.

Gemini wrote 65 queries, each naming a garment and ruling out one detail ([negation_queries.csv](../../evaluation/ranking/negation_queries.csv)). Every method ranks all products of the category, without filters. nDCG@10 over the judge's grades, differences paired by query with 95% bootstrap intervals; every shown product has a grade. The last column is the share of the top 10 with the ruled out detail, by Gemini's detail labels. The queries were written from the same labels that `hybrid` uses, which favours it over the similarity of the whole query.

## All queries (65)

| method | nDCG@10 | vs hybrid | queries better / worse | top 10 with the detail |
| --- | ---: | ---: | ---: | ---: |
| similarity of the whole query | 0.415 | -0.436 [-0.516, -0.351] | 4 / 56 | 47% |
| hybrid | 0.851 | | | 5% |
| subtraction 0.5 | 0.876 | +0.026 [-0.017, +0.075] | 24 / 21 | 9% |
| subtraction 1 | 0.899 | +0.048 [+0.000, +0.102] | 27 / 16 | 6% |
| hybrid with subtraction 0.5 | 0.910 | +0.059 [+0.030, +0.093] | 30 / 10 | 3% |
| hybrid with subtraction 1 | 0.924 | +0.073 [+0.032, +0.121] | 31 / 10 | 3% |

## Negation left to the ranking by the parser (46)

The parser turns the other 19 negations into filters or loses them, so in the search only these 46 reach the ranking as negations.

| method | nDCG@10 | vs hybrid | queries better / worse | top 10 with the detail |
| --- | ---: | ---: | ---: | ---: |
| similarity of the whole query | 0.429 | -0.435 [-0.518, -0.355] | 1 / 41 | 44% |
| hybrid | 0.864 | | | 2% |
| subtraction 0.5 | 0.867 | +0.003 [-0.043, +0.050] | 17 / 17 | 10% |
| subtraction 1 | 0.894 | +0.030 [-0.029, +0.089] | 20 / 12 | 6% |
| hybrid with subtraction 0.5 | 0.912 | +0.048 [+0.021, +0.083] | 21 / 8 | 2% |
| hybrid with subtraction 1 | 0.924 | +0.061 [+0.014, +0.114] | 22 / 8 | 1% |

## Examples

| query | hybrid | with subtraction 1 | why |
| --- | ---: | ---: | --- |
| polo not having logo embroidery | 0.47 | 1.00 | five products have other embroidery or patches, which the label "logo embroidery" does not cover |
| knit sweater not fuzzy | 0.67 | 1.00 | a mohair sweater is fuzzy but has no such label |
| denim jacket not faded | 0.00 | 0.33 | "not faded" is read as the colour "faded black" instead of a detail |
| gowns no pleats | 1.00 | 0.72 | subtraction brings in casual T-shirt dresses |

Subtraction was not added to the ranking. On its own it is not significantly better than `hybrid` on the 46 queries; together with `hybrid` it is, but it also makes 8 of them worse, and negation is rare: it reaches the ranking in 3 of the 311 dev queries of the benchmark.

The search now returns the same top 10 as `hybrid` above for 60 of the 65 queries. In two "not faded" counts as a colour, which doubles the weight of the image; in three it drops "having" or "featuring" before it looks up the detail ("not having a welt pocket"), which the version measured here did not.
