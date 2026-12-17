# Feature extraction rules for Sweatshirts

Statistics for **3,432 Sweatshirts** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 3 432 | 100,00% |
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
| Assigned | 3 229 | 94,09% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 22 | 0,64% |
| `ambiguous_main_section` | 134 | 3,90% |
| `unmapped_material` | 13 | 0,38% |
| `sum_not_100` | 34 | 0,99% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 3 432 | 100,00% |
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
| Assigned | 3 387 | 98,69% |
| `undefined` | 45 | 1,31% |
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
| Assigned | 69 | 2,01% |
| `undefined` | 3 363 | 97,99% |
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
| Assigned | 19 | 0,55% |
| `undefined` | 3 413 | 99,45% |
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
| Assigned | 16 | 0,47% |
| `undefined` | 3 416 | 99,53% |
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
| Assigned | 3 337 | 97,23% |
| `undefined` | 95 | 2,77% |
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
| `Slim` | `slim fit`, `slim-fit`, `slim-fitting`, `fitted sweatshirt`, `fitted pullover`, `close-fitting`, `form-fitting`, `body-hugging` |
| `Regular` | `regular fit`, `regular-fit`, `standard fit`, `classic fit` |
| `Oversized` | `relaxed fit`, `relaxed-fit`, `loose fit`, `loose-fitting`, `boxy fit`, `boxy-fit`, `oversized fit`, `oversize fit`, `oversized hoodie`, `oversize sweater`, `oversized cardigan` |

### `length`

| Value | Keywords |
| --- | --- |
| `Cropped` | `cropped sweatshirt`, `cropped pullover`, `cropped fit`, `cropped length`, `crop top` |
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
| `High Neck` | `high neck`, `high-neck`, `turtleneck`, `turtle neck`, `roll neck`, `rollneck`, `mock neck`, `mock-neck`, `funnel neck` |
| `Other` | `scoop neck`, `scoop-neck`, `scoop neckline`, `v-neck`, `v neck`, `v-neckline`, `spread collar`, `point collar`, `shirt collar`, `polo collar`, `boat neck`, `bateau neck`, `cowl neck`, `square neck`, `sweetheart neckline`, `henley neckline` |
