# `main_composition`

```text
Column `composition`
├─ no value                                 → undefined
├─ no named sections                        → parse the entire value
├─ exactly one Main, Body, or Shell section → parse the selected section
└─ else                                     → ambiguous_main_section
```

```text
Selected portion of column `composition`
├─ unable to parse components or percentages → unparsed_composition
├─ material without an unambiguous mapping   → unmapped_material
├─ sum of percentages ≠ 100%                 → sum_not_100
└─ else                                      → save composition
```

If a named section is selected, the text before the first named section is ignored.

**Next steps:** `undefined`, `unparsed_composition`, `ambiguous_main_section`, `unmapped_material` or `sum_not_100` → exclude the product from the dataset. Composition is not determined by the LLM.

## Keywords

| Value | Keywords |
| --- | --- |
| `Cotton` | `cotton`, `coton`, `cototn` |
| `Polyester` | `polyester`, `poylester`, `polyurethane`, `polyethylene`, `polypropylene`, `pvc`, `polyvinyl chloride` |
| `Acrylic` | `acrylic`, `modacrylic`, `polyacrylic` |
| `Wool` | `wool`, `merino`, `lambswool`, `fleecewool`, `mohair`, `alpaca`, `angora`, `camel`, `yak` |
| `Viscose` | `viscose`, `rayon`, `cupro`, `cupra`, `bemberg`, `acetate`, `triacetate`, `modal`, `micromodal`, `lyocell`, `tencel`, `bamboo` |
| `Elastane` | `elastane`, `spandex`, `lycra`, `elastodiene`, `elastomultiester` |
| `Nylon` | `nylon`, `polyamide`, `polyamid`, `polyamide-nylon` |
| `Silk` | `silk` |
| `Leather` | `leather`, `suede`, `nubuck`, `lambskin`, `calfskin`, `goatskin`, `cowhide`, `deerskin`, `pigskin`, `horsehide`, `sheepskin`, `calf`, `lamb`, `goat`, `cow`, `buffalo`, `bull` |
| `Cashmere` | `cashmere` |
| `Linen` | `linen`, `flax`, `ramie`, `hemp` |
| `Down` | `down`, `feather`, `feathers` |
| `Fur` | `fur`, `shearling`, `faux fur` |
