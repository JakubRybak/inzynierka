"""
Negated phrases ("dress without lace"): the method of the search UI against subtracting embeddings, on queries that
Gemini writes from the details of the catalog (the benchmark has only 3 dev queries with a negated residual phrase).

    python experiments/ranking/negation.py generate [--execute]   # queries -> data/negation_queries.jsonl
    python experiments/ranking/negation.py run                    # top 10 of every method -> data/negation_pool.jsonl
    python experiments/ranking/negation.py judge [--execute]      # grades -> data/negation_judgments.jsonl
    python experiments/ranking/negation.py parse [--execute]      # the parser's reading -> data/negation_parses.jsonl
    python experiments/ranking/negation.py report                 # metrics -> data/negation_report.md

A query asks for a garment of one category without one detail and nothing else. The methods rank it as if parsed into
the category, no filters and the negated phrase as the residual; parse checks that against the real parser, which turns
a negated detail that is a feature of the category ("jeans without faded finish": distressing is not Faded) into a
filter, and the report gives the queries whose negation the parser leaves in the residual on their own. Methods, all over every product of the category:
- whole: the similarity of the whole query, negation included, to description, image and features;
- ui: the search UI: the query without the negated phrase, minus the z-score of the detail (bank.adjustments);
- subtract_a: the query without the negated phrase, its embeddings minus a times the embeddings of the detail;
- subtract_a+ui: the same plus the detail term of the search UI.
Besides nDCG@10 against the judge, the report gives the share of the top 10 that has the detail, per Gemini's
detail labels (ranking_data/product_details.parquet); that share favours the search UI, which uses the same labels.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
import random

import numpy as np
import pandas as pd

import evaluate as ev
from evaluate import bank, common, server
import judge
from cache import CachedEmbedder
import vertex  # noqa: E402

QUERIES = ev.DATA / "negation_queries.jsonl"
GEN_LOG = ev.DATA / "negation_generation.jsonl"
POOL = ev.DATA / "negation_pool.jsonl"
JUDGMENTS = ev.DATA / "negation_judgments.jsonl"
RUNS = ev.DATA / "negation_runs.jsonl"
PARSES = ev.DATA / "negation_parses.jsonl"
PARSE_COST = 0.002  # per query, upper estimate from the parser's step costs
PER_CATEGORY = 3
MIN_WITH = 15  # a detail is offered when at least this many products of the category have it, and as many do not
ALPHAS = (0.5, 1.0)
GEN_PROMPT = """You write realistic search queries for a fashion shop. Category: {category}.
These details occur on some products of the category (name: number of products):
{details}

Write {n} different queries, each asking for a product of this category WITHOUT exactly one of the listed details.
Each query names the garment and negates one detail, and asks for nothing else (no colour, size, brand or price).
Vary the wording of the negation (without, no, with no, not ...) and of the garment. Use only details from the list,
each at most once. Return JSON: a list of objects with "query", "negated_phrase" (the exact words of the query that
express the negation, e.g. "without pockets") and "detail" (the detail name from the list)."""


def detail_stats(products):
    det = pd.read_parquet(common.SEARCH_UI / "ranking_data/product_details.parquet", columns=["product_id", "name"])
    det["product_id"] = det["product_id"].astype(str)
    cat = {p["product_id"]: p["category"] for p in products}
    det["category"] = det["product_id"].map(cat)
    has = det.dropna().drop_duplicates(["product_id", "name"]).groupby(["category", "name"])["product_id"].apply(set)
    size = defaultdict(int)
    for p in products:
        size[p["category"]] += 1
    out = defaultdict(dict)
    for (c, name), ids in has.items():
        if MIN_WITH <= len(ids) <= size[c] - MIN_WITH:
            out[c][name] = ids
    return out


def generate(execute):
    products, _ = common.load_index()
    stats = detail_stats(products)
    tasks = []
    for c in sorted(stats):
        top = sorted(stats[c].items(), key=lambda kv: -len(kv[1]))[:25]
        listing = "\n".join(f"- {n}: {len(ids)}" for n, ids in top)
        tasks.append(dict(id=c, category=c, allowed=[n for n, _ in top],
                          prompt=GEN_PROMPT.format(category=c, details=listing, n=PER_CATEGORY)))
    costs = [vertex.estimate(len(t["prompt"]), 600) for t in tasks]
    spent = vertex.spent_in(GEN_LOG)
    print(f"{len(tasks)} calls (one per category), estimate up to ${sum(costs):.3f}; spent so far ${spent:.4f}")
    if not execute:
        return
    schema = {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["query", "negated_phrase", "detail"],
                                         "properties": {k: {"type": "STRING"} for k in ("query", "negated_phrase", "detail")}}}

    def work(task, client):
        body = {"contents": [{"role": "user", "parts": [{"text": task["prompt"]}]}],
                "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json", "responseSchema": schema}}
        response = client(body)
        return dict(id=task["id"], category=task["category"], allowed=task["allowed"], model=vertex.MODEL,
                    usage=response.get("usageMetadata", {}), at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    queries=json.loads(vertex.response_text(response)))

    vertex.run(tasks, costs, work, GEN_LOG, spent + sum(costs) + 0.05, spent)
    rows, seen = [], set()
    for r in map(json.loads, GEN_LOG.open(encoding="utf-8")):
        for x in r.get("queries", []):
            q, phrase = x["query"].strip(), x["negated_phrase"].strip()
            if x["detail"] in r["allowed"] and phrase.lower() in q.lower() and q.lower() not in seen:
                seen.add(q.lower())
                rows.append(dict(id=f"neg{len(rows):03d}", split="dev", query=q, category=r["category"],
                                 residual=[phrase], detail=x["detail"]))
    with QUERIES.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"{len(rows)} queries -> {QUERIES}")


def unit(x):
    return x / (np.linalg.norm(x) + 1e-12)


def score_with(engine, cand, vt, vi):
    """The whole-query similarity of the search UI (description, image, features) for given query vectors."""
    s_t, s_i = engine.T[cand] @ vt, engine.I[cand] @ vi
    every = np.ones(len(cand), bool)
    parts = [server._z(s_t, every), server.image_z(s_i, engine.has_image[cand]), server._z(engine.F[cand] @ vt, every)]
    return sum(parts) / 3


def run():
    real = common.QueryEmbedder
    common.QueryEmbedder = lambda model, dim: CachedEmbedder(real(model, dim), ev.DATA / "embeddings.sqlite")
    engine = ev.engines()["main"]
    emb = engine.embedder
    pid = np.array([p["product_id"] for p in engine.products])
    queries = [json.loads(l) for l in QUERIES.open(encoding="utf-8")]
    by_cat = defaultdict(list)
    for i, p in enumerate(engine.products):
        by_cat[p["category"]].append(i)
    runs, pool = [], []
    for q in queries:
        cand = np.array(by_cat[q["category"]])
        phrase = q["residual"][0]
        base = bank.without_phrases(q["query"], [phrase]) or q["query"]
        detail = engine.bank.detail_text(bank.normalize_phrase(phrase))
        v = lambda text, fmt: unit(np.asarray(emb(common.query_text(text) if fmt else text), np.float32))
        whole = score_with(engine, cand, v(q["query"], 1), v(q["query"], 0))
        terms, routes = engine.bank.adjustments(q["residual"], cand, q["category"], query=q["query"])
        neg = sum(terms["negation"], np.zeros(len(cand)))
        base_score = score_with(engine, cand, v(base, 1), v(base, 0))
        scores = dict(whole=whole, ui=base_score - server.HYBRID["negation"] * neg)
        for a in ALPHAS:
            sub = score_with(engine, cand, unit(v(base, 1) - a * v(detail, 1)), unit(v(base, 0) - a * v(detail, 0)))
            scores[f"subtract_{a:g}"] = sub
            scores[f"subtract_{a:g}+ui"] = sub - server.HYBRID["negation"] * neg
        tops = {m: [str(pid[cand[i]]) for i in np.argsort(-s, kind="stable")[:ev.K]] for m, s in scores.items()}
        for m, top in tops.items():
            runs.append(dict(id=q["id"], method=m, top=top, base=base, detail_text=detail,
                             route=[r.get("match") for r in routes]))
        pool.append(dict(id=q["id"], split="dev", query=q["query"], category=q["category"],
                         residual=q["residual"], product_ids=sorted({p for t in tops.values() for p in t}, key=int)))
    for path, rows in ((RUNS, runs), (POOL, pool)):
        with path.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(queries)} queries, {len(set(r['method'] for r in runs))} methods; embedding calls {emb.calls}; "
          f"pool {sum(len(p['product_ids']) for p in pool)} pairs -> {POOL}")


def run_judge(execute):
    judge.POOL, judge.JUDGMENTS = POOL, JUDGMENTS
    import sys
    sys.argv = ["judge.py", "--split", "dev", "--budget-usd", str(vertex.spent_in(JUDGMENTS) + 1.5)] + (["--execute"] if execute else [])
    judge.main()


def parse(execute):
    queries = [json.loads(l) for l in QUERIES.open(encoding="utf-8")]
    done = {json.loads(l)["id"] for l in PARSES.open(encoding="utf-8")} if PARSES.exists() else set()
    todo = [q for q in queries if q["id"] not in done]
    print(f"{len(todo)} queries to parse, estimate up to ${len(todo) * PARSE_COST:.2f}")
    if not execute:
        return
    # step 2 of the parser (Qwen: filters and residual) with the category of the query; step 1 only picks the category,
    # which a generated query states
    import sys
    sys.path.insert(0, str(common.REPO))
    from query_parsing.clients.qwen import QwenClient
    from query_parsing.core.catalog import load_query_catalog
    qwen, catalog = QwenClient(), load_query_catalog()
    with PARSES.open("a", encoding="utf-8") as f:
        for q in todo:
            out = qwen.extract_full(q["query"], q["category"], catalog)
            f.write(json.dumps(dict(id=q["id"], query=q["query"], category=q["category"],
                                    filters=out.parsed.get("filters"), residual=out.parsed.get("residual"),
                                    cost_usd=round(out.cost_usd, 6)), ensure_ascii=False) + "\n")
            f.flush()
    spent = sum(json.loads(l).get("cost_usd") or 0 for l in PARSES.open(encoding="utf-8"))
    print(f"parsed; spent ${spent:.4f}")


def residual_negated(parsed, category):
    """True when the parser kept the category and left a negated phrase in the residual."""
    return parsed["category"] == category and any(
        bank.negated_text(bank.normalize_phrase(p)) for p in parsed.get("residual") or [])


def report():
    products, _ = common.load_index()
    queries = {q["id"]: q for q in map(json.loads, QUERIES.open(encoding="utf-8"))}
    stats = detail_stats(products)
    grades = defaultdict(dict)
    if JUDGMENTS.exists():
        for r in map(json.loads, JUDGMENTS.open(encoding="utf-8")):
            for p, g in r.get("grades", {}).items():
                grades[r["id"]][p] = g
    per = defaultdict(dict)
    for r in map(json.loads, RUNS.open(encoding="utf-8")):
        q = queries[r["id"]]
        has = stats[q["category"]].get(q["detail"], set())
        m = ev.metrics(r["top"], grades.get(r["id"], {}))
        m["with_detail"] = np.mean([p in has for p in r["top"]])
        per[r["method"]][r["id"]] = m
    parses = {r["id"]: r for r in map(json.loads, PARSES.open(encoding="utf-8"))} if PARSES.exists() else {}
    groups = {"all generated queries": set(queries)}
    if parses:
        kept = {i for i in queries if i in parses and residual_negated(parses[i], queries[i]["category"])}
        groups["negation left in the residual by the parser"] = kept
        groups["negation turned into a filter or lost by the parser"] = set(queries) - kept
    lines = ["nDCG@10 against the judge; share of the top 10 with the negated detail (Gemini's detail labels; lower is "
             "better). The methods rank every query as if its negation were in the residual.", ""]
    for title, ids in groups.items():
        base = {i: m for i, m in per["ui"].items() if i in ids}
        lines += [f"## {title} ({len(ids)})", "",
                  "| method | nDCG@10 | vs ui [95% CI] | wins / losses | top 10 with the detail | ungraded |",
                  "| --- | ---: | ---: | ---: | ---: | ---: |"]
        for name, all_m in per.items():
            m = {i: x for i, x in all_m.items() if i in ids}
            nd = [x["ndcg"] for x in m.values() if x["ndcg"] is not None]
            d = np.array([m[i]["ndcg"] - base[i]["ndcg"] for i in m if m[i]["ndcg"] is not None and base[i]["ndcg"] is not None])
            mean, lo, hi = ev.bootstrap(d) if len(d) else (0, 0, 0)
            lines.append(f"| {name} | {np.mean(nd) if nd else float('nan'):.3f} | {mean:+.3f} [{lo:+.3f}, {hi:+.3f}] | "
                         f"{(d > 1e-9).sum()} / {(d < -1e-9).sum()} | {np.mean([x['with_detail'] for x in m.values()]):.0%} | "
                         f"{np.mean([x['unjudged'] for x in m.values()]):.2f} |")
        lines.append("")
    (ev.DATA / "negation_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("command", choices=["generate", "run", "judge", "parse", "report"])
    ap.add_argument("--execute", action="store_true", help="generate, judge, parse: make the paid calls")
    a = ap.parse_args()
    dict(generate=lambda: generate(a.execute), run=run, judge=lambda: run_judge(a.execute), parse=lambda: parse(a.execute),
         report=report)[a.command]()
