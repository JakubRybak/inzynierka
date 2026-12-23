"""Category catalog, feature definitions, structured output schemas, and validation for query parsing."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List

from feature_extraction.schema import load_schemas

from .prompts_loader import (
    load_category_classification_prompt,
    load_category_prompt_configs,
    load_feature_instructions,
)

ROOT = Path(__file__).resolve().parents[2]
LLM_PROMPTS_DIR = ROOT / "feature_extraction" / "llm" / "prompts"

EXCLUDED_FILTER_VALUES = {"Other", "Not Applicable", "Unknown"}
SINGLE_OPERATORS = ["in", "not_in"]
MULTI_OPERATORS = ["contains_any", "contains_all", "contains_none"]
COLOR_OPERATORS = ["contains_exactly", "contains_only_one_of", "contains_none"]
COMPOSITION_OPERATORS = [*MULTI_OPERATORS, "contains_exactly", "contains_only_one_of"]
FEATURE_OPERATORS = {
    "single_choice": SINGLE_OPERATORS,
    "multi_choice": MULTI_OPERATORS,
    "colors": COLOR_OPERATORS,
    "composition": COMPOSITION_OPERATORS,
}
PRICE_OPERATORS = ["max", "min", "around"]

CATEGORY_CRITERIA: Dict[str, str] = dict(load_category_classification_prompt()["categories"])


def load_query_catalog() -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Build the query-parsing catalog for all 22 categories from shared definitions and query instructions."""
    schemas, _ = load_schemas()
    common_prompts = json.loads((LLM_PROMPTS_DIR / "common.json").read_text(encoding="utf-8"))
    cat_prompts: Dict[str, Dict[str, Any]] = {}
    for path in sorted((LLM_PROMPTS_DIR / "categories").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        cat_prompts[data["category"]] = data["features"]

    instructions = load_feature_instructions()
    per_cat_cfgs = load_category_prompt_configs()

    catalog: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for (_section, category), schema in sorted(schemas.items(), key=lambda item: item[0][1]):
        cat_dict: Dict[str, Dict[str, Any]] = {}
        definitions = {**common_prompts, **cat_prompts[category]}
        cat_cfg = per_cat_cfgs.get(category, {})
        category_instructions = cat_cfg.get("feature_instructions", {})

        for feature, spec in schema.items():
            # Preserve YAML order in prompt definitions and response schema enums.
            values = [v for v in spec["values"] if v not in EXCLUDED_FILTER_VALUES]
            group = "colors" if feature == "colors" else spec["type"]
            operators = FEATURE_OPERATORS[group]

            prompt_def = definitions[feature]
            # Use shared meanings, never the product classifier's decision instructions.
            val_descriptions = {value: prompt_def["values"][value] for value in values}
            lines = [prompt_def["definition"]]
            for source in (instructions, category_instructions):
                rule = source.get(feature, {}).get("filter")
                if rule:
                    lines.append(rule)
            instruction = " ".join(lines)
            lines.extend(f"- {value}: {description}" for value, description in val_descriptions.items())

            cat_dict[feature] = {
                "values": values,
                "group": group,
                "multi": group != "single_choice",
                "operators": operators,
                "instruction": instruction,
                "value_descriptions": val_descriptions,
                "definition": "\n".join(lines),
            }
        catalog[category] = cat_dict
    return catalog


def build_cerebras_full_schema(category: str, catalog: Dict[str, Dict[str, Dict[str, Any]]]) -> Dict[str, Any]:
    """Build strict JSON schema (draft-07/OpenAI style) for full LLM extraction."""
    branches: List[Dict[str, Any]] = [
        {
            "type": "object",
            "properties": {
                "feature": {"type": "string", "enum": ["price"]},
                "operator": {"type": "string", "enum": PRICE_OPERATORS},
                "value": {"type": "number"},
            },
            "required": ["feature", "operator", "value"],
            "additionalProperties": False,
        },
        {
            "type": "object",
            "properties": {
                "feature": {"type": "string", "enum": ["brand"]},
                "operator": {"type": "string", "enum": SINGLE_OPERATORS},
                "values": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["feature", "operator", "values"],
            "additionalProperties": False,
        },
    ]
    for feature, spec in catalog[category].items():
        branches.append(
            {
                "type": "object",
                "properties": {
                    "feature": {"type": "string", "enum": [feature]},
                    "operator": {"type": "string", "enum": spec["operators"]},
                    "values": {"type": "array", "items": {"type": "string", "enum": spec["values"]}},
                },
                "required": ["feature", "operator", "values"],
                "additionalProperties": False,
            }
        )
    return {
        "type": "object",
        "properties": {
            "filters": {"type": "array", "items": {"anyOf": branches}},
            "residual": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["filters", "residual"],
        "additionalProperties": False,
    }


def validate_response(
    data: Any,
    category: str,
    catalog: Dict[str, Dict[str, Dict[str, Any]]],
) -> Dict[str, Any]:
    """Validate and normalize structured LLM output."""
    if not isinstance(data, dict) or set(data.keys()) != {"filters", "residual"}:
        raise ValueError(f"Expected root keys {{'filters', 'residual'}}, got {list(data) if isinstance(data, dict) else type(data)}")
    if not isinstance(data["filters"], list):
        raise ValueError("filters must be a list")
    if not isinstance(data["residual"], list) or not all(isinstance(x, str) for x in data["residual"]):
        raise ValueError("residual must be a list of strings")

    cat_spec = catalog[category]
    cleaned_filters: List[Dict[str, Any]] = []
    for clause in data["filters"]:
        if not isinstance(clause, dict):
            raise ValueError("Filter clause must be a dict")
        feat = clause.get("feature")
        op = clause.get("operator")
        if feat == "price":
            val = clause.get("value")
            if (
                set(clause.keys()) != {"feature", "operator", "value"}
                or op not in PRICE_OPERATORS
                or type(val) not in (int, float)
                or not math.isfinite(val)
                or val < 0
            ):
                raise ValueError(f"Invalid price filter: {clause!r}")
            cleaned_filters.append({"feature": "price", "operator": op, "value": int(val) if float(val).is_integer() else float(val)})
        elif feat == "brand":
            vals = clause.get("values")
            if (
                set(clause.keys()) != {"feature", "operator", "values"}
                or op not in SINGLE_OPERATORS
                or not isinstance(vals, list)
                or not vals
                or not all(isinstance(v, str) and v.strip() for v in vals)
            ):
                raise ValueError(f"Invalid brand filter: {clause!r}")
            dedup = list(dict.fromkeys(v.strip() for v in vals))
            cleaned_filters.append({"feature": "brand", "operator": op, "values": dedup})
        else:
            if feat not in cat_spec:
                raise ValueError(f"Unsupported feature {feat!r} for category {category!r}")
            spec = cat_spec[feat]
            vals = clause.get("values")
            if (
                set(clause.keys()) != {"feature", "operator", "values"}
                or op not in spec["operators"]
                or not isinstance(vals, list)
                or not vals
                or not all(isinstance(v, str) and v in spec["values"] for v in vals)
            ):
                raise ValueError(f"Invalid categorical filter for {category}: {clause!r}")
            dedup = list(dict.fromkeys(vals))
            if op == "contains_only_one_of" and len(dedup) == 1:
                op = "contains_exactly"
            if op == "contains_all" and len(dedup) == 1:
                op = "contains_any"
            cleaned_filters.append({"feature": feat, "operator": op, "values": dedup})

    cleaned_residual = [item.strip() for item in data["residual"] if item and item.strip()]
    return {"filters": cleaned_filters, "residual": cleaned_residual}
