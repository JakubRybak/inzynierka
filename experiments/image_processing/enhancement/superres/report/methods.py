"""Methods shown in the image comparison report."""

from dataclasses import dataclass

ORIGINAL_ID = "original"


@dataclass(frozen=True)
class MethodInfo:
    id: str
    name: str

    @property
    def is_original(self) -> bool:
        return self.id == ORIGINAL_ID

    @property
    def file_format(self) -> str:
        return "png" if self.is_original else "webp"


METHODS: list[MethodInfo] = [
    MethodInfo(ORIGINAL_ID, "Original"),
    MethodInfo("lanczos", "Lanczos + Unsharp"),
    MethodInfo("dat2", "4xRealWebPhoto DAT-2"),
    MethodInfo("dat2_gfpgan", "DAT-2 + GFPGAN"),
    MethodInfo("sd_x4", "Stable Diffusion x4"),
]
