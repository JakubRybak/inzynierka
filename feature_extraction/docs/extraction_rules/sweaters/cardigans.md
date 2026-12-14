# Feature extraction rules for Cardigans

Statistics for **904 Cardigans** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 904 | 100,00% |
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
| Assigned | 847 | 93,69% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 6 | 0,66% |
| `ambiguous_main_section` | 21 | 2,32% |
| `unmapped_material` | 11 | 1,22% |
| `sum_not_100` | 19 | 2,10% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 904 | 100,00% |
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
| Assigned | 839 | 92,81% |
| `undefined` | 65 | 7,19% |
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
| Assigned | 23 | 2,54% |
| `undefined` | 881 | 97,46% |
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
| Assigned | 16 | 1,77% |
| `undefined` | 888 | 98,23% |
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
| Assigned | 16 | 1,77% |
| `undefined` | 888 | 98,23% |
<!-- /results -->

## `closure_type`

A single-choice feature assigned exclusively by the LLM.

Values: `Button`, `Open Front`, `Other`.

```text
Every product
└─ closure_type → undefined
```

**Next steps:** extract this feature using the LLM for every product remaining in the dataset.

<!-- results:closure_type -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 904 | 100,00% |
<!-- /results -->

## `neckline`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:neckline -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 250 | 27,65% |
| `undefined` | 654 | 72,35% |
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
| `Slim` | `slim fit`, `slim-fit`, `slim-fitting`, `fitted cardigan`, `close-fitting`, `form-fitting`, `body-hugging` |
| `Regular` | `regular fit`, `regular-fit`, `standard fit`, `classic fit` |
| `Oversized` | `relaxed fit`, `relaxed-fit`, `loose fit`, `loose-fitting`, `boxy fit`, `boxy-fit`, `oversized fit`, `oversize fit`, `oversized hoodie`, `oversize sweater`, `oversized cardigan` |

### `length`

| Value | Keywords |
| --- | --- |
| `Cropped` | `cropped cardigan`, `cropped fit`, `cropped length`, `crop top` |
| `Regular` | `regular length`, `standard length` |
| `Longline` | `longline`, `long-line`, `long length`, `elongated body`, `extended length`, `extended-length` |

### `hood`

| Value | Keywords |
| --- | --- |
| `With Hood` | `hood`, `hoods`, `hooded`, `hoodie` |
| `Without Hood` | None — determined by the LLM. |

### `neckline`

| Value | Keywords |
| --- | --- |
| `Crewneck` | `crewneck`, `crew neck`, `crew-neck` |
| `V-Neck` | `v-neck`, `v neck`, `v-neckline` |
| `High Neck` | `high neck`, `high-neck`, `turtleneck`, `turtle neck`, `roll neck`, `rollneck`, `mock neck`, `mock-neck`, `funnel neck` |
| `Collared` | `spread collar`, `point collar`, `shirt collar`, `polo collar` |
| `Other` | `scoop neck`, `scoop-neck`, `scoop neckline`, `boat neck`, `bateau neck`, `cowl neck`, `square neck`, `sweetheart neckline`, `henley neckline` |
