"""The judge of single parts of a query: Claude Haiku, outside the Gemini family that gave the colours, details and
concept scores the ranking uses. It never sees the ranking."""
from datetime import datetime, timezone
import json

import requests

import run
import jev_reranker
import vertex

ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "anthropic/claude-haiku-5.5"
MODEL_NAME = "Claude Haiku 5.5"
RANKINGS = ("combined", "hybrid", "hybrid_jev_vision")


def queries(term):
    """The test queries hybrid gives a term of this kind, or the negation queries, with the first products of every
    compared ranking in tops."""
    runs, out = run.latest_runs(), []
    for q in run.queries("dev" if term == "negation" else "test"):
        rows = [runs.get((q["set"], q["id"], r), {"error": "not run"}) for r in RANKINGS]
        asks = q["set"] == "negation" if term == "negation" else \
            q["set"] in ("benchmark", "catalogue") and term in rows[1].get("terms", [])
        if asks and not any("error" in r for r in rows):
            out.append(dict(q, tops={name: r["top"] for name, r in zip(RANKINGS, rows)}))
    return out


def photo(p):
    return jev_reranker.product_photo(p, run.common.DATASET, jev_reranker.PHOTO_CACHE)


def request(content, name, properties, **settings):
    """A request answered with JSON of these properties."""
    schema = {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
    return {"model": MODEL, "messages": [{"role": "user", "content": content}], "reasoning": {"enabled": False},
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": name, "strict": True, "schema": schema}}, **settings}


def ask(tasks, body, version, read, log, usd_per_call, execute, budget_usd, workers):
    """Sends body(task) for every task and logs the task with read(task, answer). budget_usd: at most this much on top
    of earlier runs."""
    print(f"{len(tasks)} calls to {MODEL}, estimate ${len(tasks) * usd_per_call:.2f}")
    if not (execute and tasks):
        return
    headers = {"Authorization": f"Bearer {jev_reranker.api_key('OPENROUTER_API_KEY')}"}

    def work(task, session):
        response = session.post(ENDPOINT, headers=headers, json=body(task), timeout=60)
        if not response.ok:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
        data = response.json()
        answer = json.loads(data["choices"][0]["message"]["content"])
        return dict(task, model=MODEL, prompt_version=version(task), cost_usd=data["usage"]["cost"],
                    judged_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), **read(task, answer))

    spent = vertex.spent_in(log)
    vertex.run(tasks, [usd_per_call] * len(tasks), work, log, spent + budget_usd, spent, workers, requests.Session())
