"""Read the fixed, annotated evaluation CSV without resampling."""
import csv
import json
from pathlib import Path
import unicodedata


def load_dataset_rows(dataset_path: Path) -> list[dict]:
    with dataset_path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    identities = set()
    for row in rows:
        normalized = unicodedata.normalize("NFC", row["query"]).casefold()
        identities.add(" ".join(normalized.split()))
        row["expected"] = json.loads(row.pop("expected_output"))
    if len(rows) != 100 or len(identities) != 100:
        raise ValueError("Expected 100 distinct evaluation queries")
    return rows
