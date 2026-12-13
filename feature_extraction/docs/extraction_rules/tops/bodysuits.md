# Feature extraction rules for Bodysuits

Statistics for **118 Bodysuits** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 118 | 100,00% |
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
| Assigned | 114 | 96,61% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 0 | 0,00% |
| `ambiguous_main_section` | 3 | 2,54% |
| `unmapped_material` | 0 | 0,00% |
| `sum_not_100` | 1 | 0,85% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 118 | 100,00% |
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
| Assigned | 112 | 94,92% |
| `undefined` | 6 | 5,08% |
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
| Assigned | 96 | 81,36% |
| `undefined` | 22 | 18,64% |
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
| Assigned | 9 | 7,63% |
| `undefined` | 109 | 92,37% |
<!-- /results -->

## `strap_width`

```text
strap_style and columns `name` and `description`
├─ strap_style = Strapless        → Not Applicable
├─ strap_style = Standard Sleeved → Not Applicable
├─ number of values = 1           → detected value
└─ else                           → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:strap_width -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 1 | 0,85% |
| `undefined` | 117 | 99,15% |
<!-- /results -->

## Keywords

### `sleeve_length`

| Value | Keywords |
| --- | --- |
| `Sleeveless` | `sleeveless` |
| `Short Sleeve` | `short sleeve`, `short sleeves`, `short-sleeved` |
| `Three-Quarter Sleeve` | `three-quarter sleeve`, `three-quarter sleeves`, `three-quarter length sleeves`, `3/4 sleeve`, `3/4 sleeves`, `cropped sleeve`, `cropped sleeves`, `cropped-sleeve` |
| `Long Sleeve` | `long sleeve`, `long sleeves`, `long-sleeved` |

### `neckline`

| Value | Keywords |
| --- | --- |
| `Crewneck` | `crewneck`, `crew neck`, `crew-neck` |
| `Scoop Neck` | `scoop neck`, `scoop-neck`, `scoop neckline` |
| `V-Neck` | `v-neck`, `v neck`, `v-neckline` |
| `High Neck` | `high neck`, `high-neck`, `turtleneck`, `turtle neck`, `roll neck`, `rollneck`, `mock neck`, `mock-neck`, `funnel neck` |
| `Other` | `boat neck`, `bateau neck`, `cowl neck`, `square neck`, `sweetheart neckline`, `henley neckline`, `spread collar`, `point collar` |

### `strap_style`

| Value | Keywords |
| --- | --- |
| `Standard` | None — determined by the LLM. |
| `Standard Sleeved` | None — determined by the LLM. |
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
| `Not Applicable` | No keywords — derived from `strap_style = Strapless` or `strap_style = Standard Sleeved`. |
