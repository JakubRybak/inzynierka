"""Evaluate Jev classification followed by Qwen extraction on the fixed sample."""
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, Sequence

from ..clients.jev import JevClient, category_payload, normalize_query
from ..clients.llm import CerebrasClient, InvalidModelResponse
from ..core.catalog import load_query_catalog
from ..core.few_shots import CATEGORY_FEW_SHOTS, PER_CATEGORY_FEW_SHOTS
from .dataset import load_dataset_rows
from .evaluate import evaluate_predictions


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


def score_case(row):
    stages = row["stages"]
    category = stages["category"]
    label = category["category"]
    extraction = stages["two_stage_qwen"] if label is not None else {}
    invalid = extraction.get("status") == "invalid_response"
    t1 = category["latency_seconds"]
    t2 = extraction.get("latency_seconds", 0.0)
    cost = category["cost_usd"] + extraction.get("cost_usd", 0.0)
    return {
        "query": row["query"],
        "expected": row["expected"],
        "admissible": not invalid,
        "predicted": {
            "category": "__invalid_response__" if invalid else label,
            "filters": extraction.get("filters", []),
            "residual": extraction.get("residual", []),
        },
        "step1_latency_seconds": 0.0 if invalid else t1,
        "step2_1_latency_seconds": 0.0,
        "step2_llm_latency_seconds": 0.0 if invalid else t2,
        "total_latency_seconds": t1 + t2 if invalid else round(t1 + t2, 4),
        "total_cost_usd": cost if invalid else round(cost, 6),
    }


def run_benchmark(*, dataset_path: Path, output_path: Path, budget_usd: float, fresh: bool = False):
    sample_rows = load_dataset_rows(dataset_path)
    assert_no_data_leakage(sample_rows)
    target_dataset = dataset_path.resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        dataset_rel = str(target_dataset.relative_to(Path(__file__).resolve().parents[3]))
    except ValueError:
        dataset_rel = str(target_dataset)

    if output_path.exists() and not fresh:
        state = json.loads(output_path.read_text(encoding="utf-8"))
        saved = [(r["query"], r["expected"]) for r in state["queries"]]
        current = [(r["query"], r["expected"]) for r in sample_rows]
        if saved != current or state["selected_configs"] != ["two_stage_qwen"]:
            raise ValueError("Checkpoint does not match the two_stage_qwen evaluation sample. Use --fresh to start over.")
        state["dataset"] = dataset_rel
    else:
        state = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "dataset": dataset_rel,
            "sample_size": len(sample_rows),
            "seed": None,
            "selected_configs": ["two_stage_qwen"],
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

    def save_state():
        temporary = output_path.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(output_path)

    queries = state["queries"]
    pending = [row for row in queries if "category" not in row["stages"]]
    if pending:
        jev = JevClient(budget_usd=budget_usd)
        jev.warmup()
        for row in pending:
            result = jev.call(category_payload(row["query"]))
            choice = result.answers["category"]["choice"]
            row["stages"]["category"] = {
                "category": None if choice == "outside" else choice,
                "latency_seconds": round(result.latency_seconds, 4),
                "cost_usd": round(result.cost_usd, 6),
            }
            save_state()
            print(f"Jev {row['index'] + 1}/{len(queries)}", flush=True)

    pending = [row for row in queries if row["stages"]["category"]["category"] is not None
               and "two_stage_qwen" not in row["stages"]]
    if pending:
        catalog = load_query_catalog()
        qwen = CerebrasClient()
        qwen.warmup_full(catalog)
        for row in pending:
            category = row["stages"]["category"]["category"]
            try:
                result = qwen.extract_full(row["query"], category, catalog)
                row["stages"]["two_stage_qwen"] = {
                    "filters": result.parsed["filters"],
                    "residual": result.parsed["residual"],
                    "latency_seconds": round(result.latency_seconds, 4),
                    "cost_usd": round(result.cost_usd, 6),
                }
            except InvalidModelResponse as error:
                row["stages"]["two_stage_qwen"] = {
                    "status": "invalid_response", "error": str(error),
                    "raw_response": error.raw_response,
                    "latency_seconds": error.latency_seconds, "cost_usd": error.cost_usd,
                }
            save_state()
            print(f"Qwen {row['index'] + 1}/{len(queries)}", flush=True)

    cases = [score_case(row) for row in queries]
    summary = evaluate_predictions(cases)
    valid = sum(case["admissible"] for case in cases)
    summary["admissibility"] = {
        "valid": valid, "invalid": len(cases) - valid,
        "valid_pct": round(100 * valid / len(cases), 1),
    }
    state["summaries"] = {"two_stage_qwen": summary}
    save_state()
    return state
