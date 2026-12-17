# Feature extraction rules for Bombers

Statistics for **1,573 Bombers** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 1,573 | 100,00% |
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
| Assigned | 1,279 | 81,31% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 49 | 3,12% |
| `ambiguous_main_section` | 187 | 11,89% |
| `unmapped_material` | 23 | 1,46% |
| `sum_not_100` | 35 | 2,23% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 1,573 | 100,00% |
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
| Assigned | 924 | 58,74% |
| `Unknown` | 649 | 41,26% |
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
| Assigned | 65 | 4,13% |
| `undefined` | 1,508 | 95,87% |
<!-- /results -->

## `closure_type`

A multiple-choice feature assigned exclusively by the LLM. No duplicates; `Open Front` and `Other` must each appear alone.

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:closure_type -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 1,573 | 100,00% |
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
| Assigned | 255 | 16,21% |
| `undefined` | 1,318 | 83,79% |
<!-- /results -->

## `length`

A single-choice feature assigned exclusively by the LLM (image).

**Next steps:** `undefined` → extract this feature using the LLM (image).

<!-- results:length -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 1,573 | 100,00% |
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
| Assigned | 1,573 | 100,00% |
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
