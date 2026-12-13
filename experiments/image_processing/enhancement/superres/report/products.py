"""Product IDs and source photos used in the comparison report."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SampleImage:
    """One input photo identified by the final component of its filename stem."""

    path: Path
    product_id: str

    @property
    def stem(self) -> str:
        return self.path.stem


def load_sample_images(paths: list[Path]) -> list[SampleImage]:
    return [SampleImage(path, path.stem.rsplit("_", 1)[-1]) for path in paths]
