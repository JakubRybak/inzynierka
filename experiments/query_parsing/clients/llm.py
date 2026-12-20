"""LLM clients (Vertex AI Gemini 3.5 Flash-Lite & Cerebras Qwen 3.8 27B / GPT-OSS-120B) and YAML prompt builders."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import threading
import time
from typing import Any, Dict, List, Optional

import google.auth
from google.auth.transport.requests import AuthorizedSession, Request
import requests

from .metrics import cerebras_metrics, vertex_metrics
from ..core.catalog import (
    build_cerebras_full_schema,
    build_cerebras_open_schema,
    build_cerebras_single_schema,
    build_vertex_full_schema,
    validate_response,
)
from ..core.feature_output import build_feature_schema, feature_example, normalize_features
from ..core.few_shots import CATEGORY_FEW_SHOTS, PER_CATEGORY_FEW_SHOTS
from ..core.prompts_loader import (
    load_category_prompt_configs,
    load_category_classification_prompt,
    load_single_prompt,
    load_feature_instructions,
    load_full_extraction_prompt,
    load_open_extraction_prompt,
)

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_GCP_PROJECT = os.environ.get("GOOGLE_CLOUD_PROJECT", "project-3a86f100-1aae-4780-84b")
DEFAULT_GCP_LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "global")
GEMINI_MODEL = "gemini-3.5-flash-lite"

CEREBRAS_ENDPOINT = "https://api.cerebras.ai/v1/chat/completions"
QWEN_MODEL = "qwen-3.8-27b"
GPT_OSS_MODEL = "gpt-oss-120b"

# Pricing per 1M tokens (USD)
PRICING = {
    "gemini-3.5-flash-lite": (0.30 / 1_000_000, 2.50 / 1_000_000),
    # Cerebras Developer pricing per million tokens: https://www.cerebras.ai/pricing
    "qwen-3.8-27b": (0.99 / 1_000_000, 1.49 / 1_000_000),
    "gpt-oss-120b": (0.35 / 1_000_000, 0.75 / 1_000_000),
}


def _residual_bullets(*rules: str) -> str:
    """Append optional rules to the preceding bullet without leaving empty lines."""
    return "".join(f"\n- {rule}" for rule in rules if rule)


def _residual_instructions(category, features):
    common = load_feature_instructions()
    local = load_category_prompt_configs()[category].get("feature_instructions", {})
    return [
        rule
        for name in ("category", *features)
        for source in (common, local)
        if (rule := source.get(name, {}).get("residual"))
    ]


def build_full_system_prompt(
    category: str,
    catalog: Dict[str, Dict[str, Dict[str, Any]]],
    *, feature_based=False,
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

    shots = PER_CATEGORY_FEW_SHOTS[category]
    examples_text = "\n\n".join(
        f"Query: {ex['query']}\nOutput: {json.dumps(feature_example(ex['output'], cat_spec) if feature_based else ex['output'], ensure_ascii=False)}"
        for ex in shots
    )

    filter_rules = full_cfg["filter_rules_template"].format(
        brand_rule="" if feature_based else full_cfg["brand_rule"],
        category_upper=category.upper(),
        single_feats=", ".join(single_feats),
        multi_rules=full_cfg["multi_rules"].format(multi_feats=", ".join(multi_feats)) if multi_feats else "",
        lining_rule=full_cfg["lining_rule" if "lining_composition" in cat_spec else "unsupported_lining"],
    )
    if feature_based:
        return full_cfg["feature_system_template"].format(
            category=category, category_upper=category.upper(), filter_rules=filter_rules,
            defs_text=defs_text, open_rules=_open_rules(category, cat_spec), examples_text=examples_text,
        )
    filter_rules += "\n\n" + full_cfg["price_rules"]
    residual_rules = full_cfg["residual_rules_template"].format(
        category=category, category_upper=category.upper(),
        multi_residual=_residual_bullets(full_cfg["multi_residual"]) if multi_feats else "",
        feature_residual_lines=_residual_bullets(*_residual_instructions(category, cat_spec)),
    )
    return full_cfg["system_template"].format(
        category=category, category_upper=category.upper(),
        filter_rules=filter_rules, residual_rules=residual_rules,
        defs_text=defs_text,
        examples_text=examples_text,
    )


def build_single_system_prompt(catalog):
    classification = load_category_classification_prompt()
    full = load_full_extraction_prompt()
    single = load_single_prompt()
    definitions = {}
    sections = []
    feature_residuals = []
    for category, features in catalog.items():
        sections.append(f"{category}: {classification['categories'][category]}")
        for name, spec in features.items():
            definition = f"{name} ({', '.join(spec['operators'])})\n{spec['definition']}"
            definitions.setdefault(definition, []).append(category)
        feature_residuals.extend(_residual_instructions(category, features))

    filter_rules = full["filter_rules_template"].format(
        brand_rule=full["brand_rule"],
        category_upper="THE SELECTED CATEGORY",
        single_feats="the selected category's single-choice features",
        multi_rules=full["multi_rules"].format(multi_feats="the selected category's ordinary multi-choice features"),
        lining_rule=f"If the category supports lining_composition: {full['lining_rule']} Otherwise: {full['unsupported_lining']}",
    )
    filter_rules += "\n\n" + full["price_rules"]
    residual_rules = full["residual_rules_template"].format(
        category="selected category", category_upper="THE SELECTED CATEGORY",
        multi_residual=_residual_bullets(full["multi_residual"]),
        feature_residual_lines=_residual_bullets(single["feature_residual_intro"], *dict.fromkeys(feature_residuals)),
    )
    return single["system_template"].format(
        classification_examples=json.dumps(CATEGORY_FEW_SHOTS, ensure_ascii=False),
        classification=classification["instructions"], outside=classification["outside_description"],
        filter_rules=filter_rules, residual_rules=residual_rules, categories="\n".join(sections),
        definitions="\n\n".join(f"{', '.join(categories)}\n{definition}"
                                for definition, categories in definitions.items()),
        examples="\n".join(json.dumps({"query": ex["query"], "category": category, **ex["output"]},
                                      ensure_ascii=False)
                           for category in catalog for ex in PER_CATEGORY_FEW_SHOTS[category]),
    )


def _open_rules(category, cat_spec):
    open_cfg = load_open_extraction_prompt()
    full_cfg = load_full_extraction_prompt()
    return open_cfg["open_rules"].format(
        category=category, category_upper=category.upper(),
        optional_rules=_residual_bullets(
            full_cfg["multi_residual"] if any(s["group"] == "multi_choice" for s in cat_spec.values()) else "",
            open_cfg["unsupported_lining"] if "lining_composition" not in cat_spec else "",
        ),
        feature_residual_lines=_residual_bullets(*_residual_instructions(category, cat_spec)),
    )


def build_open_system_prompt(
    category: str,
    catalog: Dict[str, Dict[str, Dict[str, Any]]],
) -> str:
    """Build an open_extraction system prompt (brand, price, residual) strictly scoped to `category` from YAML."""
    open_cfg = load_open_extraction_prompt()
    cat_spec = catalog[category]
    vocab = {feat: spec["values"] for feat, spec in cat_spec.items()}
    shots = PER_CATEGORY_FEW_SHOTS[category]
    examples_text = "\n\n".join(
        f"Already Extracted Catalog Filters: {json.dumps([f for f in ex['output']['filters'] if f['feature'] not in ('brand', 'price')], ensure_ascii=False)}\n"
        f"Query: {ex['query']}\n"
        f"Output: {json.dumps({'filters': [f for f in ex['output']['filters'] if f['feature'] in ('brand', 'price')], 'residual': ex['output']['residual']}, ensure_ascii=False)}"
        for ex in shots
    )

    return open_cfg["system_template"].format(
        category=category,
        category_upper=category.upper(),
        vocab_json=json.dumps(vocab, ensure_ascii=False),
        open_rules=_open_rules(category, cat_spec),
        examples_text=examples_text,
    )


build_auxiliary_system_prompt = build_open_system_prompt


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


def build_open_user_message(
    query: str,
    category: str,
    closed_filters: List[Dict[str, Any]],
) -> str:
    return load_open_extraction_prompt()["user_template"].format(
        category=category,
        jev_filters_json=json.dumps(closed_filters, ensure_ascii=False),
        query=query,
    )


build_auxiliary_user_message = build_open_user_message


class InvalidModelResponse(ValueError):
    """A completed model response that cannot be used by the parser."""

    def __init__(self, message, raw_response, latency_seconds, cost_usd=0.0, *, metrics=None):
        super().__init__(message)
        self.raw_response = raw_response
        self.latency_seconds = latency_seconds
        self.metrics = metrics
        self.cost_usd = metrics["cost"]["total_usd"] if metrics else cost_usd


def validate_model_response(raw, category, catalog, elapsed, details, **kwargs):
    try:
        return validate_response(raw, category, catalog, **kwargs)
    except (ValueError, KeyError, TypeError) as error:
        raise InvalidModelResponse(str(error), raw, elapsed, metrics=details) from error


@dataclass
class LLMCallResult:
    parsed: Dict[str, Any]
    latency_seconds: float
    cost_usd: float
    model: str
    usage: Dict[str, Any]
    metrics: dict | None = None


class VertexGeminiClient:
    """Vertex AI client for gemini-3.5-flash-lite with structured output and minimal thinking."""

    def __init__(
        self,
        project: str = DEFAULT_GCP_PROJECT,
        location: str = DEFAULT_GCP_LOCATION,
        model: str = GEMINI_MODEL,
        timeout: float = 30.0,
    ):
        self.project = project
        self.location = location
        self.model = model
        self.timeout = timeout
        self._session: Optional[AuthorizedSession] = None
        self.lock = threading.Lock()
        self.total_cost_usd = 0.0

    @property
    def session(self) -> AuthorizedSession:
        if self._session is None:
            credentials, _ = google.auth.default(
                scopes=["https://www.googleapis.com/auth/cloud-platform"],
                quota_project_id=self.project,
            )
            credentials.refresh(Request())
            self._session = AuthorizedSession(
                credentials.with_quota_project(self.project),
                max_refresh_attempts=2,
            )
        return self._session

    @property
    def endpoint(self) -> str:
        return (
            f"https://aiplatform.googleapis.com/v1/projects/{self.project}/"
            f"locations/{self.location}/publishers/google/models/{self.model}:generateContent"
        )

    def extract_full(
        self,
        query: str,
        category: str,
        catalog: Dict[str, Dict[str, Dict[str, Any]]],
    ) -> LLMCallResult:
        schema = build_vertex_full_schema(category, catalog)
        sys_prompt = build_full_system_prompt(category, catalog)
        user_msg = build_full_user_message(query, category)
        payload = {
            "systemInstruction": {"parts": [{"text": sys_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_msg}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "temperature": 0.0,
                "maxOutputTokens": 2048,
            },
        }
        with self.lock:
            for attempt in range(3):
                t0 = time.perf_counter()
                try:
                    response = self.session.post(
                        self.endpoint,
                        json=payload,
                        timeout=(10.0, self.timeout),
                        allow_redirects=False,
                    )
                    elapsed = time.perf_counter() - t0
                    if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                        time.sleep(2.0 * (attempt + 1))
                        continue
                    if not response.ok:
                        raise RuntimeError(f"Vertex Gemini HTTP {response.status_code}: {response.text[:400]}")
                    raw = response.json()
                    break
                except requests.RequestException as e:
                    if attempt < 2:
                        time.sleep(2.0 * (attempt + 1))
                        continue
                    raise RuntimeError(f"Vertex Gemini network error: {e}") from e

        candidates = raw.get("candidates", [])
        if not candidates:
            raise RuntimeError(f"Vertex Gemini returned no candidates: {raw}")
        usage = raw.get("usageMetadata", {})
        details = vertex_metrics(usage, elapsed, *PRICING[self.model])
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
        try:
            parsed_raw = json.loads(text)
        except (ValueError, TypeError) as error:
            raise InvalidModelResponse(str(error), text, elapsed, metrics=details) from error
        validated = validate_model_response(parsed_raw, category, catalog, elapsed, details, open_only=False)

        cost = details["cost"]["total_usd"]
        self.total_cost_usd += cost

        return LLMCallResult(
            parsed=validated,
            latency_seconds=elapsed,
            cost_usd=cost,
            model=self.model,
            usage=usage,
            metrics=details,
        )

    def warmup(self, catalog: Dict[str, Dict[str, Dict[str, Any]]]) -> float:
        res = self.extract_full("black t-shirt", "T-shirts", catalog)
        return res.latency_seconds


class CerebrasClient:
    """Direct Cerebras API client supporting Qwen 3.8 27B and GPT-OSS-120B."""

    def __init__(
        self,
        model: str,
        reasoning_effort: str,
        api_key: Optional[str] = None,
        timeout: float = 30.0,
    ):
        self.model = model
        self.reasoning_effort = reasoning_effort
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

        usage = {**raw.get("usage", {}), "time_info": raw.get("time_info")}
        content = raw["choices"][0]["message"].get("content")
        try:
            parsed_raw = json.loads(content)
        except (ValueError, TypeError) as error:
            details = cerebras_metrics(usage, elapsed, *PRICING[self.model])
            raise InvalidModelResponse(str(error), content, elapsed, metrics=details) from error
        return parsed_raw, elapsed, usage

    def extract_single(self, query, catalog) -> LLMCallResult:
        schema = build_cerebras_single_schema(catalog)
        raw, elapsed, usage = self._post_structured(
            build_single_system_prompt(catalog), f"Query: {query}", "query_single_extraction", schema
        )
        details = cerebras_metrics(usage, elapsed, *PRICING[self.model])
        original = dict(raw)
        try:
            if set(raw) != {"category", "filters", "residual"}:
                raise ValueError("Expected category, filters and residual")
            category = raw["category"]
            content = {key: raw[key] for key in ("filters", "residual")}
            if category == "outside":
                if content != {"filters": [], "residual": []}:
                    raise ValueError("Outside queries require empty filters and residual")
                validated = {"category": None, **content}
            else:
                if category not in catalog:
                    raise ValueError(f"Unknown category: {category}")
                validated = {"category": category, **validate_response(content, category, catalog)}
        except (ValueError, KeyError, TypeError) as error:
            raise InvalidModelResponse(str(error), original, elapsed, metrics=details) from error
        return self._result(validated, elapsed, usage, details)

    def extract_features(self, query, category, catalog) -> LLMCallResult:
        raw, elapsed, usage = self._post_structured(
            build_full_system_prompt(category, catalog, feature_based=True),
            build_full_user_message(query, category), "query_feature_extraction",
            build_feature_schema(category, catalog),
        )
        details = cerebras_metrics(usage, elapsed, *PRICING[self.model])
        try:
            validated = normalize_features(raw, category, catalog)
        except (ValueError, KeyError, TypeError) as error:
            raise InvalidModelResponse(str(error), raw, elapsed, metrics=details) from error
        return self._result(validated, elapsed, usage, details)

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
        details = cerebras_metrics(usage, elapsed, *PRICING[self.model])
        validated = validate_model_response(parsed_raw, category, catalog, elapsed, details, open_only=False)
        return self._result(validated, elapsed, usage, details)

    def _result(self, validated, elapsed, usage, details) -> LLMCallResult:
        cost = details["cost"]["total_usd"]
        self.total_cost_usd += cost
        return LLMCallResult(
            parsed=validated,
            latency_seconds=elapsed,
            cost_usd=cost,
            model=self.model,
            usage=usage,
            metrics=details,
        )

    def extract_open(
        self,
        query: str,
        category: str,
        closed_filters: List[Dict[str, Any]],
        catalog: Dict[str, Dict[str, Dict[str, Any]]],
    ) -> LLMCallResult:
        schema = build_cerebras_open_schema()
        sys_prompt = build_open_system_prompt(category, catalog)
        user_msg = build_open_user_message(query, category, closed_filters)
        parsed_raw, elapsed, usage = self._post_structured(
            sys_prompt, user_msg, "query_open_extraction", schema
        )
        details = cerebras_metrics(usage, elapsed, *PRICING[self.model])
        validated = validate_model_response(parsed_raw, category, catalog, elapsed, details, open_only=True)
        return self._result(validated, elapsed, usage, details)

    extract_auxiliary = extract_open

    def warmup_full(self, catalog: Dict[str, Dict[str, Dict[str, Any]]]) -> float:
        res = self.extract_full("black t-shirt", "T-shirts", catalog)
        return res.latency_seconds

    def warmup_open(self, catalog: Dict[str, Dict[str, Dict[str, Any]]]) -> float:
        res = self.extract_open(
            "black t-shirt",
            "T-shirts",
            [{"feature": "colors", "operator": "contains_exactly", "values": ["Black"]}],
            catalog,
        )
        return res.latency_seconds

    warmup_auxiliary = warmup_open
