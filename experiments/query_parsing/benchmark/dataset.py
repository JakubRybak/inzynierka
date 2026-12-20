"""Read the fixed English benchmarks in CSV order."""
import csv
import json
from pathlib import Path

from ..clients import llm
from ..clients.jev import category_payload, closed_features_payload, normalize_query
from ..core.catalog import load_query_catalog, validate_response

DATASETS = Path(__file__).parent / "datasets"
NAMES = ("en_simple", "en_complex")


def complexity(query, expected):
    values = sum(len(f["values"]) if "values" in f else 1 for f in expected["filters"])
    if len(query.split()) <= 4 and values <= 1 and len(expected["residual"]) <= 1:
        return "simple"
    return "complex"


def load_dataset_rows(dataset=None):
    if dataset is not None and dataset not in NAMES:
        raise ValueError(f"Unknown dataset: {dataset}")
    catalog = load_query_catalog()
    rows = []
    seen = set()
    for name in (dataset,) if dataset else NAMES:
        level = name.removeprefix("en_")
        remaining = {(category, source) for category in [*catalog, None]
                     for source in ("amazon_esci", "synthetic")}
        with (DATASETS / f"{name}.csv").open(encoding="utf-8", newline="") as stream:
            for line, row in enumerate(csv.DictReader(stream), 2):
                query = row["query"]
                key = " ".join(query.casefold().split())
                if not key or key in seen:
                    raise ValueError(f"{name}:{line}: empty or duplicate query")
                seen.add(key)
                expected = json.loads(row["expected_output"])
                category = expected["category"]
                pair = (category, row["source"])
                if pair not in remaining:
                    raise ValueError(f"{name}:{line}: unexpected or repeated category/source {pair}")
                remaining.remove(pair)
                output = {k: v for k, v in expected.items() if k != "category"}
                if category is not None:
                    validate_response(output, category, catalog)
                elif output != {"filters": [], "residual": []}:
                    raise ValueError(f"{name}:{line}: invalid out-of-scope answer")
                if complexity(query, expected) != level:
                    raise ValueError(f"{name}:{line}: incorrect complexity for {query!r}")
                rows.append(dict(query=query, expected=expected, language="en",
                                 complexity=level, source=row["source"]))
        if remaining:
            raise ValueError(f"{name}: missing category/source pairs: {remaining}")
    assert_no_data_leakage(rows, catalog)
    return rows


def _prompt_texts(catalog):
    """Render all static messages without the user's query or predicted filters."""
    yield json.dumps(category_payload(""), ensure_ascii=False)
    yield llm.build_single_system_prompt(catalog)
    yield "Query:"
    for category in catalog:
        yield llm.build_full_system_prompt(category, catalog)
        yield llm.build_full_user_message("", category)
        yield llm.build_full_system_prompt(category, catalog, feature_based=True)
        payload, _ = closed_features_payload("", category, catalog)
        yield json.dumps(payload, ensure_ascii=False)
        yield llm.build_open_system_prompt(category, catalog)
        yield llm.build_open_user_message("", category, [])


def assert_no_data_leakage(rows, catalog):
    """Reject complete query phrases anywhere in a prompt, at word boundaries."""
    prompts = "\n".join(f" {normalize_query(text)} " for text in _prompt_texts(catalog))
    overlaps = [row["query"] for row in rows if f" {normalize_query(row['query'])} " in prompts]
    if overlaps:
        raise ValueError(f"Test queries found in prompts: {overlaps}")
