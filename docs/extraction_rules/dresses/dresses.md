# Feature extraction rules for Dresses

Statistics for **2,600 Dresses** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 2 600 | 100,00% |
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
| Assigned | 2 359 | 90,73% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 28 | 1,08% |
| `ambiguous_main_section` | 134 | 5,15% |
| `unmapped_material` | 34 | 1,31% |
| `sum_not_100` | 45 | 1,73% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 2 600 | 100,00% |
<!-- /results -->

## `length`

```text
Column `original_category`
├─ SHORT DRESSES      → Mini
├─ MID LENGTH DRESSES → Midi
├─ LONG DRESSES       → Maxi
└─ else               → exclude the product from the dataset
```

`length` is assigned exclusively from `original_category`, without keywords or LLM extraction.

<!-- results:length -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 2 600 | 100,00% |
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
| Assigned | 2 348 | 90,31% |
| `undefined` | 252 | 9,69% |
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
| Assigned | 1 950 | 75,00% |
| `undefined` | 650 | 25,00% |
<!-- /results -->

## `dress_silhouette`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:dress_silhouette -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 192 | 7,38% |
| `undefined` | 2 408 | 92,62% |
<!-- /results -->

## `dress_type`

```text
Columns `name` and `description`
├─ `Other` detected     → `Other`
├─ number of values ≥ 1 → list of detected values without duplicates
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:dress_type -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 490 | 18,85% |
| `undefined` | 2 110 | 81,15% |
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
| Assigned | 114 | 4,38% |
| `undefined` | 2 486 | 95,62% |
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
| Assigned | 27 | 1,04% |
| `undefined` | 2 573 | 98,96% |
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
| `Collared` | `spread collar`, `point collar`, `shirt collar`, `polo collar` |
| `Other` | `boat neck`, `bateau neck`, `cowl neck`, `square neck`, `sweetheart neckline`, `henley neckline` |

### `dress_silhouette`

| Value | Keywords |
| --- | --- |
| `Fitted` | `bodycon`, `body-con`, `figure-hugging`, `body-hugging`, `fitted silhouette`, `fitted dress` |
| `Straight` | `straight-cut`, `straight cut`, `straight silhouette`, `shift dress` |
| `A-Line` | `a-line`, `a line`, `fit-and-flare`, `fit and flare` |
| `Other` | None — determined by the LLM |

### `dress_type`

| Value | Keywords |
| --- | --- |
| `Slip` | `slip dress`, `camisole dress`, `cami dress` |
| `Shirt Dress` | `shirt dress`, `shirtdress`; ignore matches in the phrase `t-shirt dress` |
| `Wrap` | `wrap dress`, `wrap-style dress`, `wrap-front dress` |
| `Sweater Dress` | `sweater dress`, `jumper dress` |
| `Sweatshirt Dress` | `sweatshirt dress`, `hoodie dress`, `hooded sweatshirt dress` |
| `T-Shirt Dress` | `t-shirt dress`, `tee dress`, `tshirt dress` |
| `Other` | None — determined by the LLM |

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
