# Catalog background tint

This module applies the fixed catalog tint `#F4F3F7` to a photo using a foreground
mask. White mask pixels preserve the original photo, black pixels receive the
multiplied tint, and intermediate values blend the two. The operation retains
background texture rather than replacing it with a solid color.

## Setup and usage

Use Python 3.10 or newer. From the repository root:

```sh
.venv/bin/python -m pip install Pillow
```

There is no CLI. Use the Python API to render one photo as lossless WebP bytes:

```python
from pathlib import Path
from image_processing.background_color import render_webp

pilot = Path("data/processed/fashiongen/pilot_9922")
product_id = "87798"  # Replace with a product ID from selection.csv.
stem = f"{product_id}_id_gridfs_1"
payload = render_webp(
    pilot / "images_enhanced" / product_id / f"{stem}.webp",
    pilot / "image_masks" / product_id / f"{stem}.png",
)
Path("tinted.webp").write_bytes(payload)
```

For an HTTP response, return `payload` with content type `image/webp`.
`render_webp` converts the photo to RGB. The mask must be grayscale (`L`) and
match the photo dimensions; invalid masks raise `ValueError`.

To work with Pillow images directly, import `tint_background` from
`image_processing.background_color.composite` and pass an RGB image and its mask.
Generate masks using the [foreground masking module](../background/README.md).
The [shade comparison experiment](../../experiments/image_processing/background_color/README.md)
compares alternative tint colors.
