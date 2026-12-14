# Image inference reproducibility

This change controls randomness and deterministic execution only. Model weights,
image dimensions, preprocessing, face blending, prompts, diffusion steps (12),
guidance (6.0), model precision, tiling and WebP quality (90) are unchanged.
GFPGAN still uses its original `randomize_noise=True` behavior.

## Settings

- `image_processing/reproducibility.py` enables strict PyTorch deterministic
  algorithms, disables cuDNN benchmarking and configures cuBLAS determinism.
  Unsupported operations raise an error instead of silently continuing in
  warning-only mode. These settings are process-wide.
- SHA-256 of the input mode, dimensions and pixels, with namespace/base seed
  `image-processing-v1:42`, determines the per-image seed. Python, NumPy,
  PyTorch (including MPS), and OpenCV RNGs are reset before stochastic inference.
- DAT-2 + GFPGAN resets the seed before each whole-image call in both the
  production module and the experiment. This preserves the existing distribution
  of GFPGAN noise while making its samples repeatable.
- Stable Diffusion receives a fresh CPU `torch.Generator` with that image's seed.
  A shared generator would advance between images, making results depend on
  order and which files were skipped.
- GrabCut resets OpenCV's RNG before its existing GMM initialization.
- BiRefNet enables the same deterministic PyTorch execution settings on load.
  Lanczos, DAT-2 and U2-Net require no additional sampling controls.

The inference APIs are used sequentially. The global RNG resets are not intended
for concurrent calls in multiple threads in one process.

## Real-model validation

The probe uses the first three original 256 x 256 PNGs in
`experiments/image_processing/enhancement/data/sample_images` (jacket, sweater,
T-shirt), without resizing. Each scenario is a fresh Python process:

```sh
python image_processing/tests/check_reproducibility.py first
python image_processing/tests/check_reproducibility.py repeat
python image_processing/tests/check_reproducibility.py reverse
python image_processing/tests/check_reproducibility.py resume
python image_processing/tests/check_reproducibility.py compare
```

`reverse` also runs the experiment's normal warmup. `resume` omits the first
image. Models must already be cached; the probe forces offline Hugging Face
loading. Select a subset of methods using positional method IDs after the
scenario, and use `--device` to specify hardware (default: `mps`). The
`production` method tests `image_processing.enhancement.model.Dat2Gfpgan`.

Local outputs live in the ignored `reproducibility_results/` directory:
raw uint8 arrays before WebP encoding, encoded WebP files, SHA-256 hashes,
per-scenario JSON records, environment versions and exact array comparisons.
`comparison.json` reports changed channel values and maximum absolute pixel
difference, plus raw pixel hash and encoded file hash equality. The comparison
command exits nonzero on any difference, missing result or inference error.

See `reproducibility_evidence/` next to this document for the measured results
and environment used for this run.

## Limits

Bit-for-bit results are scoped to the tested hardware, library versions,
checkpoints, decoding and encoding environment. This is not a guarantee across
CPU/MPS/CUDA or library upgrades. Keep the environment and checkpoint hashes
from the evidence when reproducing this measurement. BiRefNet and U2-Net have
not been measured here because their local checkpoints were unavailable.

Previously generated outputs are skipped by the existing batch CLIs. Use their
existing `--force` option when replacing old unseeded outputs. The changes do
not overwrite any existing image automatically.
