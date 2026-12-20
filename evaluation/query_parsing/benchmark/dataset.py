"""Read the fixed, annotated evaluation CSV without resampling."""
import csv
import json
from pathlib import Path
import unicodedata

from ..clients import llm
from ..clients.jev import category_payload, normalize_query
from ..core.catalog import load_query_catalog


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
    assert_no_data_leakage(rows, load_query_catalog())
    return rows


def _prompt_texts(catalog):
    """Render all static messages without the user's query or predicted filters."""
    yield json.dumps(category_payload(""), ensure_ascii=False)
    for category in catalog:
        yield llm.build_full_system_prompt(category, catalog)
        yield llm.build_full_user_message("", category)


def assert_no_data_leakage(rows, catalog):
    """Reject complete query phrases anywhere in a prompt, at word boundaries."""
    prompts = "\n".join(f" {normalize_query(text)} " for text in _prompt_texts(catalog))
    overlaps = [row["query"] for row in rows if f" {normalize_query(row['query'])} " in prompts]
    if overlaps:
        raise ValueError(f"Test queries found in prompts: {overlaps}")
