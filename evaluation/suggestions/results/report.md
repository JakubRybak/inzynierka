# Suggestions of the search bar on the AmazonQAC test set

1013 of 20000 test searches name one of the 22 categories and pass the filters (755 use only words the search knows); halves by query id: dev 518, test 495. A suggestion is right when it is the shopper's search, plural endings and stop words aside; first 8 suggestions.

## test

| rows | n | catalog: success / MRR / any | shopper queries: success / MRR / any | both: success / MRR / any |
| --- | ---: | ---: | ---: | ---: |
| all | 495 | 14.7% / 0.126 / 52% | 24.8% / 0.164 / 66% | 32.1% / 0.225 / 85% |
| answerable | 369 | 16.5% / 0.148 / 53% | 33.3% / 0.220 / 77% | 39.3% / 0.274 / 91% |
| search among the shopper queries | 274 | 20.1% / 0.177 / 54% | 44.9% / 0.296 / 84% | 49.3% / 0.339 / 93% |
| search not among them | 221 | 8.1% / 0.063 / 49% | 0.0% / 0.000 / 44% | 10.9% / 0.084 / 74% |
| prefix is not the start of the search | 133 | 2.3% / 0.023 / 47% | 0.0% / 0.000 / 36% | 8.3% / 0.060 / 73% |

## dev

| rows | n | catalog: success / MRR / any | shopper queries: success / MRR / any | both: success / MRR / any |
| --- | ---: | ---: | ---: | ---: |
| all | 518 | 13.9% / 0.122 / 49% | 19.3% / 0.126 / 62% | 29.3% / 0.205 / 84% |
| answerable | 386 | 14.0% / 0.130 / 52% | 25.6% / 0.167 / 70% | 34.5% / 0.232 / 89% |
| search among the shopper queries | 260 | 15.0% / 0.144 / 50% | 38.5% / 0.252 / 79% | 44.6% / 0.295 / 92% |
| search not among them | 258 | 12.8% / 0.100 / 48% | 0.0% / 0.000 / 45% | 14.0% / 0.113 / 75% |
| prefix is not the start of the search | 136 | 2.9% / 0.026 / 43% | 0.0% / 0.000 / 29% | 7.4% / 0.051 / 69% |

## Time per prefix

| way | p50 ms | p99 ms |
| --- | ---: | ---: |
| catalog | 1.1 | 7.5 |
| shopper queries | 0.1 | 1.1 |
| both | 1.2 | 7.3 |

## Dev searches the search bar missed (answerable, first 25)

| prefix | search |
| --- | --- |
| formal dr | formal dress for bust |
| vintahe country music  | vintage country music tshirts for women |
| mermadress | mermaid dress |
| b | black vest |
| slmini dress | sliver mini dress |
| b | brown skirt woman |
| wome | womens high rise pants |
| womens hallowe | womens orange sweat pants |
| white he | white jeans |
| lear | leather vest top for women |
| orange spolo | orange striped polo |
| lif | light blue mens dress shirt |
| blue be ki | blue be kind shirt |
| fleece lin | fleece lined pants |
| black over | black oversized hoodie |
| w | womens ribbed bodysuit |
| mens tru | mens trucker jacket |
| high | high waisted skirts |
| belted lo | belted long sleeve maxi dress |
| ladies lsu shirt | ladies sweatshirts |
| vel | velvet blazer jackets for women |
| jeamini skirt | jean mini skirt |
| champion per | champion performance shirt |
| cancsweat shirt | cancer sweat shirt |
| cre | cream colored blouse |
