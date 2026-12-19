"""Qwen structured extraction and YAML prompt builders."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import threading
import time
from typing import Any, Dict, List, Optional

import requests

from ..core.catalog import (
    build_cerebras_full_schema,
    validate_response,
)
from ..core.few_shots import PER_CATEGORY_FEW_SHOTS
from ..core.prompts_loader import (
    load_category_prompt_configs,
    load_feature_definitions_prompt,
    load_full_extraction_prompt,
)

ROOT = Path(__file__).resolve().parents[3]
CEREBRAS_ENDPOINT = "https://api.cerebras.ai/v1/chat/completions"
QWEN_MODEL = "qwen-3.8-27b"

# Cerebras Developer pricing per million tokens: https://www.cerebras.ai/pricing
INPUT_RATE = 0.99 / 1_000_000
OUTPUT_RATE = 1.49 / 1_000_000


def _category_narrow_substyle_rules(category: str, cat_features: Dict[str, Dict[str, Any]]) -> List[str]:
    """Return narrow sub-style residual rules strictly applicable to `category` from YAML."""
    sub_cfg = load_feature_definitions_prompt()["substyle_rules"]
    cat_sub_rules = load_category_prompt_configs().get(category, {}).get("substyle_rules", [])

    rules: List[str] = list(sub_cfg.get("always", []))
    by_feat = sub_cfg.get("by_feature_value", [])

    for cond in by_feat:
        feat = cond["feature"]
        val = cond["value"]
        if feat == "neckline" and feat in cat_features and (val is None or val in cat_features[feat]["values"]):
            rules.append(cond["rule"])

    if category in ("Shirts", "Classic Coats"):
        rules.extend(cat_sub_rules)

    for cond in by_feat:
        feat = cond["feature"]
        val = cond["value"]
        if feat != "neckline" and feat in cat_features and (val is None or val in cat_features[feat]["values"]):
            rules.append(cond["rule"])

    if category not in ("Shirts", "Classic Coats"):
        rules.extend(cat_sub_rules)

    return rules


def build_full_system_prompt(
    category: str,
    catalog: Dict[str, Dict[str, Dict[str, Any]]],
) -> str:
    """Build a full_extraction system prompt strictly scoped to `category` from YAML."""
    full_cfg = load_full_extraction_prompt()
    cat_spec = catalog[category]
    single_feats = [f for f, s in cat_spec.items() if not s["multi"]]
    multi_feats = [f for f, s in cat_spec.items() if s["group"] == "multi_choice"]

    defs = []
    for feature, spec in cat_spec.items():
        op_kind = spec["group"].replace("_", "-")
        defs.append(f"### {feature} ({op_kind}; operators: {', '.join(spec['operators'])})\n{spec['definition']}")
    defs_text = "\n\n".join(defs)

    substyle_lines = "\n".join(_category_narrow_substyle_rules(category, cat_spec))
    shots = PER_CATEGORY_FEW_SHOTS[category]
    examples_text = "\n".join(
        f"Query: {ex['query']}\nOutput: {json.dumps(ex['output'], ensure_ascii=False)}\n"
        for ex in shots
    )

    filter_rules = full_cfg["filter_rules_template"].format(
        category_upper=category.upper(),
        single_feats=", ".join(single_feats),
        multi_rules=full_cfg["multi_rules"].format(multi_feats=", ".join(multi_feats)) if multi_feats else "",
        lining_rule=full_cfg["lining_rule" if "lining_composition" in cat_spec else "unsupported_lining"],
    )
    residual_rules = full_cfg["residual_rules_template"].format(
        category=category, category_upper=category.upper(),
        multi_residual=full_cfg["multi_residual"] if multi_feats else "",
        substyle_lines=substyle_lines,
    )
    return full_cfg["system_template"].format(
        category=category, category_upper=category.upper(),
        filter_rules=filter_rules, residual_rules=residual_rules,
        defs_text=defs_text,
        examples_text=examples_text,
    )


def load_cerebras_key() -> str:
    if os.environ.get("CEREBRAS_API_KEY"):
        return os.environ["CEREBRAS_API_KEY"].strip()
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("CEREBRAS_API_KEY="):
                return line.split("=", 1)[1].strip()
    raise RuntimeError("Missing CEREBRAS_API_KEY in environment or .env")


def build_full_user_message(
    query: str,
    category: str,
) -> str:
    return load_full_extraction_prompt()["user_template"].format(category=category, query=query)


class InvalidModelResponse(ValueError):
    """A completed model response that cannot be used by the parser."""

    def __init__(self, message, raw_response, latency_seconds, cost_usd=0.0):
        super().__init__(message)
        self.raw_response = raw_response
        self.latency_seconds = latency_seconds
        self.cost_usd = cost_usd


def validate_model_response(raw, category, catalog, elapsed, cost=0.0):
    try:
        return validate_response(raw, category, catalog)
    except (ValueError, KeyError, TypeError) as error:
        raise InvalidModelResponse(str(error), raw, elapsed, cost) from error


@dataclass
class LLMCallResult:
    parsed: Dict[str, Any]
    latency_seconds: float
    cost_usd: float
    model: str
    usage: Dict[str, Any]


class CerebrasClient:
    """Qwen 3.8 27B via Cerebras."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        timeout: float = 30.0,
    ):
        self.model = QWEN_MODEL
        self.reasoning_effort = "none"
        self.api_key = api_key or load_cerebras_key()
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
        )
        self.lock = threading.Lock()
        self.total_cost_usd = 0.0

    def _post_structured(self, system_prompt: str, user_msg: str, schema_name: str, schema: Dict[str, Any]) -> tuple[Dict[str, Any], float, Dict[str, Any]]:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            "temperature": 0,
            "max_completion_tokens": 2048,
            "reasoning_effort": self.reasoning_effort,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "strict": True,
                    "schema": schema,
                },
            },
        }
        with self.lock:
            for attempt in range(3):
                t0 = time.perf_counter()
                try:
                    response = self.session.post(
                        CEREBRAS_ENDPOINT,
                        json=payload,
                        timeout=(10.0, self.timeout),
                        allow_redirects=False,
                    )
                    elapsed = time.perf_counter() - t0

                    if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                        time.sleep(2.0 * (attempt + 1))
                        continue
                    if not response.ok:
                        safe_text = response.text.replace(self.api_key, "[REDACTED]")
                        raise RuntimeError(f"Cerebras ({self.model}) HTTP {response.status_code}: {safe_text[:400]}")
                    raw = response.json()
                    break
                except requests.RequestException as e:
                    if attempt < 2:
                        time.sleep(2.0 * (attempt + 1))
                        continue
                    raise RuntimeError(f"Cerebras ({self.model}) network error: {e}") from e

        content = raw["choices"][0]["message"].get("content")
        try:
            parsed_raw = json.loads(content)
        except (ValueError, TypeError) as error:
            raise InvalidModelResponse(str(error), content, elapsed) from error
        usage = raw.get("usage", {})
        return parsed_raw, elapsed, usage

    def extract_full(
        self,
        query: str,
        category: str,
        catalog: Dict[str, Dict[str, Dict[str, Any]]],
    ) -> LLMCallResult:
        schema = build_cerebras_full_schema(category, catalog)
        sys_prompt = build_full_system_prompt(category, catalog)
        user_msg = build_full_user_message(query, category)
        parsed_raw, elapsed, usage = self._post_structured(
            sys_prompt, user_msg, "query_full_extraction", schema
        )
        validated = validate_model_response(parsed_raw, category, catalog, elapsed)
        return self._result(validated, elapsed, usage)

    def _result(self, validated, elapsed, usage) -> LLMCallResult:
        cost = usage.get("prompt_tokens", 0) * INPUT_RATE + usage.get("completion_tokens", 0) * OUTPUT_RATE
        self.total_cost_usd += cost
        return LLMCallResult(
            parsed=validated,
            latency_seconds=elapsed,
            cost_usd=cost,
            model=self.model,
            usage=usage,
        )

    def warmup_full(self, catalog: Dict[str, Dict[str, Dict[str, Any]]]) -> float:
        res = self.extract_full("black t-shirt", "T-shirts", catalog)
        return res.latency_seconds
