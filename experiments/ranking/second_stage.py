"""Variants of the second stage on the dev queries of the benchmark: what Jev sees, how many products it regrades,
Claude Haiku instead of Jev.

    python experiments/ranking/second_stage.py run [--execute]
    python experiments/ranking/second_stage.py judge [--execute]   # grades of the products new in a top 10
    python experiments/ranking/second_stage.py report              # second_stage_report.md
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import sys
import time

import numpy as np
import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "evaluation" / "ranking"))
import run
import common
import jev_reranker
import parser_adapter
import vertex
from cache import CachedEmbedder
from engine import load_engine
from judge import judge, load_grades
from metrics import K, bootstrap, metrics

RUNS = HERE / "data" / "second_stage_runs.jsonl"
REPORT = HERE / "second_stage_report.md"
VARIANTS = {  # name -> (model, what it sees of a product, products regraded)
    "Jev, 30, text and photo": ("jev", "both", 30), "Jev, 10, text and photo": ("jev", "both", 10),
    "Jev, 30, text": ("jev", "text", 30), "Jev, 10, text": ("jev", "text", 10),
    "Jev, 30, photo": ("jev", "photo", 30), "Jev, 10, photo": ("jev", "photo", 10),
    "Claude Haiku, 30, text and photo": ("haiku", "both", 30),
    "Claude Haiku, 10, text and photo": ("haiku", "both", 10)}
SEARCH = "Jev, 30, text and photo"
USD_PER_PRODUCT = dict(both=0.000035, text=0.000013, photo=0.00003, haiku=0.00005)  # measured on these queries
HAIKU = "anthropic/claude-haiku-5.5"
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
PHOTO_INSTRUCTIONS = jev_reranker.INSTRUCTIONS + (
    " There is no product text: judge from the product's photo only. Judge visible colour, shade, pattern, silhouette "
    "and decoration; a material only as far as the photo shows it. Focus on the garment being sold, not the model, "
    "other clothing, accessories or background. A detail hidden from this view is unknown, not absent.")
HAIKU_PROMPT = (jev_reranker.INSTRUCTIONS.replace("one product of PRODUCTS", "each product of PRODUCTS")
                .replace(" Grade the product {label}.", "") + jev_reranker.VISION_INSTRUCTIONS
                + "\n\nGrades:\n" + "\n".join(f"{g}: {t}" for g, t in sorted(jev_reranker.CRITERIA.items(),
                                                                             reverse=True))
                + "\n\nGive a grade to every product label.\n\nQUERY: {query}\nCATEGORY: {category}\nPRODUCTS:")


def shuffled_labels(query, category, top):
    order = list(top)
    random.Random(f"{category}|{query}").shuffle(order)
    return {f"P{i + 1:02d}": pid for i, pid in enumerate(order)}


class JevPhoto(jev_reranker.JevReranker):
    """Jev from the main photo alone."""

    def __call__(self, query, category, products, scores):
        top = [p["product_id"] for p in products]
        labels = shuffled_labels(query, category, top)
        by_id = {p["product_id"]: p for p in products}
        photos = {pid: jev_reranker.product_photo(by_id[pid], self.image_dir, self.photo_cache) for pid in top}
        body = {"model": jev_reranker.MODEL,
                "state": {"QUERY": query, "CATEGORY": category,
                          "PRODUCTS": {label: dict(photo=photos[pid]) for label, pid in labels.items()}},
                "questions": {label: {"type": "choice", "instructions": PHOTO_INSTRUCTIONS.format(label=label),
                                      "criteria": jev_reranker.CRITERIA} for label in labels}}
        response = requests.post(jev_reranker.ENDPOINT, files=jev_reranker.request_parts(body),
                                 headers={"Authorization": f"Bearer {jev_reranker.api_key()}",
                                          "TypeSafe-Danger-Zone-Images": "true"},
                                 timeout=(3.05, self.timeout), allow_redirects=False)
        if not response.ok:
            raise RuntimeError(f"Jev HTTP {response.status_code}")
        data = response.json()
        answers = {labels[label]: answer for label, answer in data["answers"].items()}
        return (jev_reranker.rerank(dict(top=top, score=scores), answers, depth=len(top)), {},
                dict(status="applied", cost_usd=jev_reranker.cost_usd(data.get("usage") or {})))


class Haiku:
    """Claude Haiku 5.5 in Jev's place: one request with every product's text and photo, a grade 0-3 for each."""

    def __init__(self, timeout=30.0):
        self.timeout, self.key = timeout, jev_reranker.api_key("OPENROUTER_API_KEY")

    def __call__(self, query, category, products, scores):
        top = [p["product_id"] for p in products]
        labels = shuffled_labels(query, category, top)
        by_id = {p["product_id"]: p for p in products}
        content = [{"type": "text", "text": HAIKU_PROMPT.format(query=query, category=category)}]
        for label, pid in labels.items():
            content.append({"type": "text", "text": f"{label}: {jev_reranker.product_text(by_id[pid])}"})
            content.append(jev_reranker.product_photo(by_id[pid], common.DATASET, jev_reranker.PHOTO_CACHE))
        schema = {"type": "object", "properties": {k: {"type": "integer", "enum": [0, 1, 2, 3]} for k in labels},
                  "required": list(labels), "additionalProperties": False}
        body = {"model": HAIKU, "messages": [{"role": "user", "content": content}], "max_tokens": 600,
                "reasoning": {"enabled": False},
                "response_format": {"type": "json_schema", "json_schema": {"name": "grades", "strict": True,
                                                                           "schema": schema}}}
        response = requests.post(ENDPOINT, headers={"Authorization": f"Bearer {self.key}"}, json=body,
                                 timeout=(3.05, self.timeout))
        if not response.ok:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
        data = response.json()
        grades = json.loads(data["choices"][0]["message"]["content"])
        answers = {labels[k]: {"choice": str(g)} for k, g in grades.items()}
        return (jev_reranker.rerank(dict(top=top, score=scores), answers, depth=len(top)), {},
                dict(status="applied", cost_usd=data["usage"]["cost"]))


def queries():
    return [q for q in run.queries("dev") if q["set"] == "benchmark"]


def done():
    """{variant: {query id: run}} without the failed runs."""
    out = {}
    for r in vertex.read_log(RUNS):
        if "error" not in r:
            out.setdefault(r["variant"], {})[r["id"]] = r
    return out


def run_variants(execute, workers):
    have = done()
    size = {i: r["n"] for (s, i, ranking), r in run.latest_runs().items() if s == "benchmark" and ranking == "hybrid"}
    todo = [(q, [v for v in VARIANTS if q["id"] not in have.get(v, {})]) for q in queries()]
    todo = [(q, names) for q, names in todo if names]
    cost = sum(min(VARIANTS[v][2], size[q["id"]]) * USD_PER_PRODUCT["haiku" if VARIANTS[v][0] == "haiku"
                                                                    else VARIANTS[v][1]]
               for q, names in todo for v in names)
    print(f"{len(todo)} queries with {sum(len(n) for _, n in todo)} second-stage calls, estimate ${cost:.2f}")
    if not (execute and todo):
        return
    _, meta = common.load_index()
    engine = load_engine(parser_adapter.Parser("reviewed parses", None),
                         CachedEmbedder(common.QueryEmbedder(meta["model"], meta["dim"]), run.EMBEDDINGS))
    settings = dict(timeout=15.0, image_dir=common.DATASET, photo_cache=jev_reranker.PHOTO_CACHE)
    second = dict(both=jev_reranker.JevReranker(**settings), text=jev_reranker.JevReranker(timeout=15.0),
                  photo=JevPhoto(**settings), haiku=Haiku())
    RUNS.parent.mkdir(exist_ok=True)

    def one(item):
        q, names = item
        out = engine.search(q["query"], "hybrid", manual=q["parse"])
        ids, score = [r["id"] for r in out["results"]], np.array([r["score"] for r in out["results"]])
        products = [engine.products[engine.position[i]] for i in ids[:jev_reranker.DEPTH]]
        for name in names:
            model, sees, depth = VARIANTS[name]
            row = dict(id=q["id"], variant=name, first=ids[:K])
            start = time.perf_counter()
            try:
                head, _, info = second["haiku" if model == "haiku" else sees](
                    q["query"], q["parse"]["category"], products[:depth], score[:depth])
                row.update(top=(head + ids[depth:])[:K], cost_usd=info["cost_usd"])
            except Exception as e:
                row.update(top=ids[:K], error=f"{type(e).__name__}: {str(e)[:200]}")
            row["ms"] = round((time.perf_counter() - start) * 1000, 1)
            run.append(RUNS, row)

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, todo))
    rows = vertex.read_log(RUNS)
    print(f"-> {RUNS}; errors {sum('error' in r for r in rows)}, cost ${sum(r.get('cost_usd') or 0 for r in rows):.3f}")


def grade(execute, budget_usd):
    shown = {}
    for by in done().values():
        for i, r in by.items():
            shown.setdefault(i, set()).update(r["top"] + r["first"])
    judge([dict(id=q["id"], query=q["query"], category=q["category"], product_ids=sorted(shown[q["id"]], key=int))
           for q in queries() if q["id"] in shown], execute, budget_usd)


def interval(values, sign=""):
    mean, lo, hi = bootstrap(values)
    return f"{mean:{sign}.3f} [{lo:{sign}.3f}, {hi:{sign}.3f}]"


def report():
    grades, rows = load_grades(), done()
    ids = sorted(set.intersection(*(set(rows.get(v, {})) for v in VARIANTS)))
    first = {i: rows[SEARCH][i]["first"] for i in ids}
    again = {i: run.latest_runs()["benchmark", i, "hybrid_jev_vision"]["top"] for i in ids}
    tops = {"hybrid, no second stage": first} | {v: {i: rows[v][i]["top"] for i in ids} for v in VARIANTS}
    scores = {name: {i: metrics(top[i], grades.get(i, {})) for i in ids} for name, top in tops.items()}
    second = {i: metrics(again[i], grades.get(i, {})) for i in ids}
    ungraded = sum(p not in grades.get(i, {}) for top in [*tops.values(), again] for i in ids for p in top[i])
    lines = ["# Variants of the second stage", "",
             f"The second stage regrades the first products of `hybrid` with Jev 1.14. Compared on the {len(ids)} dev "
             "queries of the benchmark: 30 or 10 products, the text and the photo or one of them, and Claude Haiku 5.5 "
             "instead of Jev. nDCG@10 over the judge's grades with 95% bootstrap intervals, differences paired by "
             "query; errors@10: share of the first 10 products with grade 0. "
             f"{'Every shown product has a grade' if not ungraded else f'{ungraded} shown products have no grade'} "
             "and no call failed. Time: the call of the second stage with 4 queries at a time; cost: per search. Jev "
             "was called at TypeSafe, Claude Haiku through OpenRouter.", "",
             f"| variant | nDCG@10 | vs hybrid | vs {SEARCH} | P@1 | errors@10 | time p50 / p95 ms | cost |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, m in scores.items():
        known = [i for i in ids if m[i]["ndcg"] is not None]
        cells = ["" if base == name else interval([m[i]["ndcg"] - scores[base][i]["ndcg"] for i in known], "+")
                 for base in ("hybrid, no second stage", SEARCH)]
        p1 = np.mean([m[i]["p1"] for i in ids if m[i]["p1"] is not None])
        ms = [rows[name][i]["ms"] for i in ids] if name in rows else []
        cost = f"${np.mean([rows[name][i]['cost_usd'] or 0 for i in ids]):.5f}" if ms else ""
        lines.append(f"| {name} | {interval([m[i]['ndcg'] for i in known])} | {cells[0]} | {cells[1]} | {p1:.3f} | "
                     f"{np.mean([m[i]['err10'] for i in ids]):.3f} | "
                     + (f"{np.percentile(ms, 50):.0f} / {np.percentile(ms, 95):.0f}" if ms else "") + f" | {cost} |")
    known = [i for i in ids if second[i]["ndcg"] is not None]
    d = [second[i]["ndcg"] - scores[SEARCH][i]["ndcg"] for i in known]
    text = [scores["Jev, 30, text"][i]["ndcg"] - scores[SEARCH][i]["ndcg"] for i in known]
    lines += ["", f"The search uses Jev with 30 products, their text and photo. Without the photo nDCG@10 changes by "
              f"{interval(text, '+')}. The evaluation's run of the same variant gave "
              f"{np.mean([second[i]['ndcg'] for i in known]):.3f}, a difference of {interval(d, '+')}."]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"-> {REPORT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["run", "judge", "report"])
    ap.add_argument("--execute", action="store_true", help="make the paid calls")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--budget-usd", type=float, default=0.5, help="judge: at most this much on top of earlier runs")
    a = ap.parse_args()
    if a.step == "run":
        run_variants(a.execute, a.workers)
    elif a.step == "judge":
        grade(a.execute, a.budget_usd)
    else:
        report()
