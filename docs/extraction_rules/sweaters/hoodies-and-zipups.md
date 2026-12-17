# Feature extraction rules for Hoodies & Zipups

Statistics for **2,779 Hoodies & Zipups** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 2 779 | 100,00% |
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
| Assigned | 2 616 | 94,13% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 13 | 0,47% |
| `ambiguous_main_section` | 99 | 3,56% |
| `unmapped_material` | 15 | 0,54% |
| `sum_not_100` | 36 | 1,30% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 2 779 | 100,00% |
<!-- /results -->

## `sleeve_length`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:sleeve_length -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 2 705 | 97,34% |
| `undefined` | 74 | 2,66% |
<!-- /results -->

## `fit`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:fit -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 60 | 2,16% |
| `undefined` | 2 719 | 97,84% |
<!-- /results -->

## `length`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:length -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 17 | 0,61% |
| `undefined` | 2 762 | 99,39% |
<!-- /results -->

## `hood`

```text
Columns `name` and `description`
├─ keyword With Hood → With Hood
└─ else              → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:hood -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 2 400 | 86,36% |
| `undefined` | 379 | 13,64% |
<!-- /results -->

## `closure_type`

A single-choice feature assigned exclusively by the LLM.

Values: `Pullover`, `Zip`, `Half-Zip`, `Other`.

```text
Every product
└─ closure_type → undefined
```

**Next steps:** extract this feature using the LLM for every product remaining in the dataset.

<!-- results:closure_type -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 2 779 | 100,00% |
<!-- /results -->

## Keywords

### `sleeve_length`

| Value | Keywords |
| --- | --- |
| `Sleeveless` | `sleeveless` |
| `Short Sleeve` | `short sleeve`, `short sleeves`, `short-sleeved` |
| `Three-Quarter Sleeve` | `three-quarter sleeve`, `three-quarter sleeves`, `three-quarter length sleeves`, `3/4 sleeve`, `3/4 sleeves`, `cropped sleeve`, `cropped sleeves`, `cropped-sleeve` |
| `Long Sleeve` | `long sleeve`, `long sleeves`, `long-sleeved` |

### `fit`

| Value | Keywords |
| --- | --- |
| `Slim` | `slim fit`, `slim-fit`, `slim-fitting`, `fitted hoodie`, `fitted sweatshirt`, `fitted pullover`, `fitted zip-up`, `close-fitting`, `form-fitting`, `body-hugging` |
| `Regular` | `regular fit`, `regular-fit`, `standard fit`, `classic fit` |
| `Oversized` | `relaxed fit`, `relaxed-fit`, `loose fit`, `loose-fitting`, `boxy fit`, `boxy-fit`, `oversized fit`, `oversize fit`, `oversized hoodie`, `oversize sweater`, `oversized cardigan` |

### `length`

| Value | Keywords |
| --- | --- |
| `Cropped` | `cropped hoodie`, `cropped sweatshirt`, `cropped pullover`, `cropped zip-up`, `cropped fit`, `cropped length`, `crop top` |
| `Regular` | `regular length`, `standard length` |
| `Longline` | `longline`, `long-line`, `long length`, `elongated body`, `extended length`, `extended-length` |

### `hood`

| Value | Keywords |
| --- | --- |
| `With Hood` | `hood`, `hoods`, `hooded`, `hoodie` |
| `Without Hood` | None — determined by the LLM. |
