# Product Image Super-Resolution

This experiment compares four 4x upscaling methods on 15 FashionGen product photos. The included PNG inputs are 256 × 256 pixels; the generated WebP images are 1024 × 1024 pixels. An interactive HTML report displays the originals alongside the upscaled versions.

## Methods

| CLI ID | Method | Implementation |
| --- | --- | --- |
| `lanczos` | Lanczos + Unsharp | Pillow Lanczos resampling followed by an unsharp mask (`radius=1.5`, `percent=120`, `threshold=3`). |
| `dat2` | 4xRealWebPhoto DAT-2 | Whole-image upscaling with `4xRealWebPhoto_v4_dat2.pth`, loaded through Spandrel. |
| `dat2_gfpgan` | DAT-2 + GFPGAN | DAT-2 upscaling followed by RetinaFace detection, GFPGAN v1.4 restoration of aligned 512 × 512 face crops, and blending with an eroded, feathered ParseNet mask. If no face is detected, the DAT-2 result is returned. |
| `sd_x4` | Stable Diffusion x4 | The `stabilityai/stable-diffusion-x4-upscaler` Diffusers pipeline, using 12 inference steps and a guidance scale of 6.0. Attention slicing, VAE slicing, and VAE tiling are enabled. |

Stable Diffusion uses the prompt `high quality studio fashion catalog product photo, sharp fabric texture` and the negative prompt `blurry, low quality, distorted, artifacts, noisy`. Inference uses a stable seed derived from the input pixels (base seed 42), a fresh CPU generator per image, and strict PyTorch deterministic algorithms. GFPGAN retains its original random-noise mode with an input-specific seed. Reproducibility is scoped to the same hardware, weights and library versions; see `image_processing/REPRODUCIBILITY.md` at the repository root.

## Directory structure

```text
experiments/image_processing/enhancement/
├── README.md
├── requirements.txt
├── upscale.py                    # Batch upscaling CLI
├── generate_report.py            # HTML report CLI
├── superres/
│   ├── paths.py                  # Shared paths and PNG input discovery
│   ├── upscaling/
│   │   ├── device.py             # Automatic MPS / CUDA / CPU selection
│   │   ├── weights.py            # On-demand DAT-2 and GFPGAN downloads
│   │   ├── runner.py             # Output saving and latency measurement
│   │   └── methods/
│   │       ├── __init__.py       # Method registry and factories
│   │       ├── base.py           # Upscaler interface
│   │       ├── lanczos.py
│   │       ├── spandrel_model.py
│   │       ├── dat2_gfpgan.py
│   │       └── stable_diffusion.py
│   └── report/
│       ├── builder.py            # Jinja2 rendering and relative image URLs
│       ├── methods.py            # Display names and image formats
│       ├── products.py           # Sample paths and filename-derived product IDs
│       └── templates/
│           ├── report.html.j2
│           ├── styles.css
│           └── app.js
├── data/sample_images/           # Source PNG photos
├── models/                       # Downloaded DAT-2 and GFPGAN .pth weights
└── outputs/
    ├── report.html
    └── images/                   # WebP outputs grouped by CLI method ID
        ├── lanczos/
        ├── dat2/
        ├── dat2_gfpgan/
        └── sd_x4/
```

## Setup

Use Python 3.10 or later. Run the following commands from the repository root:

```bash
cd experiments/image_processing/enhancement
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Run all subsequent commands from this experiment directory with the environment activated.

The runner automatically selects Apple Silicon MPS first, then CUDA, then CPU. Stable Diffusion is loaded in float16 on the selected device; the implementation does not provide a separate float32 CPU configuration.

DAT-2 and GFPGAN weights are downloaded into `models/` when first loaded. These `.pth` files are ignored by this directory's `.gitignore`. Facexlib manages its face detection and parsing weights, and Diffusers downloads the Stable Diffusion pipeline through Hugging Face. Initial model setup requires network access.

## Run upscaling

```bash
# List available method IDs without loading model weights
python upscale.py --list

# Run one method
python upscale.py dat2_gfpgan

# Run selected methods and rebuild the report afterwards
python upscale.py dat2 dat2_gfpgan sd_x4 --report

# Run all methods, skipping existing output images
python upscale.py

# Recompute every output for one method
python upscale.py dat2 --force

# Recompute all methods and rebuild the report
python upscale.py --force --report
```

Inputs are all `*.png` files directly inside `data/sample_images/`, sorted by filename and converted to RGB before processing. Outputs are saved as `outputs/images/<method_id>/<input_stem>.webp` with WebP quality 90. The runner skips existing files unless `--force` is supplied, so interrupted runs can be resumed. Each selected method is still loaded before its outputs are checked.

The console reports per-image processing time, average time for newly processed images, skipped image counts, and an extrapolated processing time for 10,000 images. Per-image timings cover the `upscale()` call and exclude input loading and WebP saving. Model loading is measured separately. DAT-2 and DAT-2 + GFPGAN run one untimed warmup inference; Lanczos and Stable Diffusion skip warmup. Timing results are printed to the console and are not stored in the HTML report.

## Generate and view the report

Rebuild the report from images already on disk:

```bash
python generate_report.py

# Write the report to a custom location
python generate_report.py --output outputs/comparison.html
```

The default output is `outputs/report.html`, which can be opened directly in a browser. CSS and JavaScript are embedded in the HTML; images are linked using paths relative to the report file. Keep the referenced image directories available when moving or sharing the report.

Report generation requires at least one source PNG. It warns about missing upscaled images but still writes the report; it does not run upscaling.

The report includes the original and all four methods in two views:

- **Product comparison:** groups images by product, with the original and upscaled variants in each group.
- **Storefront:** groups all product photos by method, including a separate group for originals.

Both views share controls for background tone (Grey, Medium, Warm, or White), crop ratio (3:5, 9:16, 3:4, or 1:1), and column count (Auto, 2, 3, 4, 6, or 8). Defaults are Product comparison, Grey, 3:5, and Auto. Auto uses 8 columns on wide screens, 4 at widths up to 1100 pixels, and 2 at widths up to 600 pixels.

Background tones use CSS multiply blending, and crops use `object-fit: cover`; these controls affect only the display. Originals use pixelated rendering to make their lower resolution visible. Product labels come from the final underscore-separated component of each input filename stem (for example, `01_jacket_86605.png` becomes `Product 86605`).
