# Measured reproducibility — 2026-12-14

**PASS: all 48 comparisons were identical in both raw image pixels and encoded WebP bytes.**

Tested on Apple M1 Pro, macOS 27.0.1, PyTorch 2.14.1, Apple MPS. The three unmodified 256 x 256 source PNGs were jacket 86605, sweater 86933 and T-shirt 87389. Upscalers produced 1024 x 1024 images; GrabCut produced 256 x 256 masks. The images were not resized for this test.

There were four independent Python processes: baseline, repeat, reversed order with normal experiment warmup, and a resumed subset that omitted the first image. Together these saved 66 outputs; 48 were compared with the baseline.

| Path | Comparisons | Changed channel values | Largest absolute difference | WebP files |
| --- | ---: | ---: | ---: | --- |
| `dat2` | 8 | 0 | 0 | identical |
| `dat2_gfpgan` | 8 | 0 | 0 | identical |
| `grabcut` | 8 | 0 | 0 | identical |
| `lanczos` | 8 | 0 | 0 | identical |
| `production` | 8 | 0 | 0 | identical |
| `sd_x4` | 8 | 0 | 0 | identical |

`production` is the production DAT-2 + GFPGAN implementation; `dat2_gfpgan` is the experimental implementation. Both were exercised with face restoration: their baseline outputs differ from plain DAT-2.

The existing seven image I/O tests passed. Both standalone experiment CLI import checks passed (`enhancement/upscale.py --list`, `background/compare.py --help`).

## Evidence

- `comparison.json`: every exact array/hash comparison.
- `first_*.json`, `repeat_*.json`, `reverse_*.json`, `resume_*.json`: per-image raw-pixel and encoded-file SHA-256 hashes, dimensions and timings.
- `environment.json`: Python, OS and relevant library versions.
- `inputs_and_weights.json`: SHA-256 hashes of input images, DAT-2, GFPGAN, face detector/parser, and cached Stable Diffusion files; also the exact Diffusion revision.
- Local arrays and WebP files remain in the ignored `reproducibility_results/` directory.

## Scope

This demonstrates 100% image/file repeatability for these inputs and this environment. It does not establish bitwise equality across hardware, library upgrades, other inputs or untested model paths. BiRefNet and U2-Net were not measured because their local checkpoints were unavailable. No model weights, prompts, inference steps, guidance, precision, blending or compression parameters were changed. Only RNG control and deterministic execution settings changed.

## Canonical experiment outputs refreshed

On 2026-12-14 all four enhancement variants were regenerated for the existing
15 inputs (60 WebP files), using the original paths and report references.
All 12 output files overlapping the original three-image validation matched
the recorded hashes exactly. GrabCut was refreshed for all 100 background
comparison products, with an exact second calculation of every mask.
The other two background columns were preserved byte for byte. The shades
report was regenerated and remained byte-identical. No experiment data was
split into new result folders, and the 9,922-image pilot was not reprocessed.
See `experiment_rerun.json` for the canonical output hashes and layout checks.
