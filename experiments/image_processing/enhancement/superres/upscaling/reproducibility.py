"""Expose shared inference reproducibility to standalone experiment scripts."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from image_processing.reproducibility import configure, seed_image
