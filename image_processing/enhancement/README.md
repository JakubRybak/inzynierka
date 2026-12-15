# Image processing

DAT-2 + GFPGAN upscales FashionGen images by a factor of four and restores detected faces. The pipeline preserves the image background. Results are saved as WebP files with a quality setting of 90.

From the repository root:

```bash
python -m pip install -r image_processing/enhancement/requirements.txt
python -m image_processing.enhancement data/processed/fashiongen/pilot_9922/selection.csv output/photos --photos main
```

The input can be a CSV, Parquet, or JSONL file. The only required column is `product_id`. Images are selected from the `images.csv` manifest in `data/processed/fashiongen/`.

- `--photos main` selects the `id_gridfs_1` image of each product.
- `--photos all` selects all images.
- Weights are downloaded to `image_processing/enhancement/models/`. Use `--weights-dir` to specify a different weights directory.
- `--device` selects MPS, CUDA, or CPU. Selection is automatic by default.
- Valid WebP files already saved are skipped when resuming. Use `--force` to overwrite them.

The relative image path is preserved. An example output is `output/photos/images/87798/87798_id_gridfs_1.webp`.
To generate masks from this output, pass `--images output/photos/images` to
`python -m image_processing.background` with the same selection CSV.
