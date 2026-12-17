# `colors`

Colors are assigned exclusively by the LLM using the text and all product images.
The rule-based stage leaves this feature as `undefined`, even if the product name contains a color.
Instructions and color family definitions are in `feature_extraction/llm/prompts/common.json`,
and the allowed values and list constraints are in `feature_extraction/schema/common.yaml`.

The model returns one or two color families, or `Multicolor` alone.
For a solid-colored base, it ignores additional colors from a small, localized logo,
text, or graphic. It includes large prints, patterns repeated across the garment,
and contrasting fabric panels. After applying these rules, more than
two color families are represented as `Multicolor`. Colors are not ordered by dominance.
Lighting, skin, the background, and separate styling items are ignored.

Earlier results may contain colors assigned by keywords. A new run requires a new
run name because the pipeline checks that the code and configuration match the saved
state. Historical results retain their actual provenance.
