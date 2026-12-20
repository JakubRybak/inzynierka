"""Configurable benchmark runner for query parsing pipelines."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Set

from ..clients.metrics import stage_metrics
from ..clients.jev import (
    JevClient,
    category_payload,
    closed_features_payload,
    filters_from_answers,
)
from ..clients.llm import (
    InvalidModelResponse,
    CerebrasClient,
    VertexGeminiClient,
)
from ..core.catalog import load_query_catalog
from ..parser import (
    CONFIGS,
    resolve_config_list,
)
from .dataset import load_dataset_rows

HERE = Path(__file__).resolve().parent
RESULTS_DIR = HERE.parent / "results"


def required_stages_for_configs(selected_configs: Sequence[str]) -> Set[str]:
    """Return the set of stage keys required to evaluate `selected_configs`."""
    stages: Set[str] = set()
    for cfg in resolve_config_list(selected_configs):
        stages.update(CONFIGS[cfg]["required_stages"])
    return stages


def run_benchmark(
    *,
    configs: Optional[Sequence[str]] = None,
    dataset: Optional[str] = None,
    budget_usd: Optional[float] = None,
    output_path: Optional[Path] = None,
    fresh: bool = False,
) -> Dict[str, Any]:
    """Run benchmark on `configs` over the selected test dataset and save JSON results."""
    selected_configs = resolve_config_list(configs)
    needed_stages = required_stages_for_configs(selected_configs)

    catalog = load_query_catalog()
    rows = load_dataset_rows(dataset)
    dataset_name = dataset or "all"
    if output_path is None:
        output_path = RESULTS_DIR / f"benchmark_{dataset_name}.json"

    effective_budget = (
        budget_usd
        if budget_usd is not None
        else max(0.20, round(len(rows) * 0.0035, 3))
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    state: Optional[Dict[str, Any]] = None
    if output_path.exists() and not fresh:
        loaded = json.loads(output_path.read_text(encoding="utf-8"))
        loaded_queries = loaded.get("queries", [])
        saved_cases = [(q["query"], q["expected"]) for q in loaded_queries]
        current_cases = [(r["query"], r["expected"]) for r in rows]
        if saved_cases == current_cases and loaded.get("dataset") == dataset_name:
            if loaded.get("schema_version") != 2 and any(key in row["stages"]
                   for row in loaded_queries for key in ("two_stage_qwen", "two_stage_gpt_oss")):
                raise ValueError("Legacy two-stage checkpoint. Use a new output file or --fresh.")
            state = loaded
            state.pop("summaries", None)
            state["schema_version"] = 2
            state["dataset"] = dataset_name
            state["selected_configs"] = selected_configs
            print(f"Resuming from existing checkpoint: {output_path}", flush=True)
        else:
            print(
                f"Existing file {output_path} has a different queries or expected outputs; initializing new state.",
                flush=True,
            )

    if state is None:
        state = {
            "schema_version": 2,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "dataset": dataset_name,
            "sample_size": len(rows),
            "selected_configs": selected_configs,
            "queries": [
                {
                    "index": idx,
                    "query": row["query"],
                    "language": row["language"],
                    "complexity": row["complexity"],
                    "source": row["source"],
                    "expected": row["expected"],
                    "stages": {},
                }
                for idx, row in enumerate(rows)
            ],
        }

    def save_state() -> None:
        output_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    queries = state["queries"]

    # 1. Jev Stage: category & closed_features (closed features only for three-stage configurations)
    run_closed_features = "closed_features" in needed_stages
    needs_jev = "category" in needed_stages and any(
        "category" not in q["stages"]
        or (
            run_closed_features
            and q["stages"]["category"]["category"] is not None
            and "closed_features" not in q["stages"]
        )
        for q in queries
    )
    if needs_jev:
        jev = JevClient(budget_usd=effective_budget)
        w = jev.warmup()
        print(f"[Jev 1.14] Warmup completed in {w:.3f}s", flush=True)
        for q in queries:
            if "category" not in q["stages"]:
                res = jev.call(category_payload(q["query"]))
                choice = res.answers["category"]["choice"]
                cat = None if choice == "outside" else choice
                q["stages"]["category"] = {
                    "category": cat,
                    **stage_metrics(res),
                }
                save_state()
            cat = q["stages"]["category"]["category"]
            if run_closed_features and cat is not None and "closed_features" not in q["stages"]:
                fp, fmap = closed_features_payload(q["query"], cat, catalog)
                f_res = jev.call(fp)
                closed_filters = filters_from_answers(f_res.answers, cat, catalog, fmap)
                q["stages"]["closed_features"] = {
                    "filters": closed_filters,
                    **stage_metrics(f_res),
                }
                save_state()
            print(
                f"  [Jev] {q['index']+1}/{len(queries)} cat={cat} "
                f"t_cat={q['stages']['category']['latency_seconds']:.3f}s "
                f"t_closed={q['stages'].get('closed_features', {}).get('latency_seconds', 0.0):.3f}s | {q['query']}",
                flush=True,
            )

    # 2. Full Extraction: Gemini 3.5 Flash-Lite (Vertex AI)
    if "two_stage_loose_gemini" in needed_stages and any(
        q["stages"]["category"]["category"] is not None and "two_stage_loose_gemini" not in q["stages"]
        for q in queries
    ):
        gemini = VertexGeminiClient()
        w = gemini.warmup(catalog)
        print(f"[two_stage_loose_gemini · Gemini 3.5 Flash-Lite] Warmup completed in {w:.3f}s", flush=True)
        for q in queries:
            cat = q["stages"]["category"]["category"]
            if cat is None or "two_stage_loose_gemini" in q["stages"]:
                continue
            try:
                res = gemini.extract_full(q["query"], cat, catalog)
                q["stages"]["two_stage_loose_gemini"] = {
                    "filters": res.parsed["filters"],
                    "residual": res.parsed["residual"],
                    **stage_metrics(res),
                }
            except InvalidModelResponse as error:
                q["stages"]["two_stage_loose_gemini"] = {
                    "status": "invalid_response", "error": str(error),
                    "raw_response": error.raw_response,
                    **stage_metrics(error),
                }
            save_state()
            print(
                f"  [two_stage_loose_gemini] {q['index']+1}/{len(queries)} t={q['stages']['two_stage_loose_gemini']['latency_seconds']:.3f}s | {q['query']}",
                flush=True,
            )

    # Reuse the same category decision and client across variants of each model.
    clients = {}
    for name in selected_configs:
        spec = CONFIGS[name]
        if spec["provider"] != "cerebras" or spec["architecture"] == "single_stage":
            continue
        pending = [row for row in queries if name not in row["stages"]
                   and row["stages"]["category"]["category"] is not None]
        if not pending:
            continue
        model = spec["model"]
        if model not in clients:
            clients[model] = CerebrasClient(model=model, reasoning_effort=spec["reasoning_effort"])
            clients[model].warmup_full(catalog)
        client = clients[model]
        for row in pending:
            stages = row["stages"]
            category = stages["category"]["category"]
            try:
                if spec["architecture"] == "three_stage":
                    result = client.extract_open(row["query"], category, stages["closed_features"]["filters"], catalog)
                elif spec.get("feature_based"):
                    result = client.extract_features(row["query"], category, catalog)
                else:
                    result = client.extract_full(row["query"], category, catalog)
                stages[name] = {**result.parsed, **stage_metrics(result)}
            except InvalidModelResponse as error:
                stages[name] = {"status": "invalid_response", "error": str(error),
                                "raw_response": error.raw_response, **stage_metrics(error)}
            save_state()
            print(f"[{name}] {row['index']+1}/{len(queries)}", flush=True)

    for name in selected_configs:
        spec = CONFIGS[name]
        if spec["architecture"] != "single_stage":
            continue
        pending = [q for q in queries if name not in q["stages"]]
        if pending:
            client = CerebrasClient(model=spec["model"], reasoning_effort=spec["reasoning_effort"])
            for q in pending:
                try:
                    result = client.extract_single(q["query"], catalog)
                    q["stages"][name] = {
                        **result.parsed, **stage_metrics(result),
                    }
                except InvalidModelResponse as error:
                    q["stages"][name] = {
                        "status": "invalid_response", "error": str(error),
                        "raw_response": error.raw_response,
                        **stage_metrics(error),
                    }
                save_state()

    save_state()
    return state
