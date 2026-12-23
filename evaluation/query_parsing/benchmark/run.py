"""Evaluate Jev classification followed by Qwen extraction on the fixed sample."""
from datetime import datetime, timezone
import json
from pathlib import Path

from ..clients.metrics import stage_metrics
from ..clients.jev import JevClient, category_payload
from ..clients.llm import CerebrasClient, InvalidModelResponse
from ..core.catalog import load_query_catalog
from .dataset import load_dataset_rows

RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"


def run_benchmark(*, dataset=None, output_path=None, budget_usd=None, fresh=False):
    sample_rows = load_dataset_rows(dataset)
    dataset_name = dataset or "all"
    if output_path is None:
        output_path = RESULTS_DIR / f"benchmark_{dataset_name}.json"
    if budget_usd is None:
        budget_usd = max(0.20, round(len(sample_rows) * 0.0035, 3))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    state = {
        "schema_version": 2,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": dataset_name,
        "sample_size": len(sample_rows),
        "selected_configs": ["two_stage_loose_qwen"],
        "queries": [dict(index=i, **row, stages={}) for i, row in enumerate(sample_rows)],
    }
    if output_path.exists() and not fresh:
        saved = json.loads(output_path.read_text(encoding="utf-8"))
        keys = ("schema_version", "dataset", "sample_size", "selected_configs")
        if (any(saved.get(key) != state[key] for key in keys)
                or len(saved["queries"]) != len(sample_rows)
                or any(any(old.get(k) != value for k, value in row.items())
                       for old, row in zip(saved["queries"], sample_rows))):
            raise ValueError("Checkpoint does not match the evaluation dataset. Use --fresh to start over.")
        state["timestamp_utc"] = saved["timestamp_utc"]
        for row, old in zip(state["queries"], saved["queries"]):
            row["stages"] = old["stages"]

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
                **stage_metrics(result),
            }
            save_state()
            print(f"Jev {row['index'] + 1}/{len(queries)}", flush=True)

    pending = [row for row in queries if row["stages"]["category"]["category"] is not None
               and "two_stage_loose_qwen" not in row["stages"]]
    if pending:
        catalog = load_query_catalog()
        qwen = CerebrasClient()
        qwen.warmup_full(catalog)
        for row in pending:
            category = row["stages"]["category"]["category"]
            try:
                result = qwen.extract_full(row["query"], category, catalog)
                row["stages"]["two_stage_loose_qwen"] = {
                    "filters": result.parsed["filters"],
                    "residual": result.parsed["residual"],
                    **stage_metrics(result),
                }
            except InvalidModelResponse as error:
                row["stages"]["two_stage_loose_qwen"] = {
                    "status": "invalid_response", "error": str(error),
                    "raw_response": error.raw_response,
                    **stage_metrics(error),
                }
            save_state()
            print(f"Qwen {row['index'] + 1}/{len(queries)}", flush=True)

    save_state()
    return state
