"""Batch enhancement of FashionGen photos selected by product ID."""

from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

from PIL import Image

from .background_color.composite import tint_background

from .weights import DEFAULT_WEIGHTS_DIR, birefnet_checkpoint

OUTPUT_SIZE = (1024, 1024)
WEBP_QUALITY = 90


def is_valid_output(path: Path) -> bool:
    try:
        with Image.open(path) as image:
            if image.format != "WEBP" or image.size != OUTPUT_SIZE or image.is_animated:
                return False
            image.load()
        return True
    except (OSError, ValueError, SyntaxError):
        return False


def save_image(image: Image.Image, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, suffix=".tmp", delete=False) as handle:
        temporary = Path(handle.name)
        try:
            image.save(handle, format="WEBP", quality=WEBP_QUALITY)
            handle.close()
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)


class InvalidPhoto(ValueError):
    """Only input errors can be skipped safely."""


class Pipeline:
    """Load each model once, sharing it across products."""

    def __init__(self, device="auto", weights_dir=None):
        self.device = device
        self.weights_dir = weights_dir or DEFAULT_WEIGHTS_DIR
        self.timings = Counter()
        self.enhancer = None

    def load(self):
        import torch
        from .background.model import load_model, predict_mask
        from .enhancement.model import Dat2Gfpgan
        from .reproducibility import configure

        configure()
        device = self.device
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
        model = load_model(birefnet_checkpoint(self.weights_dir), device)
        self.mask = lambda image: predict_mask(model, image)
        self.enhancer = Dat2Gfpgan(torch.device(device), self.weights_dir)

    def process(self, source, destination, force=False):
        if not force and is_valid_output(destination):
            return False
        try:
            with Image.open(source) as image:
                if image.size != (256, 256):
                    raise InvalidPhoto(f"Unexpected size {image.size}")
                rgb = image.convert("RGB")
        except (OSError, SyntaxError, ValueError) as exc:
            if isinstance(exc, OSError) and exc.errno is not None:
                raise
            raise InvalidPhoto(str(exc)) from exc

        if self.enhancer is None:
            self.load()
        start = perf_counter()
        enhanced = self.enhancer.upscale(rgb)
        if enhanced.size != OUTPUT_SIZE:
            raise ValueError(f"Unexpected enhancement size: {enhanced.size}")
        segmented = perf_counter()
        mask = self.mask(enhanced)
        encoded = perf_counter()
        save_image(tint_background(enhanced, mask), destination)
        self.timings["enhancement"] += segmented - start
        self.timings["segmentation"] += encoded - segmented
        self.timings["encoding"] += perf_counter() - encoded
        return True

    def run(self, paths, source, output, force=False):
        start = perf_counter()
        self.timings.clear()
        saved = 0
        failures = {}
        for index, path in enumerate(paths, 1):
            try:
                saved += self.process(source / path, output / path.with_suffix(".webp"), force)
            except InvalidPhoto as exc:
                failures[str(path)] = str(exc)
                print(f"Invalid photo {path}: {exc}", flush=True)
            if index % 100 == 0 or index == len(paths):
                skipped = index - saved - len(failures)
                print(f"{index}/{len(paths)} saved={saved} skipped={skipped} failed={len(failures)}", flush=True)
        elapsed = perf_counter() - start
        stages = " ".join(f"{key}={seconds:.2f}s" for key, seconds in self.timings.items())
        print(f"{stages} total={elapsed:.2f}s images/s={saved / max(elapsed, 1e-9):.3f}", flush=True)
        return failures
