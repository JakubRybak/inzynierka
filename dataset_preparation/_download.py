"""Resumable transfers for the dataset download scripts."""

import hashlib
from pathlib import Path
import subprocess


def download(url: str, target: Path, size: int, sha256: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    path = target if target.exists() else target.with_name(target.name + ".part")
    if path != target and (not path.exists() or path.stat().st_size < size):
        print(f"Downloading {target.name}", flush=True)
        subprocess.run(
            ["curl", "--fail", "--location", "--retry", "3", "--connect-timeout", "20",
             "--continue-at", "-", "--output", str(path), url],
            check=True,
        )

    if path.stat().st_size != size:
        raise SystemExit(f"Unexpected size for {path}, expected {size} bytes")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != sha256:
        raise SystemExit(f"SHA-256 mismatch for {path}")
    if path != target:
        path.rename(target)
    print(f"Verified {target}")
