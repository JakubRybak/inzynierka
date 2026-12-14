# Background shade comparison

This experiment compares five multiply-blended background shades:
`#F4F3F7`, `#F2F2F2`, `#E8E8E8`, `#E2E4E8`, and `#D4D4D4`.
It uses existing enhanced photos and foreground masks and preserves the
foreground. It does not load models or generate masks.

## Setup and run

Use Python 3.10 or newer. From the repository root:

```sh
.venv/bin/python -m pip install Pillow
.venv/bin/python experiments/image_processing/background_color/compare.py
```

Defaults are resolved relative to the script, independently of the shell's working
directory. Product IDs come from the experiment's `sample.csv`. Photos and masks
come from `data/processed/fashiongen/pilot_9922/images_enhanced/` and `image_masks/`.
For each product, the expected paths are:

```text
images_enhanced/<product_id>/<product_id>_id_gridfs_1.webp
image_masks/<product_id>/<product_id>_id_gridfs_1.png
```

Masks must be grayscale (`L`) and match the photo dimensions. White preserves the
photo, black applies the tint, and intermediate values blend the two.
Use the [foreground masking module](../../../image_processing/background/README.md)
to generate missing masks.

Override inputs or output paths as needed:

```sh
.venv/bin/python experiments/image_processing/background_color/compare.py \
  --sample /path/to/sample.csv \
  --images /path/to/images_enhanced \
  --masks /path/to/image_masks \
  --output /path/to/report.html \
  --timings /path/to/timings.json
```

The CSV requires a `product_id` column. Explicit relative paths are resolved
against the shell's working directory. Output paths must be different and their
parent directories must already exist.

## Outputs

By default, the script overwrites `report.html` and `timings.json` next to itself.
The self-contained HTML embeds original and tinted previews, with one row per
product, and can be opened directly in a browser. Source photos and masks are
unchanged.

The timing file records per-product reads, tinting by shade, and preview rendering,
plus report writing and total elapsed time. Per-shade summaries include mean,
median, and total tinting time in milliseconds; they exclude reading and rendering.

The [production tint module](../../../image_processing/background_color/README.md)
uses the fixed shade `#F4F3F7` and provides a Python API returning WebP bytes.
