# Pilot 9922 feature extraction and embedding output

Published product features and multimodal embeddings (Gemini Embedding 2) for
**9,922 FashionGen products**, covering all 22 project categories.

## Historical color extraction

This saved pilot predates LLM-only color extraction. Some `colors` values were
assigned by historical keyword rules, as recorded in `feature_metadata`.
Changing rules or prompts does not recompute this dataset. New color assignments
require a separate extraction run with the current code and a new run name.

## Contents

- `selection.csv`: one row per selected product. See the
  [selection documentation](../../../../docs/catalog/pilot_selections.md).
- `images_enhanced/`: enhanced main photos in WebP format, grouped by product ID.
- `image_masks/`: 9,922 foreground masks in grayscale (`L`) PNG format, one per
  enhanced main photo, at the same resolution. White (255) retains foreground,
  black (0) denotes background, and intermediate values represent soft edges.
  A photo at `images_enhanced/<product_id>/<product_id>_id_gridfs_1.webp` matches
  `image_masks/<product_id>/<product_id>_id_gridfs_1.png`. See
  [mask generation](../../../../image_processing/background/README.md) and
  [background tinting](../../../../image_processing/background_color/README.md).
- `products.parquet` (about 1.6 MB): product records in Parquet format.
- `products.jsonl` (about 49 MB): full records including `features`,
  `feature_metadata`, `exclusion_reasons`, `outside_schema_reasons`, and
  `llm_metadata`.
- `summary.json`: saved run summary: 9,796 `ready`, 31 `pending`, and 95
  `needs_review` products.
- `embeddings/image.parquet`: L2-normalized 3,072-dimensional vectors for main
  photos (`id_gridfs_1`), stored with Git LFS.
- `embeddings/text.parquet`: L2-normalized 3,072-dimensional vectors for catalog
  descriptions, stored with Git LFS.
- `embeddings/manifest.json`: embedding model and configuration metadata.

## Read product features

```python
import json
import pandas as pd

df = pd.read_parquet('data/processed/fashiongen/pilot_9922/products.parquet')
# Feature dictionaries are serialized as JSON in the Parquet export.
df['features'] = df['features'].apply(json.loads)
df['feature_metadata'] = df['feature_metadata'].apply(json.loads)
print(df[['product_id', 'category', 'status', 'features']].head())
```

## Read embeddings

```python
import pyarrow.parquet as pq

image_table = pq.read_table(
    'data/processed/fashiongen/pilot_9922/embeddings/image.parquet'
)
print(image_table.to_pandas().head())
```

## Git LFS

Each embedding Parquet file exceeds 100 MB and uses Git LFS. If a clone contains
small text pointer files instead of Parquet data, install Git LFS and fetch the
contents from the repository root:

```sh
git lfs install
git lfs pull
```
