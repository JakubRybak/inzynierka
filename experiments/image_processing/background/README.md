# Foreground masking comparison

This experiment compares GrabCut, U²-Net Lite, and BiRefNet Lite Matting on the
product IDs in `sample.csv`. It generates each mask and a preview with the
background tinted `#E2E4E8`. Original enhanced photos remain unchanged.

## Setup

Use Python 3.10 or newer. From the repository root:

```sh
.venv/bin/python -m pip install -r image_processing/background/requirements.txt
.venv/bin/python -m pip install numpy opencv-python
```

Provide local `u2netp.onnx` weights and a trusted local snapshot of
BiRefNet Lite Matting containing its configuration, weights, and Python
architecture files. The tested BiRefNet revision is
`99c33412e3f58e1f33187abdc8c435c645243690` from
[ZhengPeng7/BiRefNet_lite-matting](https://huggingface.co/ZhengPeng7/BiRefNet_lite-matting/tree/99c33412e3f58e1f33187abdc8c435c645243690).
BiRefNet loading uses local files only and executes the snapshot's architecture
code. The experiment does not download either checkpoint.

## Run

Run the script by path from the repository root so its local helper imports resolve:

```sh
.venv/bin/python experiments/image_processing/background/compare.py \
  --pilot-images data/processed/fashiongen/pilot_9922/images_enhanced \
  --weights /path/to/u2netp.onnx \
  --birefnet-weights /path/to/BiRefNet_lite-matting \
  --birefnet-device cpu
```

`--birefnet-device` accepts `cpu` (default) or `mps`. Each input photo must be at
`<pilot-images>/<product_id>/<product_id>_id_gridfs_1.webp`.
The script processes every ID in its local `sample.csv` and overwrites its output
files. It does not save individual mask PNG files.

## Outputs

- `report.html`: self-contained visual comparison with embedded previews; open it
  directly in a browser.
- `timings.json`: per-product durations and method means, medians, and totals in
  milliseconds. Timings cover mask generation, including preprocessing and
  resizing, and exclude model loading and report rendering.

Use `--output /path/to/report.html` and `--timings /path/to/timings.json` to preserve
the included results. Choose different paths for these files and create their
parent directories before running.

For catalog mask PNG generation, use the
[production module](../../../image_processing/background/README.md).
