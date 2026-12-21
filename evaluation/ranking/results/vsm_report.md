# Search as a program against vector search alone

Test queries read by the real parser. The vector search orders the whole catalogue without the parser; our search orders the products that pass the parser's filters, so the methods return result sets of different sizes. The main measures are therefore about the shown products: the share of them graded relevant (2 or 3), excellent (3) and wrong (0), averaged over the queries with a result; P@1, with an empty result counted as a miss; and the queries with an empty result. nDCG@10 assumes ten results, so it is given only for the queries whose filters leave at least ten candidates, with the ideal order of every graded product of the query.

## benchmark_parser

279 queries with a relevant product in the catalogue, 233 of them with at least ten candidates after the filters; 47 queries with none.

| method | relevant shown | excellent shown | wrong shown | P@1 | empty results | nDCG@10, 10+ candidates | vs our search |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| vector search, description | 51.4% | 39.6% | 15.2% | 64.9% | 0 | 0.647 [0.615, 0.678] | -0.182 [-0.215, -0.150] |
| vector search, description and image | 59.3% | 46.2% | 9.4% | 75.3% | 0 | 0.736 [0.707, 0.764] | -0.093 [-0.118, -0.067] |
| our search, filters + first stage | 65.6% | 51.5% | 2.6% | 81.0% | 1 | 0.772 [0.740, 0.802] | -0.057 [-0.072, -0.043] |
| our search, filters + both stages | 68.6% | 54.3% | 1.9% | 87.8% | 1 | 0.828 [0.800, 0.856] |  |

Queries with no relevant product in the catalogue (47):

| method | wrong shown | empty results |
| --- | ---: | ---: |
| vector search, description | 30.9% | 0 |
| vector search, description and image | 26.4% | 0 |
| our search, filters + first stage | 18.6% | 1 |
| our search, filters + both stages | 19.3% | 1 |

## catalogue

420 queries with a relevant product in the catalogue, 340 of them with at least ten candidates after the filters; 20 queries with none.

| method | relevant shown | excellent shown | wrong shown | P@1 | empty results | nDCG@10, 10+ candidates | vs our search |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| vector search, description | 64.6% | 55.3% | 12.9% | 80.2% | 0 | 0.764 [0.740, 0.787] | -0.124 [-0.151, -0.097] |
| vector search, description and image | 72.6% | 62.7% | 6.2% | 86.7% | 0 | 0.844 [0.823, 0.864] | -0.044 [-0.065, -0.022] |
| our search, filters + first stage | 78.6% | 67.8% | 3.5% | 85.0% | 15 | 0.837 [0.813, 0.861] | -0.051 [-0.062, -0.040] |
| our search, filters + both stages | 81.6% | 71.6% | 3.5% | 91.0% | 15 | 0.888 [0.867, 0.909] |  |

Queries with no relevant product in the catalogue (20):

| method | wrong shown | empty results |
| --- | ---: | ---: |
| vector search, description | 38.5% | 0 |
| vector search, description and image | 33.0% | 0 |
| our search, filters + first stage | 17.5% | 8 |
| our search, filters + both stages | 16.7% | 8 |
