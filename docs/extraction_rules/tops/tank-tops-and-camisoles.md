# Feature extraction rules for Tank tops & Camisoles

Statistics for **1,020 Tank tops & Camisoles** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 1 020 | 100,00% |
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
| Assigned | 931 | 91,27% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 5 | 0,49% |
| `ambiguous_main_section` | 43 | 4,22% |
| `unmapped_material` | 9 | 0,88% |
| `sum_not_100` | 32 | 3,14% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 1 020 | 100,00% |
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
| Assigned | 637 | 62,45% |
| `undefined` | 383 | 37,55% |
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
| Assigned | 131 | 12,84% |
| `undefined` | 889 | 87,16% |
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
| Assigned | 35 | 3,43% |
| `undefined` | 985 | 96,57% |
<!-- /results -->

## `strap_style`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:strap_style -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 143 | 14,02% |
| `undefined` | 877 | 85,98% |
<!-- /results -->

## `strap_width`

```text
strap_style and columns `name` and `description`
├─ strap_style = Strapless → Not Applicable
├─ number of values = 1    → detected value
└─ else                    → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

**Dependency:** `strap_width = Not Applicable` if and only if `strap_style = Strapless`, including after LLM extraction. A conflict with a previously assigned feature requires review; keyword results are not overwritten.

<!-- results:strap_width -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 19 | 1,86% |
| `undefined` | 1 001 | 98,14% |
<!-- /results -->

## Keywords

### `neckline`

| Value | Keywords |
| --- | --- |
| `Crewneck` | `crewneck`, `crew neck`, `crew-neck` |
| `Scoop Neck` | `scoop neck`, `scoop-neck`, `scoop neckline` |
| `V-Neck` | `v-neck`, `v neck`, `v-neckline` |
| `High Neck` | `high neck`, `high-neck`, `turtleneck`, `turtle neck`, `roll neck`, `rollneck`, `mock neck`, `mock-neck`, `funnel neck` |
| `Other` | `boat neck`, `bateau neck`, `cowl neck`, `square neck`, `sweetheart neckline`, `henley neckline`, `spread collar`, `point collar` |

### `fit`

| Value | Keywords |
| --- | --- |
| `Slim` | `slim fit`, `slim-fit`, `slim-fitting`, `fitted tank`, `fitted tank top`, `fitted camisole`, `fitted cami`, `close-fitting`, `form-fitting`, `body-hugging` |
| `Regular` | `regular fit`, `regular-fit`, `standard fit`, `classic fit` |
| `Oversized` | `relaxed fit`, `relaxed-fit`, `loose fit`, `loose-fitting`, `oversized`, `oversize`, `boxy fit`, `boxy-fit` |

### `length`

| Value | Keywords |
| --- | --- |
| `Cropped` | `cropped tank`, `cropped tank top`, `cropped camisole`, `cropped cami`, `cropped fit`, `cropped length`, `crop top` |
| `Regular` | `regular length`, `standard length` |
| `Longline` | `longline`, `long-line`, `long length`, `elongated body`, `extended length`, `extended-length` |

### `strap_style`

| Value | Keywords |
| --- | --- |
| `Standard` | None — determined by the LLM. |
| `Racerback` | `racerback`, `racer back`, `racer-back` |
| `Halter` | `halter`, `halterneck`, `halter neck`, `halter-neck` |
| `One-Shoulder` | `one shoulder`, `one-shoulder`, `single shoulder`, `single-shoulder` |
| `Strapless` | `strapless` |
| `Off-Shoulder` | `off shoulder`, `off-shoulder`, `off the shoulder`, `off-the-shoulder` |
| `Other` | None — determined by the LLM. |

### `strap_width`

| Value | Keywords |
| --- | --- |
| `Wide` | `wide straps`, `wide shoulder straps`, `broad straps`, `broad shoulder straps` |
| `Spaghetti` | `spaghetti straps`, `spaghetti shoulder straps`, `thin straps`, `thin shoulder straps`, `narrow straps`, `narrow shoulder straps` |
| `Other` | None — determined by the LLM |
| `Not Applicable` | No keywords — derived exclusively from `strap_style = Strapless`. |
