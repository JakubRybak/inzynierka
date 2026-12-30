# Search as a program against vector search alone

Test queries read by the real parser. The vector search orders the whole catalogue without the parser; our search orders the products that pass the parser's filters, so the methods return result sets of different sizes. The main measures are therefore about the shown products: the share of them graded relevant (2 or 3), excellent (3) and wrong (0), averaged over the queries with a result; P@1, with an empty result counted as a miss; and the queries with an empty result. nDCG@10 assumes ten results, so it is given only for the queries whose filters leave at least ten candidates, with the ideal order of every graded product of the query.

## benchmark_parser

321 queries with a relevant product in the catalogue, 273 of them with at least ten candidates after the filters; 29 queries with none.

| method | relevant shown | excellent shown | wrong shown | P@1 | empty results | nDCG@10, 10+ candidates | vs our search |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| vector search, description | 55.5% | 41.8% | 14.7% | 68.8% | 0 | 0.634 [0.603, 0.666] | -0.193 [-0.223, -0.165] |
| vector search, description and image | 65.9% | 51.5% | 7.9% | 77.9% | 0 | 0.750 [0.721, 0.777] | -0.078 [-0.103, -0.054] |
| our search, filters + first stage | 70.7% | 56.3% | 3.4% | 81.0% | 4 | 0.774 [0.742, 0.803] | -0.054 [-0.066, -0.042] |
| our search, filters + both stages | 74.1% | 60.5% | 3.0% | 85.7% | 4 | 0.828 [0.800, 0.854] |  |

Queries with no relevant product in the catalogue (29):

| method | wrong shown | empty results |
| --- | ---: | ---: |
| vector search, description | 30.7% | 0 |
| vector search, description and image | 23.4% | 0 |
| our search, filters + first stage | 20.6% | 1 |
| our search, filters + both stages | 18.8% | 1 |

## catalogue

433 queries with a relevant product in the catalogue, 374 of them with at least ten candidates after the filters; 7 queries with none.

| method | relevant shown | excellent shown | wrong shown | P@1 | empty results | nDCG@10, 10+ candidates | vs our search |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| vector search, description | 74.3% | 64.6% | 10.3% | 84.5% | 0 | 0.786 [0.764, 0.808] | -0.110 [-0.136, -0.085] |
| vector search, description and image | 83.5% | 74.5% | 3.7% | 92.1% | 0 | 0.886 [0.868, 0.902] | -0.011 [-0.030, +0.012] |
| our search, filters + first stage | 83.0% | 74.2% | 3.2% | 84.8% | 25 | 0.853 [0.829, 0.877] | -0.043 [-0.054, -0.032] |
| our search, filters + both stages | 85.7% | 78.7% | 3.0% | 89.1% | 25 | 0.896 [0.875, 0.917] |  |

Queries with no relevant product in the catalogue (7):

| method | wrong shown | empty results |
| --- | ---: | ---: |
| vector search, description | 50.0% | 0 |
| vector search, description and image | 48.6% | 0 |
| our search, filters + first stage | 0.0% | 4 |
| our search, filters + both stages | 0.0% | 4 |
