# Feature extraction rules for Jeans

Statistics for **3,704 Jeans** (train + validation). “Assigned” indicates a result consistent with the rules, rather than manually verified correctness.

## `gender`

Rules and keywords: [common/gender.md](../common/gender.md).

<!-- results:gender -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 3,704 | 100,00% |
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
| Assigned | 3,571 | 96,41% |
| `undefined` | 0 | 0,00% |
| `unparsed_composition` | 29 | 0,78% |
| `ambiguous_main_section` | 21 | 0,57% |
| `unmapped_material` | 34 | 0,92% |
| `sum_not_100` | 49 | 1,32% |
<!-- /results -->

## `pattern`

Rules: [common/pattern.md](../common/pattern.md). A single-choice feature assigned exclusively by the LLM.

<!-- results:pattern -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 0 | 0,00% |
| `undefined` | 3,704 | 100,00% |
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
| Assigned | 2,886 | 77,92% |
| `undefined` | 818 | 22,08% |
<!-- /results -->

## `leg_shape`

```text
Columns `name` and `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:leg_shape -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 752 | 20,30% |
| `undefined` | 2,952 | 79,70% |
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
| Assigned | 499 | 13,47% |
| `undefined` | 3,205 | 86,53% |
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
| Assigned | 1,942 | 52,43% |
| `undefined` | 1,762 | 47,57% |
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
| Assigned | 3,441 | 92,90% |
| `undefined` | 263 | 7,10% |
<!-- /results -->

## `cuff_style`

```text
Column `description`
├─ number of values = 1 → detected value
└─ else                 → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:cuff_style -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 433 | 11,69% |
| `undefined` | 3,271 | 88,31% |
<!-- /results -->

## `distressing`

```text
Columns `name` and `description`
├─ `Clean` and another value detected → undefined
├─ number of values ≥ 1               → list of detected values without duplicates
└─ else                               → undefined
```

**Next steps:** `undefined` → extract this feature using the LLM.

<!-- results:distressing -->
| Result | Products | % |
| --- | ---: | ---: |
| Assigned | 2,577 | 69,57% |
| `undefined` | 1,127 | 30,43% |
<!-- /results -->

## Keywords

### `fit`

| Value | Keywords |
| --- | --- |
| `Skinny` | `skinny`, `skinny-fit`, `super skinny` |
| `Slim` | `slim`, `slim-fit`, `slim-cut` |
| `Regular` | `regular fit`, `regular-fit`, `classic fit`, `standard fit` |
| `Relaxed` | `relaxed`, `relaxed-fit`, `loose`, `loose-fit`, `loose-fitting`, `baggy`, `oversized`, `oversize`, `boyfriend`, `slouchy` |

### `leg_shape`

| Value | Keywords |
| --- | --- |
| `Straight` | `straight-leg`, `straight leg`, `straight-fit`, `straight fit`, `straight-cut`, `straight jeans`, `straight trousers`, `straight pants` |
| `Tapered` | `tapered`, `tapering`, `carrot`, `jogger`, `joggers` |
| `Wide-Leg` | `wide-leg`, `wide leg`, `wide trousers`, `wide jeans`, `wide pants`, `wide lounge pants`, `palazzo`, `culotte`, `culottes` |
| `Flared` | `flared`, `flare`, `bootcut`, `boot-cut`, `bell-bottom`, `bell-bottoms` |
| `Other` | `sarouel`, `harem`, `drop-crotch`, `drop crotch`, `dropped crotch`, `balloon`, `jodhpur`, `jodhpurs` |

### `length`

| Value | Keywords |
| --- | --- |
| `Cropped` | `cropped`, `crop`, `capri`, `capris`, `three-quarter`, `7/8`, `ankle-grazing`, `ankle grazing`, `above ankle`, `culotte`, `culottes` |
| `Full-Length` | `full-length leg`, `floor-length`, `floor length`, `extra-long`, `long jeans`, `long trousers`, `long pants` |

### `rise`

| Value | Keywords |
| --- | --- |
| `High-Rise` | `high-rise`, `high rise`, `high-waisted`, `high waisted`, `high-waist`, `high waist` |
| `Mid-Rise` | `mid-rise`, `mid rise`, `medium rise`, `regular rise` |
| `Low-Rise` | `low-rise`, `low rise`, `low-waisted`, `low waisted`, `low-waist`, `low waist` |

### `waistband_type`

| Value | Keywords |
| --- | --- |
| `Elasticized` | `elasticized waistband`, `elasticised waistband`, `elastic waistband`, `elasticized waist`, `elasticised waist`, `rib knit waistband`, `ribbed waistband`, `ribbed knit waistband`, `drawstring`, `drawstrings`, `bungee`, `pull-on` |
| `Other` | `paperbag`, `paper bag`, `tie-waist`, `tie waist`, `wrap waist` |
| `Structured` | `zip-fly`, `zip fly`, `button-fly`, `button fly`, `belt loop`, `belt loops`, `hook-and-eye`, `hook and eye`, `hook-and-bar`, `hook and bar` |

### `cuff_style`

| Value | Keywords |
| --- | --- |
| `Zippered Cuff` | `zippered vent`, `zippered vents`, `zip vent`, `zip vents`, `zippered ankle cuffs`, `zippered cuffs`, `zipped cuffs`, `zip at cuffs`, `zip closure at cuffs`, `zippered at`, `zipped at`, `zippered hem`, `zip at hem` |
| `Elasticized Cuff` | `rib knit cuffs`, `rib knit ankle cuffs`, `ribbed knit ankle cuffs`, `ribbed knit cuffs`, `ribbed cuffs`, `ribbed ankle cuffs`, `elasticized cuffs`, `elasticised cuffs`, `elasticized ankle cuffs`, `elasticised ankle cuffs`, `elastic cuffs`, `elastic ankle cuffs`, `elasticized hem`, `elasticized hems`, `drawstring at cuffs`, `drawstring at hem`, `drawstrings at cuffs`, `cinched cuffs`, `gathered cuffs`, `elasticized waistband and cuffs`, `elasticized waistband and ankle cuffs`, `elasticised waistband and cuffs`, `elasticised waistband and ankle cuffs`, `rib knit waistband and cuffs`, `rib knit waistband and ankle cuffs` |
| `Other` | `cinch strap at cuffs`, `cinch straps at cuffs`, `buttoned vent at cuffs`, `buttoned tab at cuffs`, `button tab at cuffs`, `press-stud tab at cuffs`, `press-stud at cuffs`, `press-studs at cuffs`, `press-stud placket at ankle cuffs`, `velcro fastening at cuffs`, `velcro tab at cuffs`, `snap at cuffs`, `snaps at cuffs`, `stirrup`, `stirrups` |
| `Open Hem` | `rolled cuffs`, `rolled ankle cuffs`, `rolled hem`, `raw edge at hem`, `raw edges at hem`, `raw edge at cuffs`, `raw edges at cuffs`, `raw edge at ankle cuffs`, `raw hem`, `raw-edge hem`, `unfinished hem`, `unfinished hems`, `unfinished edge at cuffs`, `unfinished hem at ankle cuffs`, `unfinished hems at ankle cuffs`, `serged ankle cuffs`, `serged cuffs`, `serged hem`, `frayed hem`, `vented cuffs`, `vented hem`, `vent at cuffs`, `vents at cuffs`, `slit at cuffs`, `slits at cuffs`, `split at cuffs`, `turn-up cuffs`, `turn-ups`, `cuffed hem` |

### `distressing`

| Value | Keywords |
| --- | --- |
| `Distressed` | `distressed`, `distressing`, `ripped`, `rips`, `torn`, `destroyed`, `shredded`, `shredding`, `slashed`, `slashes`, `abrasion`, `abrasions` |
| `Faded` | `fading`, `faded`, `whiskering`, `whiskered`, `stonewashed`, `stone-washed`, `acid wash`, `acid-wash`, `bleached`, `bleaching`, `honeycombing`, `vintage wash` |
| `Clean` | `raw denim`, `unwashed`, `rinse`, `rinsed`, `dry denim` |
