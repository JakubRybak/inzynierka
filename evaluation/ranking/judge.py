"""Relevance grades 0-3 of (query, product) pairs from Gemini, which never sees the rankings."""
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "ranking"))
import common
import vertex

SYSTEM = (HERE / "judge_system.txt").read_text(encoding="utf-8")
JUDGMENTS = HERE / "data" / "judgments.jsonl"
SETTINGS = dict(model=vertex.MODEL, thinking="MEDIUM", pose="id_gridfs_1", temperature=0)
VERSION = hashlib.sha256((json.dumps(SETTINGS, sort_keys=True) + SYSTEM).encode()).hexdigest()[:12]
MAX_OUTPUT = 8192
THINKING_TOKENS = 2000  # for the cost estimate


def load_grades():
    """{query id: {product id: grade}} of the current judge."""
    grades = {}
    for r in vertex.read_log(JUDGMENTS):
        if r.get("prompt_version") == VERSION and "grades" in r:
            grades.setdefault(r["id"], {}).update(r["grades"])
    return grades


def labels(query_id, product_ids):
    """{label: product id} in a random order, so that the place in the prompt says nothing about the rankings."""
    order = list(product_ids)
    random.Random(query_id).shuffle(order)
    return {f"P{i + 1:02d}": pid for i, pid in enumerate(order)}


def product_text(label, p):
    return f"{label}: {p['name']} | {p['brand']} | {p['description']} | Composition: {p['composition']}"


def body(task, products):
    parts = [{"text": f"Query: {task['query']}\nCategory of the results: {task['category']}\n\nProducts:"}]
    for label, pid in task["labels"].items():
        p = products[pid]
        photo = next(path for path in p["images"] if Path(path).stem.endswith(SETTINGS["pose"]))
        data = base64.b64encode((common.DATASET / photo).read_bytes()).decode()
        parts += [{"text": product_text(label, p)}, {"inlineData": {"mimeType": "image/png", "data": data}}]
    names = list(task["labels"])
    return {"systemInstruction": {"parts": [{"text": SYSTEM}]}, "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": SETTINGS["temperature"], "maxOutputTokens": MAX_OUTPUT,
                "mediaResolution": "MEDIA_RESOLUTION_MEDIUM", "responseMimeType": "application/json",
                "responseSchema": {"type": "OBJECT", "required": names, "propertyOrdering": names,
                                   "properties": {k: {"type": "INTEGER", "minimum": 0, "maximum": 3} for k in names}},
                "thinkingConfig": {"thinkingLevel": SETTINGS["thinking"]}}}


def estimated_cost(task, products):
    chars = len(SYSTEM) + 200 + sum(len(product_text(k, products[p])) for k, p in task["labels"].items())
    return vertex.estimate(chars, 8 * len(task["labels"]) + THINKING_TOKENS, images=len(task["labels"]))


def parse(response, task):
    grades = json.loads(vertex.response_text(response))
    if set(grades) != set(task["labels"]) or not all(isinstance(g, int) and 0 <= g <= 3 for g in grades.values()):
        raise ValueError(f"invalid grades: {grades}")
    return {task["labels"][k]: g for k, g in grades.items()}


def judge(pool, execute, budget_usd, workers=4):
    """Grades the products of the pool that have no grade yet. pool: [{id, query, category, product_ids}];
    budget_usd: at most this much on top of earlier runs."""
    products = {p["product_id"]: p for p in common.load_index()[0]}
    done = load_grades()
    tasks = []
    for q in pool:
        missing = [pid for pid in q["product_ids"] if pid not in done.get(q["id"], {})]
        if missing:
            tasks.append(dict(id=q["id"], query=q["query"], category=q["category"], labels=labels(q["id"], missing)))
    costs = [estimated_cost(t, products) for t in tasks]
    spent = vertex.spent_in(JUDGMENTS)
    print(f"{len(tasks)} calls for {sum(len(t['labels']) for t in tasks)} (query, product) pairs; "
          f"estimate up to ${sum(costs):.2f}; spent so far ${spent:.2f}")
    if not (execute and tasks):
        return

    def work(task, client):
        response = client(body(task, products))
        return dict(id=task["id"], query=task["query"], model=vertex.MODEL, prompt_version=VERSION,
                    labels=task["labels"], usage=response.get("usageMetadata", {}),
                    judged_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), grades=parse(response, task))

    vertex.run(tasks, costs, work, JUDGMENTS, spent + budget_usd, spent, workers)
