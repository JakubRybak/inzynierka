# Feature extraction rules for Skirts

Statistics for **1,913 Skirts** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 1 913 | 100,00% |
| `undefined` | 0 | 0,00% |
<!-- /results -->

## `colors`

Extraction exclusively by the LLM: [color rules](../common/colors.md).

Color remains `undefined` after the rule-based stage and is assigned by the LLM using the text and all product images.

## `main_composition`

Rules and keywords: [common/main_composition.md](../common/main_composition.md).

<!-- results:main_composition -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 1 741 | 91,01% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 17 | 0,89% |
| `ambiguous_main_section` | 74 | 3,87% |
| `unmapped_material` | 34 | 1,78% |
| `sum_not_100` | 47 | 2,46% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 1 913 | 100,00% |
<!-- /results -->

## `length`

```text
Column `original_category`
├─ SHORT SKIRTS      → Mini
├─ MID LENGTH SKIRTS → Midi
├─ LONG SKIRTS       → Maxi
└─ else              → exclude the product from the dataset
```

`length` is assigned exclusively from `original_category`, without keywords or LLM extraction.

<!-- results:length -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 1 913 | 100,00% |
<!-- /results -->

## `skirt_silhouette`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:skirt_silhouette -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 168 | 8,78% |
| `undefined` | 1 745 | 91,22% |
<!-- /results -->

## `skirt_type`

```text
Columns `name` and `description`
├─ Other detected       → list containing only Other
├─ number of values ≥ 1 → list of detected values without duplicates
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:skirt_type -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 450 | 23,52% |
| `undefined` | 1 463 | 76,48% |
<!-- /results -->

## `rise`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:rise -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 161 | 8,42% |
| `undefined` | 1 752 | 91,58% |
<!-- /results -->

## Keywords

### `skirt_silhouette`

| Value | Keywords |
| --- | --- |
| `Fitted` | `bodycon`, `body-con`, `figure-hugging`, `body-hugging`, `fitted silhouette`, `fitted skirt` |
| `Straight` | `straight-cut`, `straight cut`, `straight silhouette`, `straight skirt` |
| `A-Line` | `a-line`, `a line`, `fit-and-flare`, `fit and flare` |
| `Other` | None — determined by the LLM |

### `skirt_type`

| Value | Keywords |
| --- | --- |
| `Pleated` | `pleated skirt`, `pleated construction`, `pleated throughout`, `accordion pleats`, `accordion pleated`, `knife pleats`, `knife-pleated`, `box pleats`, `box-pleated`, `sunray pleats`, `sunray-pleated` |
| `Wrap` | `wrap skirt`, `wrap-front skirt`, `wrap-style skirt`, `wrap front`, `wrap-front construction`, `wrap construction` |
| `Asymmetric` | `asymmetric skirt`, `asymmetrical skirt`, `asymmetric hem`, `asymmetrical hem`, `asymmetric hemline`, `asymmetrical hemline`, `asymmetric construction`, `asymmetrical construction`, `high-low hem`, `handkerchief hem` |
| `Tiered` | `tiered skirt`, `tiered construction`, `tiered design`, `tiered hem` |
| `Ruffled` | `ruffled skirt`, `ruffled construction`, `ruffled hem`, `ruffle hem`, `ruffled trim`, `ruffle trim`, `frilled skirt`, `frilled hem`, `frilled trim`, `flounced skirt`, `flounced hem`, `flounce hem` |
| `Other` | None — determined by the LLM |

### `rise`

| Value | Keywords |
| --- | --- |
| `High-Rise` | `high-rise`, `high rise`, `high-waisted`, `high waisted`, `high-waist`, `high waist` |
| `Mid-Rise` | `mid-rise`, `mid rise`, `medium rise`, `regular rise` |
| `Low-Rise` | `low-rise`, `low rise`, `low-waisted`, `low waisted`, `low-waist`, `low waist` |
