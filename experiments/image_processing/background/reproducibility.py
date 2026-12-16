"""Deterministic inference settings; seeds depend on pixels, never batch order."""
import hashlib
import os
import random

import cv2
import numpy as np
import torch


def configure() -> None:
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True


def seed_image(image) -> int:
    configure()
    digest = hashlib.sha256()
    digest.update(b"image-processing-v1:42:")
    digest.update(str((image.mode, image.size)).encode("ascii"))
    digest.update(image.tobytes())
    seed = int.from_bytes(digest.digest()[:4], "big") & 0x7fffffff
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.backends.mps.is_available():
        torch.mps.manual_seed(seed)
    cv2.setRNGSeed(seed)
    return seed
