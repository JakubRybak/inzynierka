# Feature extraction rules for Shirts

Statistics for **4,339 Shirts** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 4,339 | 100,00% |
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
| Assigned | 4,192 | 96,61% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 21 | 0,48% |
| `ambiguous_main_section` | 77 | 1,77% |
| `unmapped_material` | 20 | 0,46% |
| `sum_not_100` | 29 | 0,67% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 4,339 | 100,00% |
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
| Assigned | 4,241 | 97,74% |
| `undefined` | 98 | 2,26% |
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
| Assigned | 275 | 6,34% |
| `undefined` | 4,064 | 93,66% |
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
| Assigned | 94 | 2,17% |
| `undefined` | 4,245 | 97,83% |
<!-- /results -->

## `collar_type`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:collar_type -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 4,173 | 96,17% |
| `undefined` | 166 | 3,83% |
<!-- /results -->

## Keywords

### `sleeve_length`

| Value | Keywords |
| --- | --- |
| `Sleeveless` | `sleeveless` |
| `Short Sleeve` | `short sleeve`, `short sleeves`, `short-sleeved`, `short-sleeve`, `cap sleeve`, `cap sleeves`, `cap-sleeve` |
| `Three-Quarter Sleeve` | `three-quarter sleeve`, `three-quarter sleeves`, `three-quarter-sleeve`, `three quarter sleeve`, `three quarter sleeves`, `3/4 sleeve`, `3/4 sleeves`, `cropped sleeve`, `cropped sleeves`, `cropped-sleeve` |
| `Long Sleeve` | `long sleeve`, `long sleeves`, `long-sleeved`, `long-sleeve` |

### `fit`

| Value | Keywords |
| --- | --- |
| `Slim` | `slim fit`, `slim-fit`, `slim-fitting`, `close-fitting`, `form-fitting`, `body-hugging`, `fitted shirt`, `fitted blouse` |
| `Regular` | `regular fit`, `regular-fit`, `standard fit`, `classic fit` |
| `Oversized` | `relaxed fit`, `relaxed-fit`, `loose fit`, `loose-fitting`, `oversized`, `oversize`, `boxy`, `boxy fit`, `boxy-fit`; `oversized`, `oversize`, `boxy` are ignored when immediately followed by a garment part: `lapel(s)`, `collar(s)`, `pull-tab(s)`, `hood(s)`, `zip(s)`, `zipper(s)`, `pocket(s)`, `button(s)`, `patch(es)`, `cuff(s)`, `logo(s)`, `buckle(s)`, `hardware`, `tab(s)`, `sleeves`, `shoulders`, `hem` |

### `length`

| Value | Keywords |
| --- | --- |
| `Cropped` | `cropped shirt`, `cropped blouse`, `cropped top`, `crop top`, `cropped fit`, `cropped length` |
| `Regular` | `regular length`, `standard length` |
| `Longline` | `longline`, `long-line`, `long length`, `elongated body`, `extended length`, `extended-length`, `tunic`, `overlong fit`, `overlong shirt`, `overlong blouse`; `tunic` is ignored in the phrase `tunic collar` |

### `collar_type`

| Value | Keywords |
| --- | --- |
| `Point Collar` | `spread collar`, `point collar`, `pointed collar`, `button-down collar`, `button down collar`, `classic collar`, `cutaway collar`, `shirt collar`; ignore matches in the phrase `open spread collar` |
| `Camp Collar` | `camp collar`, `cuban collar`, `revere collar`, `resort collar`, `notched lapel collar`, `open spread collar` |
| `Stand Collar` | `stand collar`, `stand-up collar`, `band collar`, `mandarin collar`, `tunic collar`, `funnel collar`, `funnel neck`, `mock neck`, `mock-neck`, `high neck`, `high-neck`, `turtleneck`, `turtle neck`, `roll neck`, `rollneck` |
| `Collarless` | `collarless`, `crewneck`, `crew neck`, `crew-neck`, `v-neck`, `v neck`, `y-neck`, `scoop neck` |
| `Other` | `wing collar`, `wingtip collar`, `tuxedo collar`, `peter pan collar`, `shawl collar`, `sailor collar` |
