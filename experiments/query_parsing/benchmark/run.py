"""Configurable benchmark runner for query parsing pipelines."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from ..clients.jev import (
    JevClient,
    category_payload,
    closed_features_payload,
    filters_from_answers,
    normalize_query,
)
from ..clients.llm import (
    InvalidModelResponse,
    GPT_OSS_MODEL,
    QWEN_MODEL,
    CerebrasClient,
    VertexGeminiClient,
)
from ..core.catalog import load_query_catalog
from ..core.few_shots import CATEGORY_FEW_SHOTS, PER_CATEGORY_FEW_SHOTS
from ..parser import (
    CONFIGS,
    assemble_stage_prediction,
    resolve_config_list,
    resolve_config_name,
)
from .dataset import QUERIES, load_dataset_rows
from .evaluate import evaluate_predictions

HERE = Path(__file__).resolve().parent
RESULTS_DIR = HERE.parent / "results"


def assert_no_data_leakage(sample_rows: Sequence[Dict[str, Any]]) -> None:
    few_shot_queries = {normalize_query(item["query"]) for item in CATEGORY_FEW_SHOTS}
    for cat_shots in PER_CATEGORY_FEW_SHOTS.values():
        for item in cat_shots:
            few_shot_queries.add(normalize_query(item["query"]))
    overlaps = [
        row["query"]
        for row in sample_rows
        if normalize_query(row["query"]) in few_shot_queries
    ]
    if overlaps:
        raise ValueError(f"Data leakage detected! Test queries overlap with few-shots: {overlaps}")


def required_stages_for_configs(selected_configs: Sequence[str]) -> Set[str]:
    """Return the set of stage keys required to evaluate `selected_configs`."""
    stages: Set[str] = set()
    for cfg in resolve_config_list(selected_configs):
        stages.update(CONFIGS[cfg]["required_stages"])
    return stages


def run_benchmark(
    *,
    configs: Optional[Sequence[str]] = None,
    dataset_path: Optional[Path] = None,
    size: Optional[int] = 30,
    seed: int = 42,
    categories: Optional[Sequence[str]] = None,
    budget_usd: Optional[float] = None,
    output_path: Optional[Path] = None,
    fresh: bool = False,
) -> Dict[str, Any]:
    """Run benchmark on `configs` over the selected test dataset and save JSON results."""
    selected_configs = resolve_config_list(configs)
    needed_stages = required_stages_for_configs(selected_configs)

    catalog = load_query_catalog()
    target_dataset = (dataset_path or QUERIES).resolve()
    sample_rows = load_dataset_rows(
        dataset_path=target_dataset,
        size=size,
        seed=seed,
        categories=categories,
    )
    assert_no_data_leakage(sample_rows)

    if output_path is None:
        size_label = "all" if size is None else str(size)
        output_path = RESULTS_DIR / f"benchmark_{size_label}_seed{seed}.json"

    effective_budget = (
        budget_usd
        if budget_usd is not None
        else max(0.20, round(len(sample_rows) * 0.0035, 3))
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        dataset_rel = str(target_dataset.relative_to(HERE.parents[2]))
    except ValueError:
        dataset_rel = str(target_dataset)

    state: Optional[Dict[str, Any]] = None
    if output_path.exists() and not fresh:
        loaded = json.loads(output_path.read_text(encoding="utf-8"))
        loaded_queries = loaded.get("queries", [])
        saved_cases = [(q["query"], q["expected"]) for q in loaded_queries]
        current_cases = [(r["query"], r["expected"]) for r in sample_rows]
        if saved_cases == current_cases:
            state = loaded
            state["dataset"] = dataset_rel
            state["selected_configs"] = selected_configs
            print(f"Resuming from existing checkpoint: {output_path}", flush=True)
        else:
            print(
                f"Existing file {output_path} has a different queries or expected outputs; initializing new state.",
                flush=True,
            )

    if state is None:
        state = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "dataset": dataset_rel,
            "sample_size": len(sample_rows),
            "seed": seed if size is not None else None,
            "selected_configs": selected_configs,
            "queries": [
                {
                    "index": idx,
                    "query": row["query"],
                    "language": row["language"],
                    "source": row["source"],
                    "expected": row["expected"],
                    "stages": {},
                }
                for idx, row in enumerate(sample_rows)
            ],
            "summaries": {},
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
                    "latency_seconds": round(res.latency_seconds, 4),
                    "cost_usd": round(res.cost_usd, 6),
                }
                save_state()
            cat = q["stages"]["category"]["category"]
            if run_closed_features and cat is not None and "closed_features" not in q["stages"]:
                fp, fmap = closed_features_payload(q["query"], cat, catalog)
                f_res = jev.call(fp)
                closed_filters = filters_from_answers(f_res.answers, cat, catalog, fmap)
                q["stages"]["closed_features"] = {
                    "filters": closed_filters,
                    "latency_seconds": round(f_res.latency_seconds, 4),
                    "cost_usd": round(f_res.cost_usd, 6),
                }
                save_state()
            print(
                f"  [Jev] {q['index']+1}/{len(queries)} cat={cat} "
                f"t_cat={q['stages']['category']['latency_seconds']:.3f}s "
                f"t_closed={q['stages'].get('closed_features', {}).get('latency_seconds', 0.0):.3f}s | {q['query']}",
                flush=True,
            )

    # 2. Full Extraction: Gemini 3.5 Flash-Lite (Vertex AI)
    if "two_stage_gemini" in needed_stages and any(
        q["stages"]["category"]["category"] is not None and "two_stage_gemini" not in q["stages"]
        for q in queries
    ):
        gemini = VertexGeminiClient()
        w = gemini.warmup(catalog)
        print(f"[two_stage_gemini · Gemini 3.5 Flash-Lite] Warmup completed in {w:.3f}s", flush=True)
        for q in queries:
            cat = q["stages"]["category"]["category"]
            if cat is None or "two_stage_gemini" in q["stages"]:
                continue
            try:
                res = gemini.extract_full(q["query"], cat, catalog)
                q["stages"]["two_stage_gemini"] = {
                    "filters": res.parsed["filters"],
                    "residual": res.parsed["residual"],
                    "latency_seconds": round(res.latency_seconds, 4),
                    "cost_usd": round(res.cost_usd, 6),
                }
            except InvalidModelResponse as error:
                q["stages"]["two_stage_gemini"] = {
                    "status": "invalid_response", "error": str(error),
                    "raw_response": error.raw_response,
                    "latency_seconds": error.latency_seconds, "cost_usd": error.cost_usd,
                }
            save_state()
            print(
                f"  [two_stage_gemini] {q['index']+1}/{len(queries)} t={res.latency_seconds:.3f}s | {q['query']}",
                flush=True,
            )

    # 3. Full & Split Open Extraction: Qwen 3.8 27B (Cerebras, thinking=none)
    run_two_stage_qwen = "two_stage_qwen" in needed_stages
    run_three_stage_qwen = "three_stage_qwen" in needed_stages
    needs_qwen = (run_two_stage_qwen or run_three_stage_qwen) and any(
        q["stages"]["category"]["category"] is not None
        and (
            (run_two_stage_qwen and "two_stage_qwen" not in q["stages"])
            or (run_three_stage_qwen and "three_stage_qwen" not in q["stages"])
        )
        for q in queries
    )
    if needs_qwen:
        qwen = CerebrasClient(model=QWEN_MODEL, reasoning_effort="none")
        w = qwen.warmup_full(catalog)
        print(f"[Qwen 3.8 27B · Cerebras] Warmup completed in {w:.3f}s", flush=True)
        for q in queries:
            cat = q["stages"]["category"]["category"]
            if cat is None:
                continue
            if run_two_stage_qwen and "two_stage_qwen" not in q["stages"]:
                try:
                    res_full = qwen.extract_full(q["query"], cat, catalog)
                    q["stages"]["two_stage_qwen"] = {
                        "filters": res_full.parsed["filters"],
                        "residual": res_full.parsed["residual"],
                        "latency_seconds": round(res_full.latency_seconds, 4),
                        "cost_usd": round(res_full.cost_usd, 6),
                    }
                except InvalidModelResponse as error:
                    q["stages"]["two_stage_qwen"] = {
                        "status": "invalid_response", "error": str(error),
                        "raw_response": error.raw_response,
                        "latency_seconds": error.latency_seconds, "cost_usd": error.cost_usd,
                    }
                save_state()
            if run_three_stage_qwen and "three_stage_qwen" not in q["stages"]:
                closed_filters = q["stages"]["closed_features"]["filters"]
                try:
                    res_open = qwen.extract_open(q["query"], cat, closed_filters, catalog)
                    q["stages"]["three_stage_qwen"] = {
                        "filters": res_open.parsed["filters"],
                        "residual": res_open.parsed["residual"],
                        "latency_seconds": round(res_open.latency_seconds, 4),
                        "cost_usd": round(res_open.cost_usd, 6),
                    }
                except InvalidModelResponse as error:
                    q["stages"]["three_stage_qwen"] = {
                        "status": "invalid_response", "error": str(error),
                        "raw_response": error.raw_response,
                        "latency_seconds": error.latency_seconds, "cost_usd": error.cost_usd,
                    }
                save_state()
            msg_parts = [f"  [Qwen 3.8 27B] {q['index']+1}/{len(queries)}"]
            if run_two_stage_qwen:
                msg_parts.append(f"two_stage={q['stages']['two_stage_qwen']['latency_seconds']:.3f}s")
            if run_three_stage_qwen:
                msg_parts.append(f"three_stage={q['stages']['three_stage_qwen']['latency_seconds']:.3f}s")
            msg_parts.append(f"| {q['query']}")
            print(" ".join(msg_parts), flush=True)

    # 4. Full & Split Open Extraction: GPT-OSS-120B (Cerebras, thinking=low)
    run_two_stage_gpt = "two_stage_gpt_oss" in needed_stages
    run_three_stage_gpt = "three_stage_gpt_oss" in needed_stages
    needs_gpt = (run_two_stage_gpt or run_three_stage_gpt) and any(
        q["stages"]["category"]["category"] is not None
        and (
            (run_two_stage_gpt and "two_stage_gpt_oss" not in q["stages"])
            or (run_three_stage_gpt and "three_stage_gpt_oss" not in q["stages"])
        )
        for q in queries
    )
    if needs_gpt:
        gpt = CerebrasClient(model=GPT_OSS_MODEL, reasoning_effort="low")
        w = gpt.warmup_full(catalog)
        print(f"[GPT-OSS-120B · Cerebras] Warmup completed in {w:.3f}s", flush=True)
        for q in queries:
            cat = q["stages"]["category"]["category"]
            if cat is None:
                continue
            if run_two_stage_gpt and "two_stage_gpt_oss" not in q["stages"]:
                try:
                    res_full = gpt.extract_full(q["query"], cat, catalog)
                    q["stages"]["two_stage_gpt_oss"] = {
                        "filters": res_full.parsed["filters"],
                        "residual": res_full.parsed["residual"],
                        "latency_seconds": round(res_full.latency_seconds, 4),
                        "cost_usd": round(res_full.cost_usd, 6),
                    }
                except InvalidModelResponse as error:
                    q["stages"]["two_stage_gpt_oss"] = {
                        "status": "invalid_response", "error": str(error),
                        "raw_response": error.raw_response,
                        "latency_seconds": error.latency_seconds, "cost_usd": error.cost_usd,
                    }
                save_state()
            if run_three_stage_gpt and "three_stage_gpt_oss" not in q["stages"]:
                closed_filters = q["stages"]["closed_features"]["filters"]
                try:
                    res_open = gpt.extract_open(q["query"], cat, closed_filters, catalog)
                    q["stages"]["three_stage_gpt_oss"] = {
                        "filters": res_open.parsed["filters"],
                        "residual": res_open.parsed["residual"],
                        "latency_seconds": round(res_open.latency_seconds, 4),
                        "cost_usd": round(res_open.cost_usd, 6),
                    }
                except InvalidModelResponse as error:
                    q["stages"]["three_stage_gpt_oss"] = {
                        "status": "invalid_response", "error": str(error),
                        "raw_response": error.raw_response,
                        "latency_seconds": error.latency_seconds, "cost_usd": error.cost_usd,
                    }
                save_state()
            msg_parts = [f"  [GPT-OSS-120B] {q['index']+1}/{len(queries)}"]
            if run_two_stage_gpt:
                msg_parts.append(f"two_stage={q['stages']['two_stage_gpt_oss']['latency_seconds']:.3f}s")
            if run_three_stage_gpt:
                msg_parts.append(f"three_stage={q['stages']['three_stage_gpt_oss']['latency_seconds']:.3f}s")
            msg_parts.append(f"| {q['query']}")
            print(" ".join(msg_parts), flush=True)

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
                        **result.parsed, "latency_seconds": round(result.latency_seconds, 4),
                        "cost_usd": round(result.cost_usd, 6),
                    }
                except InvalidModelResponse as error:
                    q["stages"][name] = {
                        "status": "invalid_response", "error": str(error),
                        "raw_response": error.raw_response,
                        "latency_seconds": error.latency_seconds, "cost_usd": error.cost_usd,
                    }
                save_state()

    # 5. Assemble end-to-end predictions and evaluate selected configurations
    clean_summaries: Dict[str, Any] = {}
    for raw_k, val in state.get("summaries", {}).items():
        try:
            clean_summaries[resolve_config_name(raw_k)] = val
        except ValueError:
            pass

    for canon in selected_configs:
        cases: List[Dict[str, Any]] = []
        for q in queries:
            failed = [q["stages"][key] for key in CONFIGS[canon]["required_stages"]
                      if q["stages"].get(key, {}).get("status") == "invalid_response"]
            if failed:
                stages = [q["stages"][key] for key in CONFIGS[canon]["required_stages"]
                          if key in q["stages"]]
                assembled = {
                    "predicted": {"category": "__invalid_response__", "filters": [], "residual": []},
                    "step1_latency_seconds": 0.0, "step2_1_latency_seconds": 0.0,
                    "step2_llm_latency_seconds": 0.0,
                    "total_latency_seconds": sum(stage["latency_seconds"] for stage in stages),
                    "total_cost_usd": sum(stage["cost_usd"] for stage in stages),
                }
            else:
                assembled = assemble_stage_prediction(q["stages"], canon)
            cases.append(
                {
                    "admissible": not failed,
                    "query": q["query"],
                    "expected": q["expected"],
                    "predicted": assembled["predicted"],
                    "step1_latency_seconds": assembled["step1_latency_seconds"],
                    "step2_1_latency_seconds": assembled["step2_1_latency_seconds"],
                    "step2_llm_latency_seconds": assembled["step2_llm_latency_seconds"],
                    "total_latency_seconds": assembled["total_latency_seconds"],
                    "total_cost_usd": assembled["total_cost_usd"],
                }
            )
        clean_summaries[canon] = evaluate_predictions(cases)
        valid_count = sum(case["admissible"] for case in cases)
        clean_summaries[canon]["admissibility"] = {
            "valid": valid_count, "invalid": len(cases) - valid_count,
            "valid_pct": round(100 * valid_count / len(cases), 1) if cases else 0.0,
        }

    state["summaries"] = clean_summaries
    save_state()
    return state
