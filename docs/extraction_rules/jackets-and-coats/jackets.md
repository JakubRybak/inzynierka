# Feature extraction rules for Jackets

Statistics for **4,045 Jackets** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 4,045 | 100,00% |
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
| Assigned | 3,241 | 80,12% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 365 | 9,02% |
| `ambiguous_main_section` | 328 | 8,11% |
| `unmapped_material` | 49 | 1,21% |
| `sum_not_100` | 62 | 1,53% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 4,045 | 100,00% |
<!-- /results -->

## `lining_composition`

```text
Column `composition` – sections Lining, Body lining, Lining N (N is any number)
├─ ≥ 2 sections         → Unknown
├─ 1 section            → parse as main_composition
│  ├─ valid composition → save composition
│  └─ else              → Unknown
└─ no sections          → column `description`
   ├─ keyword Unlined   → Unlined
   └─ else              → Unknown
```

**Next steps:** `Unknown` → final value, with no LLM extraction.

<!-- results:lining_composition -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 1,880 | 46,48% |
| `Unknown` | 2,165 | 53,52% |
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
| Assigned | 948 | 23,44% |
| `undefined` | 3,097 | 76,56% |
<!-- /results -->

## `jacket_style`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:jacket_style -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 1,784 | 44,10% |
| `undefined` | 2,261 | 55,90% |
<!-- /results -->

## `closure_type`

A multiple-choice feature assigned exclusively by the LLM. No duplicates; `Open Front` and `Other` must each appear alone.

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:closure_type -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 4,045 | 100,00% |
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
| Assigned | 3,244 | 80,20% |
| `undefined` | 801 | 19,80% |
<!-- /results -->

## `insulation`

```text
Columns `name`, `description`, and `composition`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:insulation -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 1,162 | 28,73% |
| `undefined` | 2,883 | 71,27% |
<!-- /results -->

## `length`

A single-choice feature assigned exclusively by the LLM (image).

**Next steps:** `undefined` → extract this feature using the LLM (image).

<!-- results:length -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 4,045 | 100,00% |
<!-- /results -->

## `fit`

```text
Columns `name` and `description`
├─ keyword Oversized → Oversized
└─ else              → Regular
```

<!-- results:fit -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 4,045 | 100,00% |
| `undefined` | 0 | 0,00% |
<!-- /results -->

## Keywords

### `lining_composition`

Materials as listed in [common/main_composition.md](../common/main_composition.md).

| Value | Keywords |
| --- | --- |
| `Unlined` | `unlined` |
| `Unknown` | No keywords. |

### `hood`

| Value | Keywords |
| --- | --- |
| `With Hood` | `hood`, `hoods`, `hooded`, `hoodie` |
| `Without Hood` | None — determined by the LLM. |

### `jacket_style`

| Value | Keywords |
| --- | --- |
| `Biker` | `biker`, `moto`, `motorcycle` |
| `Windbreaker` | `windbreaker`, `windbreakers`, `wind breaker`, `anorak` |
| `Denim` | `denim`, `jean jacket`, `chambray` |
| `Other` | `trucker`, `coach`, `coaches`, `military jacket`, `field jacket`, `utility jacket`, `harrington`, `track jacket`, `shirt jacket`, `shirt-jacket`, `overshirt`, `safari`, `kimono`, `blouson`, `puffer`, `bomber`, `varsity`, `flight jacket`, `aviator`, `workwear`, `chore`, `m65`, `m-65`, `rain jacket`, `souvenir` |

### `collar_type`

| Value | Keywords |
| --- | --- |
| `Lapel Collar` | `lapel`, `lapels`, `shawl collar`, `notched collar` |
| `Point Collar` | `spread collar`, `point collar`, `pointed collar`, `button-down collar`, `shirt collar`, `classic collar` |
| `Stand Collar` | `stand collar`, `stand-up collar`, `band collar`, `mandarin collar`, `funnel collar`, `high neck`, `high-neck`, `turtleneck`, `turtle neck`, `roll neck`, `rollneck`, `mock neck`, `mock-neck`, `funnel neck` |
| `Other` | `collarless`, `crewneck`, `crew neck`, `crew-neck`, `v-neck`, `v neck`, `y-neck`, `scoop neck`, `peter pan collar` |

### `insulation`

| Value | Keywords |
| --- | --- |
| `Down` | `down-filled`, `down-fill`, `down-filling`, `goose down`, `duck down`, `quilted down`, `feather`, `feathers`, `down jacket`, `down coat`, `down vest`, `down bomber`, `down parka`, `down gilet`, `down aviator`, `down blouson`, `down puffer` |
| `Shearling Lined` | `shearling-lined`, `shearling lining`, `lined in shearling`, `shearling jacket`, `shearling coat`, `shearling vest`, `shearling bomber`, `shearling parka`, `shearling gilet`, `shearling aviator`, `shearling blouson`; ignore matches in the phrase `faux shearling`; ignore matches when a keyword containing `lined` / `lining` is immediately followed by `at hood`, `at collar`, `hood`, or `collar` (e.g. `fur-lined hood`) |
| `Fleece Lined` | `fleece-lined`, `fleece lining`, `lined in fleece`, `sherpa-lined`, `sherpa lining`, `teddy-lined`, `teddy lining`, `faux-shearling-lined`, `faux-shearling lining`, `pile-lined`, `pile lining`, `fleece jacket`, `fleece coat`, `fleece vest`, `fleece bomber`, `fleece parka`, `fleece gilet`, `fleece aviator`, `fleece blouson`, `sherpa jacket`, `sherpa coat`, `sherpa vest`, `sherpa bomber`, `sherpa parka`, `sherpa gilet`, `sherpa aviator`, `sherpa blouson`, `faux-shearling jacket`, `faux-shearling coat`, `faux-shearling vest`, `faux-shearling bomber`, `faux-shearling parka`, `faux-shearling gilet`, `faux-shearling aviator`, `faux-shearling blouson`, `pile jacket`, `pile coat`, `pile vest`, `pile bomber`, `pile parka`, `pile gilet`, `pile aviator`, `pile blouson`; ignore matches when a keyword containing `lined` / `lining` is immediately followed by `at hood`, `at collar`, `hood`, or `collar` (e.g. `fur-lined hood`) |
| `Other` | `fur-lined`, `fur lining`, `lined in fur`, `lined in faux fur`, `faux-fur-lined`, `faux-fur lining`; ignore matches when a keyword containing `lined` / `lining` is immediately followed by `at hood`, `at collar`, `hood`, or `collar` (e.g. `fur-lined hood`) |
| `Synthetic Padding` | `insulated`, `insulation`, `wadding`, `wadded`, `primaloft`, `thinsulate`, `puffer`, `puffy`, `quilted lining`, `padded jacket`, `padded coat`, `padded vest`, `padded bomber`, `padded parka`, `padded gilet`, `padded aviator`, `padded blouson`, `quilted jacket`, `quilted coat`, `quilted vest`, `quilted bomber`, `quilted parka`, `quilted gilet`, `quilted aviator`, `quilted blouson` |
| `Uninsulated` | `unlined`, `unpadded`, `uninsulated`, `non-insulated` |

### `fit`

| Value | Keywords |
| --- | --- |
| `Oversized` | `relaxed fit`, `relaxed-fit`, `loose fit`, `loose-fit`, `loose-fitting`, `oversized`, `oversize`, `boxy`, `boxy fit`, `boxy-fit`, `cocoon`, `slouchy`; `oversized`, `oversize`, `boxy`, `cocoon`, `slouchy` are ignored when immediately followed by a garment part: `lapel(s)`, `collar(s)`, `pull-tab(s)`, `hood(s)`, `zip(s)`, `zipper(s)`, `pocket(s)`, `button(s)`, `patch(es)`, `cuff(s)`, `logo(s)`, `buckle(s)`, `hardware`, `tab(s)`, `sleeves`, `shoulders`, `hem`; or in the phrases `oversized notched lapel`, `oversized peak lapel`, `oversized hoop pull-tab`, `oversized textile pull-tab`, `oversized spread collar`, `oversized funnel collar`, `slouchy funnel collar`, `oversized resin buckle` |
| `Regular` | No keywords — absence of `Oversized`. |
