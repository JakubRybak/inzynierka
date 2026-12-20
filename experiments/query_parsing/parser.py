"""Public query parsing API and pipeline configuration registry."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence

from .clients.metrics import stage_metrics

if TYPE_CHECKING:
    from .clients.jev import JevClient
    from .clients.llm import CerebrasClient, VertexGeminiClient

DEFAULT_CONFIG = "two_stage_loose_qwen"
GEMINI_MODEL = "gemini-3.5-flash-lite"
QWEN_MODEL = "qwen-3.8-27b"
GPT_OSS_MODEL = "gpt-oss-120b"

CONFIGS: Dict[str, Dict[str, Any]] = {
    "two_stage_qwen": {
        "name": "two_stage_qwen",
        "architecture": "two_stage",
        "provider": "cerebras",
        "model": QWEN_MODEL,
        "reasoning_effort": "none",
        "stage_key": "two_stage_qwen",
        "required_stages": ("category", "two_stage_qwen"),
        "label": "Two-stage · Jev (Category) → Qwen 3.8 27B (Full Extraction)",
        "stage_description": "Full Extraction (closed features + brand + price + residual)",
        "model_description": "`qwen-3.8-27b` (Cerebras, `none`)",
    },
    "two_stage_gpt_oss": {
        "name": "two_stage_gpt_oss",
        "architecture": "two_stage",
        "provider": "cerebras",
        "model": GPT_OSS_MODEL,
        "reasoning_effort": "low",
        "stage_key": "two_stage_gpt_oss",
        "required_stages": ("category", "two_stage_gpt_oss"),
        "label": "Two-stage · Jev (Category) → GPT-OSS-120B (Full Extraction)",
        "stage_description": "Full Extraction (closed features + brand + price + residual)",
        "model_description": "`gpt-oss-120b` (Cerebras, `low`)",
    },
    "two_stage_loose_gemini": {
        "name": "two_stage_loose_gemini",
        "architecture": "two_stage",
        "provider": "vertex",
        "model": GEMINI_MODEL,
        "reasoning_effort": "none",
        "stage_key": "two_stage_loose_gemini",
        "required_stages": ("category", "two_stage_loose_gemini"),
        "label": "Two-stage · Jev (Category) → Gemini 3.5 Flash-Lite (Full Extraction)",
        "stage_description": "Full Extraction (closed features + brand + price + residual)",
        "model_description": "`gemini-3.5-flash-lite` (Vertex AI)",
    },
    "three_stage_qwen": {
        "name": "three_stage_qwen",
        "architecture": "three_stage",
        "provider": "cerebras",
        "model": QWEN_MODEL,
        "reasoning_effort": "none",
        "stage_key": "three_stage_qwen",
        "required_stages": ("category", "closed_features", "three_stage_qwen"),
        "label": "Three-stage · Jev (Category) → Jev (Closed Features) → Qwen 3.8 27B (Open Extraction)",
        "stage_description": "Open Extraction (brand + price + residual after Jev Closed Features)",
        "model_description": "`qwen-3.8-27b` (Cerebras, `none`)",
    },
    "three_stage_gpt_oss": {
        "name": "three_stage_gpt_oss",
        "architecture": "three_stage",
        "provider": "cerebras",
        "model": GPT_OSS_MODEL,
        "reasoning_effort": "low",
        "stage_key": "three_stage_gpt_oss",
        "required_stages": ("category", "closed_features", "three_stage_gpt_oss"),
        "label": "Three-stage · Jev (Category) → Jev (Closed Features) → GPT-OSS-120B (Open Extraction)",
        "stage_description": "Open Extraction (brand + price + residual after Jev Closed Features)",
        "model_description": "`gpt-oss-120b` (Cerebras, `low`)",
    },
}

for model_name in ("qwen", "gpt_oss"):
    base = CONFIGS[f"two_stage_{model_name}"]
    name = f"two_stage_loose_{model_name}"
    CONFIGS[name] = {
        **base, "name": name, "stage_key": name, "required_stages": ("category", name),
        "label": f"Two-stage loose · {base['model']} (filter list)",
        "stage_description": "Full extraction with a variable-length filter list",
    }
    base["feature_based"] = True
    base["stage_description"] = "Full extraction with a dedicated field per closed feature"
    name = f"single_stage_{model_name}"
    CONFIGS[name] = {
        **CONFIGS[f"two_stage_loose_{model_name}"],
        "name": name, "architecture": "single_stage", "stage_key": name,
        "required_stages": (name,), "label": f"Single-stage · {CONFIGS[f'two_stage_{model_name}']['model']}",
        "stage_description": "Category, filters and residual in one call",
    }


CONFIG_ALIASES: Dict[str, str] = {k: k for k in CONFIGS}


def resolve_config_name(config: str) -> str:
    """Resolve a configuration name to its canonical key in CONFIGS."""
    key = config.strip()
    if key not in CONFIGS:
        valid = ", ".join(CONFIGS.keys())
        raise ValueError(f"Unknown configuration {config!r}. Available configurations: {valid}")
    return key


def resolve_config_list(configs: Optional[Sequence[str]] = None) -> List[str]:
    """Resolve a sequence of configuration names (or ['all'] / None) into an ordered deduplicated list."""
    if not configs or any(c.strip().lower() == "all" for c in configs):
        return list(CONFIGS.keys())
    resolved: List[str] = []
    for item in configs:
        for part in item.split(","):
            part = part.strip()
            if not part:
                continue
            canon = resolve_config_name(part)
            if canon not in resolved:
                resolved.append(canon)
    return resolved


def assemble_stage_prediction(stages: Dict[str, Any], config: str) -> Dict[str, Any]:
    """Assemble predicted output and stage latencies/costs for a single query from recorded stages."""
    canon = resolve_config_name(config)
    spec = CONFIGS[canon]
    if spec["architecture"] == "single_stage":
        stage = stages[canon]
        return {
            "predicted": {key: stage[key] for key in ("category", "filters", "residual")},
            "step1_latency_seconds": 0.0, "step2_1_latency_seconds": 0.0,
            "step2_llm_latency_seconds": stage["latency_seconds"],
            "total_latency_seconds": stage["latency_seconds"], "total_cost_usd": stage["cost_usd"],
        }
    s_cat = stages["category"]
    cat = s_cat["category"]
    t1 = float(s_cat["latency_seconds"])
    c1 = float(s_cat["cost_usd"])

    if cat is None:
        return {
            "predicted": {"category": None, "filters": [], "residual": []},
            "step1_latency_seconds": t1,
            "step2_1_latency_seconds": 0.0,
            "step2_llm_latency_seconds": 0.0,
            "total_latency_seconds": round(t1, 4),
            "total_cost_usd": round(c1, 12),
        }

    stage_key = spec["stage_key"]
    s_llm = stages[stage_key]
    if spec["architecture"] == "two_stage":
        t_llm = float(s_llm["latency_seconds"])
        c_llm = float(s_llm["cost_usd"])
        return {
            "predicted": {
                "category": cat,
                "filters": list(s_llm["filters"]),
                "residual": list(s_llm["residual"]),
            },
            "step1_latency_seconds": t1,
            "step2_1_latency_seconds": 0.0,
            "step2_llm_latency_seconds": t_llm,
            "total_latency_seconds": round(t1 + t_llm, 4),
            "total_cost_usd": round(c1 + c_llm, 12),
        }

    s_feat = stages["closed_features"]
    t2_1 = float(s_feat["latency_seconds"])
    c2_1 = float(s_feat["cost_usd"])
    t_open = float(s_llm["latency_seconds"])
    c_open = float(s_llm["cost_usd"])
    return {
        "predicted": {
            "category": cat,
            "filters": list(s_feat["filters"]) + list(s_llm["filters"]),
            "residual": list(s_llm["residual"]),
        },
        "step1_latency_seconds": t1,
        "step2_1_latency_seconds": t2_1,
        "step2_llm_latency_seconds": t_open,
        "total_latency_seconds": round(t1 + t2_1 + t_open, 4),
        "total_cost_usd": round(c1 + c2_1 + c_open, 12),
    }


class QueryParser:
    """Reusable, thread-safe query parser supporting all pipeline configurations."""

    def __init__(
        self,
        *,
        catalog: Optional[Dict[str, Dict[str, Dict[str, Any]]]] = None,
        jev_budget_usd: float = 0.50,
        jev_client: Optional[JevClient] = None,
        gemini_client: Optional[VertexGeminiClient] = None,
        cerebras_clients: Optional[Dict[str, CerebrasClient]] = None,
    ) -> None:
        if catalog is None:
            from .core.catalog import load_query_catalog

            catalog = load_query_catalog()
        self.catalog = catalog
        self.jev_budget_usd = jev_budget_usd
        self._jev_client = jev_client
        self._gemini_client = gemini_client
        self._cerebras_clients: Dict[str, CerebrasClient] = dict(cerebras_clients or {})
        self._lock = threading.Lock()

    def _get_jev(self) -> JevClient:
        with self._lock:
            if self._jev_client is None:
                from .clients.jev import JevClient

                self._jev_client = JevClient(budget_usd=self.jev_budget_usd)
            return self._jev_client

    def _get_gemini(self) -> VertexGeminiClient:
        with self._lock:
            if self._gemini_client is None:
                from .clients.llm import VertexGeminiClient

                self._gemini_client = VertexGeminiClient()
            return self._gemini_client

    def _get_cerebras(self, spec: Dict[str, Any]) -> CerebrasClient:
        model = spec["model"]
        with self._lock:
            if model not in self._cerebras_clients:
                from .clients.llm import CerebrasClient

                self._cerebras_clients[model] = CerebrasClient(
                    model=model,
                    reasoning_effort=spec["reasoning_effort"],
                )
            return self._cerebras_clients[model]

    def warmup(self, configs: Optional[Sequence[str]] = None) -> Dict[str, float]:
        """Warm up network connections for the specified configurations."""
        resolved = resolve_config_list(configs)
        timings: Dict[str, float] = {}
        if any(CONFIGS[c]["architecture"] != "single_stage" for c in resolved):
            timings["jev"] = self._get_jev().warmup()
        for cfg_name in resolved:
            spec = CONFIGS[cfg_name]
            if spec["provider"] == "vertex" and "gemini" not in timings:
                timings["gemini"] = self._get_gemini().warmup(self.catalog)
            elif spec["provider"] == "cerebras":
                model = spec["model"]
                if model not in timings:
                    timings[model] = self._get_cerebras(spec).warmup_full(self.catalog)
        return timings

    def parse(
        self,
        query: str,
        config: str = DEFAULT_CONFIG,
        *,
        include_meta: bool = False,
    ) -> Dict[str, Any]:
        """Extract category, filters, and residual concepts from a user query using `config`."""
        from .clients.jev import (
            category_payload,
            closed_features_payload,
            filters_from_answers,
        )

        canon = resolve_config_name(config)
        spec = CONFIGS[canon]
        if spec["architecture"] == "single_stage":
            call = self._get_cerebras(spec).extract_single(query, self.catalog)
            stages = {canon: {**call.parsed, **stage_metrics(call)}}
        else:
            jev = self._get_jev()

            cat_res = jev.call(category_payload(query))
            choice = cat_res.answers["category"]["choice"]
            category = None if choice == "outside" else choice

            stages: Dict[str, Any] = {
                "category": {
                    "category": category,
                    **stage_metrics(cat_res),
                }
            }

            if category is not None:
                if spec["architecture"] == "two_stage":
                    if spec["provider"] == "vertex":
                        llm_res = self._get_gemini().extract_full(query, category, self.catalog)
                    elif spec.get("feature_based"):
                        llm_res = self._get_cerebras(spec).extract_features(query, category, self.catalog)
                    else:
                        llm_res = self._get_cerebras(spec).extract_full(query, category, self.catalog)
                    stages[spec["stage_key"]] = {
                        "filters": llm_res.parsed["filters"],
                        "residual": llm_res.parsed["residual"],
                        **stage_metrics(llm_res),
                    }
                else:
                    fp, fmap = closed_features_payload(query, category, self.catalog)
                    feat_res = jev.call(fp)
                    closed_filters = filters_from_answers(feat_res.answers, category, self.catalog, fmap)
                    stages["closed_features"] = {
                        "filters": closed_filters,
                        **stage_metrics(feat_res),
                    }
                    open_res = self._get_cerebras(spec).extract_open(
                        query, category, closed_filters, self.catalog
                    )
                    stages[spec["stage_key"]] = {
                        "filters": open_res.parsed["filters"],
                        "residual": open_res.parsed["residual"],
                        **stage_metrics(open_res),
                    }

        assembled = assemble_stage_prediction(stages, canon)
        result = dict(assembled["predicted"])
        if include_meta:
            result["_meta"] = {
                "stages": stages,
                "total_without_cache_discount_usd": sum(
                    stage.get("cost", {}).get("total_without_cache_discount_usd", stage["cost_usd"])
                    for stage in stages.values()
                ),
                "config": canon,
                "label": spec["label"],
                "category_latency_seconds": assembled["step1_latency_seconds"],
                "closed_features_latency_seconds": assembled["step2_1_latency_seconds"],
                "llm_latency_seconds": assembled["step2_llm_latency_seconds"],
                "total_latency_seconds": assembled["total_latency_seconds"],
                "total_cost_usd": assembled["total_cost_usd"],
            }
        return result


_DEFAULT_PARSER: Optional[QueryParser] = None
_DEFAULT_LOCK = threading.Lock()


def get_default_parser() -> QueryParser:
    """Return the lazily initialized singleton QueryParser."""
    global _DEFAULT_PARSER
    with _DEFAULT_LOCK:
        if _DEFAULT_PARSER is None:
            _DEFAULT_PARSER = QueryParser()
        return _DEFAULT_PARSER


def parse_query(
    query: str,
    config: str = DEFAULT_CONFIG,
    *,
    include_meta: bool = False,
    parser: Optional[QueryParser] = None,
    extractor: Optional[QueryParser] = None,
) -> Dict[str, Any]:
    """Parse category, filters, and residual from `query` using the specified `config`."""
    active_parser = parser if parser is not None else (extractor if extractor is not None else get_default_parser())
    return active_parser.parse(query, config=config, include_meta=include_meta)


def main() -> None:
    import argparse
    import json

    arg_parser = argparse.ArgumentParser(description="Parse category, filters, and residual from shopping queries.")
    arg_parser.add_argument("query", nargs="?", help="Shopping query to parse")
    arg_parser.add_argument(
        "--config",
        default=DEFAULT_CONFIG,
        choices=list(CONFIGS.keys()),
        help=f"Pipeline configuration to use (default: {DEFAULT_CONFIG})",
    )
    arg_parser.add_argument(
        "--json",
        action="store_true",
        dest="output_json",
        help="Output raw JSON including latency and cost metadata",
    )
    args = arg_parser.parse_args()
    if not args.query:
        arg_parser.print_help()
        return

    result = parse_query(args.query, config=args.config, include_meta=True)
    if args.output_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        meta = result.get("_meta", {})
        print(f"Query:     {result['query']!r}")
        print(f"Config:    {meta.get('config')} ({meta.get('label')})")
        print(f"Category:  {result.get('category') or 'None (outside catalog)'}")
        print("Filters:")
        if result.get("filters"):
            for f in result["filters"]:
                val = f.get("value") if f.get("feature") == "price" else f.get("values")
                print(f"  • {f['feature']} {f['operator']} {val}")
        else:
            print("  (none)")
        print(f"Residual:  {result.get('residual') or '[]'}")
        print(
            f"Latency:   {meta.get('total_latency_seconds', 0):.3f}s "
            f"(cat: {meta.get('category_latency_seconds', 0):.3f}s, "
            f"closed: {meta.get('closed_features_latency_seconds', 0):.3f}s, "
            f"llm: {meta.get('llm_latency_seconds', 0):.3f}s)"
        )
        print(f"Cost:      ${meta.get('total_cost_usd', 0):.6f}")


if __name__ == "__main__":
    main()
