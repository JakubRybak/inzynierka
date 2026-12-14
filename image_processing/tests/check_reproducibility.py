"""Probe actual models in fresh processes, then compare raw pixels and WebP bytes.

From the repository root, run each scenario as a separate command:
    python image_processing/tests/check_reproducibility.py first
    python image_processing/tests/check_reproducibility.py repeat
    python image_processing/tests/check_reproducibility.py reverse
    python image_processing/tests/check_reproducibility.py resume
    python image_processing/tests/check_reproducibility.py compare

Requires existing local model caches. Hugging Face is offline; source images are not resized.
"""

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT),
    str(ROOT / "experiments/image_processing/enhancement"),
    str(ROOT / "experiments/image_processing/background"),
]
os.environ["HF_HUB_OFFLINE"] = "1"

import numpy as np
import torch
from PIL import Image

METHODS = ["lanczos", "dat2", "dat2_gfpgan", "sd_x4", "production", "grabcut"]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def compare(output, methods):
    checks = []
    for method in methods:
        baseline = json.loads((output / f"first_{method}.json").read_text())
        if "error" in baseline:
            raise RuntimeError(baseline["error"])
        for run in ("repeat", "reverse", "resume"):
            record = json.loads((output / f"{run}_{method}.json").read_text())
            if "error" in record:
                raise RuntimeError(record["error"])
            expected = set(baseline["images"])
            if run == "resume":
                expected.remove(sorted(expected)[0])
            if set(record["images"]) != expected:
                raise AssertionError(f"Missing or extra images: {method}/{run}")
            for name, result in record["images"].items():
                stem = Path(name).stem
                original = np.load(output / "first" / method / f"{stem}.npy")
                actual = np.load(output / run / method / f"{stem}.npy")
                delta = np.abs(original.astype(np.int16) - actual.astype(np.int16))
                check = {
                    "method": method, "run": run, "image": name,
                    "different_values": int(np.count_nonzero(delta)),
                    "max_absolute_difference": int(delta.max()),
                    "pixels_identical": result["pixels_sha256"] == baseline["images"][name]["pixels_sha256"],
                    "files_identical": result["file_sha256"] == baseline["images"][name]["file_sha256"],
                }
                checks.append(check)
    success = all(c["pixels_identical"] and c["files_identical"] and c["different_values"] == 0 for c in checks)
    summary = {"success": success, "comparisons": len(checks), "checks": checks}
    (output / "comparison.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"success": success, "comparisons": len(checks)}))
    return 0 if success else 1


def probe(args):
    from superres.upscaling import create_upscaler
    from image_processing.enhancement.model import Dat2Gfpgan
    from grabcut import grabcut_mask

    images = sorted((ROOT / "experiments/image_processing/enhancement/data/sample_images").glob("*.png"))[:3]
    if len(images) != 3:
        raise RuntimeError("Three original sample images are required")
    if args.run == "reverse":
        images.reverse()
    elif args.run == "resume":
        images = images[1:]
    environment = {
        "platform": platform.platform(), "python": sys.version,
        "device": args.device,
        "packages": {name: importlib.metadata.version(name) for name in (
            "torch", "torchvision", "spandrel", "diffusers", "transformers",
            "facexlib", "numpy", "pillow", "opencv-python",
        )},
    }
    (args.output / "environment.json").write_text(json.dumps(environment, indent=2) + "\n")
    failed = False
    for method in args.methods:
        record = {"method": method, "run": args.run, "device": args.device, "images": {}}
        model = None
        try:
            if method == "grabcut":
                predict = grabcut_mask
            elif method == "production":
                model = Dat2Gfpgan(torch.device(args.device), ROOT / "image_processing/models")
                predict = model.upscale
            else:
                model = create_upscaler(method)
                model.load(torch.device(args.device))
                predict = model.upscale
                if args.run == "reverse":
                    with Image.open(images[0]) as source:
                        model.warmup(source.convert("RGB"))
            for path in images:
                with Image.open(path) as source:
                    image = source.convert("RGB")
                started = time.perf_counter()
                result = predict(image)
                destination = args.output / args.run / method / (path.stem + ".webp")
                destination.parent.mkdir(parents=True, exist_ok=True)
                result.save(destination, format="WEBP", quality=90)
                pixels = np.asarray(result)
                record["images"][path.name] = {
                    "pixels_sha256": sha256(pixels.tobytes()),
                    "file_sha256": sha256(destination.read_bytes()),
                    "size": result.size, "seconds": round(time.perf_counter() - started, 3),
                }
                np.save(destination.with_suffix(".npy"), pixels)
                print(method, args.run, path.name, record["images"][path.name], flush=True)
        except Exception:
            failed = True
            record["error"] = traceback.format_exc()
            print(record["error"], flush=True)
        (args.output / f"{args.run}_{method}.json").write_text(json.dumps(record, indent=2) + "\n")
        del model
        import gc
        gc.collect()
        if args.device == "mps":
            torch.mps.empty_cache()
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", choices=("first", "repeat", "reverse", "resume", "compare"))
    parser.add_argument("methods", nargs="*", default=METHODS)
    parser.add_argument("--device", default="mps", choices=("cpu", "cuda", "mps"))
    parser.add_argument("--output", type=Path, default=ROOT / "reproducibility_results")
    args = parser.parse_args()
    if set(args.methods) - set(METHODS):
        parser.error("Unknown method")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.run == "compare":
        return compare(args.output, args.methods)
    return probe(args)


if __name__ == "__main__":
    raise SystemExit(main())
