"""
Variants of the second stage on the dev queries of the benchmark: Jev with the text and the photo, the text only or
the photo only, regrading the first 30 or only the first 10 of hybrid, and Claude Haiku 5.5 in Jev's place with the same instructions, grades
and first-stage weight. The page's choice (Jev with the photo, first 30) is run again with them, so that every variant
meets the same queries under the same conditions.

    python experiments/ranking/second_stage.py run [--limit N]             # plan and cost estimate, no API calls
    python experiments/ranking/second_stage.py run [--limit N] --execute   # paid calls (OpenRouter)
    python experiments/ranking/second_stage.py judge [--execute]           # grades of new top-10 products (Gemini)
    python experiments/ranking/second_stage.py report                      # data/second_stage_report.md

For each query, hybrid runs once with the reviewed parse (as final.py) and every variant regrades its first products,
one variant after another, timed from the call to the order (photos come from the cache of the page). A failed call
leaves the first-stage order, as the page does, and counts as a fallback. Rows go to data/second_stage_runs.jsonl; a
rerun runs only what is missing. The top 10 of the variants are graded by the judge of judge.py (only the products
not graded yet), then the report gives nDCG@10, P@1, errors@10, the time and the cost of each variant.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import random
import sys
import time

import numpy as np
import requests

import evaluate as ev
import jev_reranker

sys.path.insert(0, str(ev.HERE.parents[1] / "evaluation" / "ranking"))
import final  # noqa: E402

RUNS = ev.DATA / "second_stage_runs.jsonl"
POOL = ev.DATA / "second_stage_pool.jsonl"
REPORT = ev.HERE / "results" / "second_stage_report.md"
VARIANTS = {  # name -> (model, what it sees of a product, products regraded)
    "jev_vision_30": ("jev", "text and photo", 30), "jev_vision_10": ("jev", "text and photo", 10),
    "jev_text_30": ("jev", "text", 30), "jev_text_10": ("jev", "text", 10),
    "jev_photo_30": ("jev", "photo", 30), "jev_photo_10": ("jev", "photo", 10),
    "haiku_vision_30": ("haiku", "text and photo", 30), "haiku_vision_10": ("haiku", "text and photo", 10)}
PAGE = "jev_vision_30"
HAIKU = "anthropic/claude-haiku-5.5"
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
# per product regraded, for the estimate: Jev with the text and the photo as measured on dev (the same for the text or
# the photo alone, whose price is not known), Haiku from its price (0.10 / 0.50 USD per million tokens) and about 450 tokens a product with its photo
USD_PER_PRODUCT = {"jev": 0.000035, "haiku": 0.00005}
PHOTO_INSTRUCTIONS = jev_reranker.INSTRUCTIONS + (
    " There is no product text: judge from the product's photo only. Judge visible colour, shade, pattern, silhouette "
    "and decoration; a material only as far as the photo shows it. Focus on the garment being sold, not the model, "
    "other clothing, accessories or background. A detail hidden from this view is unknown, not absent.")
HAIKU_PROMPT = (jev_reranker.INSTRUCTIONS.replace("one product of PRODUCTS", "each product of PRODUCTS")
                .replace(" Grade the product {label}.", "") + jev_reranker.VISION_INSTRUCTIONS
                + "\n\nGrades:\n" + "\n".join(f"{g}: {t}" for g, t in sorted(jev_reranker.CRITERIA.items(),
                                                                             reverse=True))
                + "\n\nGive a grade to every product label.\n\nQUERY: {query}\nCATEGORY: {category}\nPRODUCTS:")


class Haiku:
    """Claude Haiku 5.5 in Jev's place: one request with every product's text and photo under shuffled labels, a grade
    0-3 for each as JSON, the same blend with the first stage."""

    def __init__(self, image_dir, timeout=30.0):
        self.image_dir, self.timeout = image_dir, timeout
        self.key, self.session = jev_reranker.api_key(), requests.Session()

    def __call__(self, query, category, products, scores):
        top = [p["product_id"] for p in products]
        if len(top) < 2:
            return top, {}, dict(status="skipped", count=0, cost_usd=0.0)
        shuffled = list(top)
        random.Random(f"{category}|{query}").shuffle(shuffled)
        labels = {f"P{i + 1:02d}": pid for i, pid in enumerate(shuffled)}
        by_id = {p["product_id"]: p for p in products}
        content = [{"type": "text", "text": HAIKU_PROMPT.format(query=query, category=category)}]
        for label, pid in labels.items():
            content.append({"type": "text", "text": f"{label}: {jev_reranker.product_text(by_id[pid])}"})
            photo = jev_reranker.product_photo(by_id[pid], self.image_dir, jev_reranker.PHOTO_CACHE)
            if photo:
                content.append(photo)
        schema = {"type": "object", "properties": {k: {"type": "integer", "enum": [0, 1, 2, 3]} for k in labels},
                  "required": list(labels), "additionalProperties": False}
        body = {"model": HAIKU, "messages": [{"role": "user", "content": content}], "max_tokens": 600,
                "reasoning": {"enabled": False},
                "response_format": {"type": "json_schema", "json_schema": {"name": "grades", "strict": True,
                                                                           "schema": schema}}}
        response = self.session.post(ENDPOINT, headers={"Authorization": f"Bearer {self.key}"}, json=body,
                                     timeout=(3.05, self.timeout))
        if not response.ok:
            raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
        data = response.json()
        grades = json.loads(data["choices"][0]["message"]["content"])
        if set(grades) != set(labels):
            raise ValueError("the grades do not cover every product")
        answers = {labels[k]: {"choice": str(g)} for k, g in grades.items()}
        ids = jev_reranker.rerank(dict(top=top, score=scores), answers, depth=len(top))
        return ids, {}, dict(status="applied", count=len(top), cost_usd=(data.get("usage") or {}).get("cost"))


class JevPhoto:
    """Jev from the main photo alone: the request of jev_reranker.JevReranker without the product text."""

    def __init__(self, image_dir, timeout=15.0):
        self.image_dir, self.timeout = image_dir, timeout
        self.key, self.session = jev_reranker.api_key(), requests.Session()

    def __call__(self, query, category, products, scores):
        top = [p["product_id"] for p in products]
        if len(top) < 2:
            return top, {}, dict(status="skipped", count=0, cost_usd=0.0)
        shuffled = list(top)
        random.Random(f"{category}|{query}").shuffle(shuffled)
        labels = {f"P{i + 1:02d}": pid for i, pid in enumerate(shuffled)}
        by_id = {p["product_id"]: p for p in products}
        photos = {pid: jev_reranker.product_photo(by_id[pid], self.image_dir, jev_reranker.PHOTO_CACHE) for pid in top}
        if not any(photos.values()):
            raise jev_reranker.NoProductImages("no readable product photos")
        body = {"model": jev_reranker.MODEL,
                "state": {"QUERY": query, "CATEGORY": category,
                          "PRODUCTS": {label: dict(photo=photos[pid]) for label, pid in labels.items()}},
                "questions": {label: {"type": "choice", "instructions": PHOTO_INSTRUCTIONS.format(label=label),
                                      "criteria": jev_reranker.CRITERIA} for label in labels}}
        response = self.session.post(jev_reranker.ENDPOINT, json=body, timeout=(3.05, self.timeout),
                                     headers={"Authorization": f"Bearer {self.key}",
                                              "TypeSafe-Danger-Zone-Images": "true"}, allow_redirects=False)
        if not response.ok:
            raise RuntimeError(f"Jev HTTP {response.status_code}")
        data = response.json()
        answers = data.get("answers")
        if not isinstance(answers, dict) or set(answers) != set(labels):
            raise ValueError("Jev response does not cover every requested product")
        answers = {labels[k]: a for k, a in answers.items()}
        ids = jev_reranker.rerank(dict(top=top, score=scores), answers, depth=len(top))
        return ids, {}, dict(status="applied", count=len(top), cost_usd=(data.get("usage") or {}).get("cost"))


def rerankers(image_dir):
    models = {("jev", "text and photo"): jev_reranker.JevReranker(image_dir=image_dir, timeout=15.0,
                                                                  photo_cache=jev_reranker.PHOTO_CACHE),
              ("jev", "text"): jev_reranker.JevReranker(timeout=15.0), ("jev", "photo"): JevPhoto(image_dir),
              ("haiku", "text and photo"): Haiku(image_dir)}
    return {name: models[model, sees] for name, (model, sees, _) in VARIANTS.items()}


def first_stage(engine, q):
    """hybrid's candidates in order with their scores, as the page passes them to the second stage."""
    out = engine.search(q["query"], "hybrid", manual=q["parse"])
    results = out.get("results", [])
    return [r["id"] for r in results], np.array([r["score"] for r in results], dtype=float)


def plan(limit, only):
    qs = [q for q in final.queries("dev") if "parse" in q]
    qs = qs[:limit] if limit else qs
    done = {(r["id"], r["variant"]) for r in final.read(RUNS) if "error" not in r}
    names = [n for n in VARIANTS if not only or n in only]
    hybrid = {r["id"]: r for r in final.read(final.RUNS) if r["split"] == "dev" and r["ranking"] == "hybrid"}
    # as in final.py: a query with fewer than 2 candidates cannot tell the rankings apart
    todo = [(q, n) for q in qs if hybrid.get(q["id"], {}).get("n", 0) >= 2 for n in names if (q["id"], n) not in done]
    cost = sum(min(VARIANTS[n][2], hybrid[q["id"]]["n"]) * USD_PER_PRODUCT[VARIANTS[n][0]] for q, n in todo)
    return qs, todo, cost


def run(execute, limit, only, workers):
    qs, todo, cost = plan(limit, only)
    print(f"dev: {len(qs)} queries, {len(todo)} second-stage calls "
          f"({', '.join(f'{n} {sum(x == n for _, x in todo)}' for n in VARIANTS if any(x == n for _, x in todo))}); "
          f"estimate ${cost:.2f}")
    if not (execute and todo):
        return
    engine = final.build_engine()
    second = rerankers(engine.reranker.reranker.image_dir)
    by_query = {}
    for q, n in todo:
        by_query.setdefault(q["id"], (q, []))[1].append(n)

    def one(item):
        q, names = item
        ids, score = first_stage(engine, q)
        if len(ids) < 2:
            return 0
        top = ids[:jev_reranker.DEPTH]
        products = [engine.products[engine.position[i]] for i in top]
        for n in names:
            depth = VARIANTS[n][2]
            row = dict(id=q["id"], query=q["query"], variant=n, n=len(ids), first=ids[:ev.K])
            start = time.perf_counter()
            try:
                head, _, info = second[n](q["query"], q["parse"]["category"], products[:depth], score[:depth])
                if set(head) != set(top[:depth]):
                    raise ValueError("the second stage changed the candidates")
                row.update(top=(head + top[depth:] + ids[len(top):])[:ev.K], status=info.get("status"),
                           cost_usd=info.get("cost_usd"), count=info.get("count"))
            except Exception as e:
                row.update(top=ids[:ev.K], status="fallback", error=f"{type(e).__name__}: {str(e)[:200]}")
            row["ms"] = round((time.perf_counter() - start) * 1000, 1)
            final.append(RUNS, row)
        return len(names)

    with ThreadPoolExecutor(workers) as pool:
        n = sum(pool.map(one, list(by_query.values())))
    rows = [r for r in final.read(RUNS) if (r["id"], r["variant"]) in {(q["id"], x) for q, x in todo}]
    print(f"{n} calls -> {RUNS}; fallbacks {sum(r['status'] == 'fallback' for r in rows)}"
          f"{': ' + next(r['error'] for r in rows if r['status'] == 'fallback') if any(r['status'] == 'fallback' for r in rows) else ''}; "
          f"cost ${sum(r.get('cost_usd') or 0 for r in rows):.4f}")
    write_pool()


def write_pool():
    rows, meta = final.read(RUNS), {q["id"]: q for q in final.queries("dev")}
    products = {}
    for r in rows:
        products.setdefault(r["id"], set()).update(r["top"])
    with POOL.open("w", encoding="utf-8") as f:
        for qid, ids in products.items():
            q = meta[qid]
            f.write(json.dumps(dict(id=qid, split="dev", query=q["query"], category=q["category"],
                                    product_ids=sorted(ids, key=int)), ensure_ascii=False) + "\n")


def judge(execute, budget):
    import judge as j
    import vertex
    j.POOL = POOL
    sys.argv = ["judge.py", "--split", "dev", "--budget-usd", str(vertex.spent_in(ev.JUDGMENTS) + budget)] + \
        (["--execute"] if execute else [])
    j.main()


def report():
    grades = ev.load_grades()
    rows = {}
    for r in final.read(RUNS):
        rows.setdefault(r["variant"], {})[r["id"]] = r
    ids = sorted(set.intersection(*(set(v) for v in rows.values()))) if rows else []
    if not ids:
        raise SystemExit("no query has every variant yet")
    page = {r["id"]: r for r in final.read(final.RUNS) if r["split"] == "dev" and r["ranking"] == "hybrid_jev_vision"}
    tops = {"hybrid (no second stage)": {i: rows[PAGE][i]["first"] for i in ids}}
    tops |= {n: {i: rows[n][i]["top"] for i in ids} for n in VARIANTS if n in rows}
    tops["jev_vision_30, earlier run (final.py)"] = {i: page[i]["top"] for i in ids if i in page}
    m = {name: {i: final.scores(t, grades.get(i, {})) for i, t in top.items()} for name, top in tops.items()}
    unjudged = sum(x["unjudged"] for v in m.values() for x in v.values())
    lines = ["# Second-stage variants on the dev queries", "",
             f"{len(ids)} dev queries of the benchmark with every variant; nDCG@10 with 95% bootstrap intervals, "
             f"differences paired by query; unjudged products in the top 10: {unjudged}. Time: the second-stage call "
             "with its photos, run one variant after another for each query with 4 queries at a time; cost: as "
             "OpenRouter reports it, per search.", "",
             "| variant | nDCG@10 | vs hybrid | vs jev_vision_30 | P@1 | errors@10 | time p50 / p95 ms | cost per search "
             "| fallbacks |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, v in m.items():
        nd = [v[i]["ndcg"] for i in v if v[i]["ndcg"] is not None]
        mean, lo, hi = ev.bootstrap(nd)
        cells = []
        for other in ("hybrid (no second stage)", PAGE):
            d = [v[i]["ndcg"] - m[other][i]["ndcg"] for i in v if i in m[other] and v[i]["ndcg"] is not None
                 and m[other][i]["ndcg"] is not None]
            cells.append("" if other == name else "{:+.3f} [{:+.3f}, {:+.3f}]".format(*ev.bootstrap(d)))
        p1 = np.mean([v[i]["p1"] for i in v if v[i]["p1"] is not None])
        err = np.mean([v[i]["err10"] for i in v if v[i]["err10"] is not None])
        r = rows.get(name, {})
        applied = [x for i, x in r.items() if i in ids and x["status"] == "applied"]
        ms = [x["ms"] for x in applied]
        timing = f"{np.percentile(ms, 50):.0f} / {np.percentile(ms, 95):.0f}" if ms else ""
        cost = f"${np.mean([x.get('cost_usd') or 0 for x in applied]):.5f}" if applied else ""
        fallbacks = sum(x["status"] == "fallback" for i, x in r.items() if i in ids) if r else ""
        lines.append(f"| {name} | {mean:.3f} [{lo:.3f}, {hi:.3f}] | {cells[0]} | {cells[1]} | {p1:.3f} | {err:.3f} | "
                     f"{timing} | {cost} | {fallbacks} |")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"-> {REPORT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("command", choices=["run", "judge", "report"])
    ap.add_argument("--execute", action="store_true", help="make the paid calls")
    ap.add_argument("--limit", type=int, help="run: only the first N dev queries")
    ap.add_argument("--only", nargs="+", choices=list(VARIANTS), help="run: only these variants")
    ap.add_argument("--budget-usd", type=float, default=0.5, help="judge: at most this much more")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    if a.command == "run":
        run(a.execute, a.limit, a.only, a.workers)
    elif a.command == "judge":
        judge(a.execute, a.budget_usd)
    else:
        report()
