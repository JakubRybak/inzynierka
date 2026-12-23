# Feature extraction rules for Shorts

Statistics for **2,053 Shorts** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 2,053 | 100,00% |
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
| Assigned | 1,911 | 93,08% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 27 | 1,32% |
| `ambiguous_main_section` | 51 | 2,48% |
| `unmapped_material` | 24 | 1,17% |
| `sum_not_100` | 40 | 1,95% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 2,053 | 100,00% |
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
| Assigned | 1,272 | 61,96% |
| `undefined` | 781 | 38,04% |
<!-- /results -->

## `waistband_type`

```text
Column `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:waistband_type -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 1,563 | 76,13% |
| `undefined` | 490 | 23,87% |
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
| Assigned | 82 | 3,99% |
| `undefined` | 1,971 | 96,01% |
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
| Assigned | 344 | 16,76% |
| `undefined` | 1,709 | 83,24% |
<!-- /results -->

## `shorts_type`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:shorts_type -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 752 | 36,63% |
| `undefined` | 1,301 | 63,37% |
<!-- /results -->

## Keywords

### `fit`

| Value | Keywords |
| --- | --- |
| `Skinny` | `skinny`, `skinny-fit`, `super skinny` |
| `Slim` | `slim`, `slim-fit`, `slim-cut` |
| `Regular` | `regular fit`, `regular-fit`, `classic fit`, `standard fit` |
| `Relaxed` | `relaxed`, `relaxed-fit`, `loose`, `loose-fit`, `loose-fitting`, `baggy`, `oversized`, `oversize`, `boyfriend`, `slouchy` |

### `waistband_type`

| Value | Keywords |
| --- | --- |
| `Elasticized` | `elasticized waistband`, `elasticised waistband`, `elastic waistband`, `elasticized waist`, `elasticised waist`, `rib knit waistband`, `ribbed waistband`, `ribbed knit waistband`, `drawstring`, `drawstrings`, `bungee`, `pull-on` |
| `Other` | `paperbag`, `paper bag`, `tie-waist`, `tie waist`, `wrap waist` |
| `Structured` | `zip-fly`, `zip fly`, `button-fly`, `button fly`, `belt loop`, `belt loops`, `hook-and-eye`, `hook and eye`, `hook-and-bar`, `hook and bar` |

### `length`

| Value | Keywords |
| --- | --- |
| `Short` | `short shorts`, `short-length shorts`, `short length shorts`, `mini shorts`, `hot pants`, `hotpants` |
| `Mid-Length` | `mid-length`, `mid length`, `mid-thigh`, `mid thigh` |
| `Long` | `long shorts`, `long-length shorts`, `long length shorts`, `knee-length`, `knee length`, `bermuda`, `bermudas` |

### `rise`

| Value | Keywords |
| --- | --- |
| `High-Rise` | `high-rise`, `high rise`, `high-waisted`, `high waisted`, `high-waist`, `high waist` |
| `Mid-Rise` | `mid-rise`, `mid rise`, `medium rise`, `regular rise` |
| `Low-Rise` | `low-rise`, `low rise`, `low-waisted`, `low waisted`, `low-waist`, `low waist` |

### `shorts_type`

| Value | Keywords |
| --- | --- |
| `Denim` | `denim`, `jean shorts` |
| `Cargo` | `cargo` |
| `Sweatshorts` | `sweatshorts`, `sweat shorts`, `sweat-shorts`, `terry shorts`, `terrycloth shorts`, `fleece shorts`, `lounge shorts` |
| `Athletic` | `athletic shorts`, `running shorts`, `training shorts`, `gym shorts`, `basketball shorts`, `track shorts` |
| `Tailored` | `tailored`, `dress shorts`, `formal shorts` |
| `Other` | None — determined by the LLM |
