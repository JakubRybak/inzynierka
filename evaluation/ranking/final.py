"""
Evaluation of the frozen configuration for the milestone: the rankings of the search page against two baselines, on
two test sets, graded by the judge of judge.py.

    python experiments/ranking/final.py parse [--execute]                  # real parser -> data/final_parses.jsonl
    python experiments/ranking/final.py run --split dev|test [--execute]   # top 10 -> data/final_runs.jsonl, final_pool.jsonl
    python experiments/ranking/final.py judge [--execute]                  # grades -> data/judgments.jsonl
    python experiments/ranking/final.py latency [--execute]                # stage times -> data/final_latency.jsonl
    python experiments/ranking/final.py terms                              # what each query asks for -> data/final_terms.jsonl
    python experiments/ranking/final.py report                             # data/final_report.md

Sets:
- benchmark: the benchmark queries with a category, a residual and at least 2 candidates (as in evaluate.py), with
  their reviewed parses, so the ranking is measured alone; dev to check the frozen code, test once;
- benchmark_parser: the same test queries parsed by the real parser, for what the parser's mistakes cost;
- catalogue: the 440 English and Polish queries of catalogue_queries.py, parsed by the real parser: the whole search.
Rankings: random and combined (baselines.py: the whole query against description and image) and the rankings of the
page, run through SearchEngine.search as the page runs them: hybrid, hybrid_jev_vision and sentences_jev_vision; with
the reparsed benchmark only hybrid and hybrid_jev_vision. The judge sees the query and the category it asks for (the
reviewed one, or the one the catalogue query was written for), never the ranking; the grades of a query are shared by
its sets, since they depend only on the query and the product. Query embeddings come from data/embeddings.sqlite, so
reruns make no embedding calls. Paid calls: the parser (Jev and Qwen) in parse, Jev in run and latency, Gemini in
judge; each command without --execute only prints its plan.
"""
import os

# with cached embeddings the worker threads only compute, and threaded BLAS calls from several threads stall
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse  # noqa: E402
from collections import defaultdict  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402
import csv  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
from pathlib import Path  # noqa: E402
import random  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments" / "ranking"))

import evaluate as ev  # noqa: E402
from evaluate import benchmark_parser, common, concepts, parser_adapter, server  # noqa: E402
from cache import CachedEmbedder  # noqa: E402
import hybrid  # noqa: E402
import jev_reranker  # noqa: E402

HERE = Path(__file__).resolve().parent
DATA = ev.DATA  # runs and grades stay with those of the dev experiments, out of git
PARSES = DATA / "final_parses.jsonl"
RUNS = DATA / "final_runs.jsonl"
POOL = DATA / "final_pool.jsonl"
LATENCY = DATA / "final_latency.jsonl"
TERMS = DATA / "final_terms.jsonl"
# what the residual of a query asks for, by the term of hybrid its phrases go to (bank.adjustments)
TERM_GROUPS = (("concept", "an occasion, style or season"), ("detail", "a detail"), ("colour", "a colour shade"),
               ("negation", "a negation"))
REPORT = HERE / "results" / "final_report.md"
EMBEDDINGS = DATA / "embeddings.sqlite"
CATALOGUE = HERE / "catalogue_queries" / "queries.csv"
BASELINES = ("random", "combined")
PAGE = ("hybrid", "hybrid_jev_vision", "sentences_jev_vision")
REPARSED = ("hybrid", "hybrid_jev_vision")
SETS = ("benchmark", "benchmark_parser", "catalogue")
PARSE_COST = 0.002  # per query, the parser's step costs on earlier runs
JEV_COST = 0.001  # per call with 30 products and their photos
FIRST_BLEND = 0.25  # the first-stage weight of the Jev runs made before the runs recorded it
LATENCY_QUERIES = 50
lock = threading.Lock()


def read(path):
    return [json.loads(line) for line in path.open(encoding="utf-8")] if path.exists() else []


def append(path, row):
    with lock, path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def catalogue_rows():
    with CATALOGUE.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return [dict(id="cat-" + hashlib.sha256(f"{r['language']}|{r['category']}|{r['query']}".encode()).hexdigest()[:12],
                 query=r["query"], category=r["category"], language=r["language"]) for r in rows]


def benchmark_rows(split):
    return [r for r in benchmark_parser.ROWS if r["split"] == split and r["category"] and r["residual"]]


def to_parse(split="test"):
    """The queries the real parser reads: the test benchmark queries and the catalogue queries."""
    return ([dict(id=r["id"], query=r["query"]) for r in benchmark_rows(split)]
            + [dict(id=r["id"], query=r["query"]) for r in catalogue_rows()])


def parse(execute, workers):
    done = {r["id"] for r in read(PARSES) if "error" not in r}
    todo = [q for q in to_parse() if q["id"] not in done]
    print(f"{len(todo)} queries to parse, estimate up to ${len(todo) * PARSE_COST:.2f}")
    if not (execute and todo):
        return
    parser = parser_adapter.load_parser("llm")

    def one(q):
        start = time.perf_counter()
        try:
            raw = parser(q["query"])
            row = dict(id=q["id"], query=q["query"], category=raw.get("category"), filters=raw.get("filters") or [],
                       residual=raw.get("residual") or [],
                       cost_usd=(raw.get("metadata") or {}).get("estimated_cost_usd"),
                       seconds=round(time.perf_counter() - start, 3))
        except Exception as e:
            row = dict(id=q["id"], query=q["query"], error=f"{type(e).__name__}: {str(e)[:300]}")
        append(PARSES, row)
        return row

    with ThreadPoolExecutor(workers) as pool:
        rows = list(pool.map(one, todo))
    errors = [r for r in rows if "error" in r]
    print(f"parsed {len(rows) - len(errors)}, errors {len(errors)}; cost "
          f"${sum(r.get('cost_usd') or 0 for r in rows):.4f} -> {PARSES}")


class Recording:
    """The Jev reranker of the page that also keeps the reason of its last failure for each query; the page itself
    only shows that it fell back to the first stage."""

    def __init__(self, reranker):
        self.reranker, self.errors = reranker, {}

    def __call__(self, query, category, products, scores):
        try:
            return self.reranker(query, category, products, scores)
        except Exception as e:
            self.errors[query] = f"{type(e).__name__}: {str(e)[:200]}"
            raise


def build_engine(parser=None, embedder=None):
    """The search engine of the page (server.main) with the query embeddings behind the disk cache."""
    products, meta = common.load_index()
    T, I = server.load_product_embeddings(products, meta)
    embedder = embedder or CachedEmbedder(common.QueryEmbedder(meta["model"], meta["dim"]), EMBEDDINGS)
    concept_data = concepts.load(common.DATA, meta, products)
    import bank
    import colours
    import details
    import sentences
    rows = bank.load_rows()
    stored = np.load(common.DATA / bank.VECTORS)
    if stored["phrases"].tolist() != [r["phrase"] for r in rows]:
        raise SystemExit("the phrase bank changed since prepare.py")
    sentence_data = sentences.load(products, common.DATA)
    ranker = bank.BankRanker(products, T, I, Path(meta["dataset"]), rows, stored["vectors"], embedder,
                             concepts.scored_concepts(meta.get("concepts") or {}), concept_data.ids, concept_data.E,
                             colours.load(products, common.DATA), details.load(products, common.DATA), sentence_data)
    parser = parser or parser_adapter.Parser("frozen parses", lambda q: (_ for _ in ()).throw(
        RuntimeError("every query comes with its parse")))
    engine = server.SearchEngine(products, T, I, parser, embedder, concept_data, ranker,
                                 server.load_feature_embeddings(products, common.DATA), sentences=sentence_data,
                                 sentence_weights=hybrid.load_sentence_weights(), image_dir=meta["dataset"])
    engine.reranker = Recording(engine.reranker)
    return engine


def queries(split):
    """[query]: {set, id, split, query, category for the judge, language, parse or parse_error, rankings}."""
    out = [dict(set="benchmark", id=r["id"], split=split, query=r["query"], category=r["category"], language=None,
                parse=dict(category=r["category"], filters=r["filters"], residual=r["residual"]),
                rankings=BASELINES + PAGE) for r in benchmark_rows(split)]
    if split != "test":
        return out
    parses = {r["id"]: r for r in read(PARSES)}
    missing = [q for q in to_parse() if q["id"] not in parses]
    if missing:
        raise SystemExit(f"{len(missing)} test queries have no parse: run final.py parse first")

    def parsed(i):
        p = parses[i]
        return dict(parse_error=p["error"]) if "error" in p else \
            dict(parse=dict(category=p["category"], filters=p["filters"], residual=p["residual"]))

    out += [dict(set="benchmark_parser", id=r["id"], split=split, query=r["query"], category=r["category"],
                 language=None, rankings=REPARSED, **parsed(r["id"])) for r in benchmark_rows(split)]
    out += [dict(set="catalogue", id=r["id"], split=split, query=r["query"], category=r["category"],
                 language=r["language"], rankings=BASELINES + PAGE, **parsed(r["id"])) for r in catalogue_rows()]
    return out


def search(engine, q, ranking):
    """-> (run row of one ranking of the page, every candidate in its order)."""
    if "parse" not in q:
        return dict(n=0, top=[], error=f"parse: {q['parse_error']}"), []
    out = engine.search(q["query"], ranking, manual=q["parse"])
    ids = [r["id"] for r in out.get("results", [])]
    row = dict(n=out.get("counts", {}).get("candidates", 0), top=ids[:ev.K], match=out.get("match"),
               timings={k: v for k, v in out.get("timings", {}).items() if k.endswith("_ms")})
    if out.get("error"):
        row["error"] = f"{out['error']['stage']}: {out['error']['message']}"
    if "rerank" in out:
        row["rerank"] = {k: out["rerank"].get(k) for k in ("status", "count", "images", "cost_usd", "blend")}
        # Jev's grade and the blended score of each regraded product: other weights without new calls
        row["jev"] = {r["id"]: [r["rerank"]["grade"], r["rerank"]["score"]] for r in out.get("results", [])
                      if r.get("rerank")}
        if row["rerank"]["status"] == "fallback":
            row["rerank"]["error"] = engine.reranker.errors.pop(q["query"], None)
    if ranking == "hybrid" and len(ids) <= ev.COMPLETE:
        row["candidates"] = ids
    return row, ids


def baseline(engine, q, ranking, ids):
    """-> run row of random or combined over the candidates of the page."""
    if not ids:
        return dict(n=0, top=[])
    cand = sorted(engine.position[i] for i in ids)  # index order, as conditions.filter_products gives them
    top, ms, _ = ev.order({"main": engine}, dict(q, candidates=cand), ranking)
    return dict(n=len(cand), top=top, timings=dict(ranking_ms=round(ms, 1)))


def is_jev(ranking):
    return ranking in server.RERANK_BASES


def kept(row):
    """A run that does not have to be repeated: no error and, for a Jev ranking, the reranking applied with the
    current first-stage weight (or skipped for fewer than two candidates)."""
    if "error" in row:
        return False
    if not is_jev(row["ranking"]) or row["n"] < 2:
        return True
    rerank = row.get("rerank") or {}
    return rerank.get("status") == "skipped" or (rerank.get("status") == "applied" and
                                                rerank.get("blend", FIRST_BLEND) == jev_reranker.BLEND)


def run(split, execute, workers, limit=None, only=None):
    qs = queries(split)
    qs = [q for q in qs if not limit or q["id"] in {x["id"] for x in qs[:limit]}]
    done = {(r["set"], r["id"], r["ranking"]) for r in read(RUNS) if kept(r)}
    gold = {r["id"]: r["n"] for r in read(RUNS) if r["set"] == "benchmark" and r["ranking"] == "hybrid"}
    todo = [(q, r) for q in qs for r in q["rankings"] if (not only or r in only) and (q["set"], q["id"], r) not in done]
    jev = sum(is_jev(r) for _, r in todo)
    print(f"{split}: {len(qs)} (set, query) pairs; {len(todo)} rankings to run, {jev} of them with Jev "
          f"(estimate up to ${jev * JEV_COST:.2f}); query embeddings come from the cache or cost under $0.01")
    if not todo or (jev and not execute):
        return
    engine = build_engine()

    def one(q):
        names = [r for r in q["rankings"] if (not only or r in only) and (q["set"], q["id"], r) not in done]
        # hybrid first: its candidates are the ones the baselines rank
        hybrid, ids = search(engine, q, "hybrid")
        if q["set"] == "benchmark" and len(ids) < 2:
            return 0  # as in evaluate.py: fewer than 2 candidates cannot tell the rankings apart
        # without the candidates of hybrid the baselines fail with it, so they are run again with it
        rows = {r: hybrid if r == "hybrid" else dict(n=0, top=[], error=hybrid["error"]) if "error" in hybrid and
                r in BASELINES else baseline(engine, q, r, ids) if r in BASELINES else search(engine, q, r)[0]
                for r in names}
        for r, row in rows.items():
            append(RUNS, dict(set=q["set"], id=q["id"], split=q["split"], ranking=r, **row))
        return len(rows)

    todo_q = [q for q in qs if any((q["set"], q["id"], r) not in done and (not only or r in only)
                                   for r in q["rankings"])]
    # the reparsed benchmark only for the queries the benchmark set keeps
    first = [q for q in todo_q if q["set"] == "benchmark"]
    with ThreadPoolExecutor(workers) as pool:
        n = sum(pool.map(one, first))
        gold |= {r["id"]: r["n"] for r in read(RUNS) if r["set"] == "benchmark" and r["ranking"] == "hybrid"}
        rest = [q for q in todo_q if q["set"] == "catalogue" or q["set"] == "benchmark_parser" and gold.get(q["id"], 0) >= 2]
        n += sum(pool.map(one, rest))
    print(f"{n} runs -> {RUNS}; embedding calls {engine.embedder.calls}, cache hits {engine.embedder.hits}")
    write_pool()


def write_pool():
    """Every query's union of the top 10 of its runs, every candidate when hybrid had at most COMPLETE."""
    meta = {}
    for split in ("dev", "test"):
        for q in queries(split) if split == "dev" or PARSES.exists() else []:
            meta.setdefault(q["id"], dict(id=q["id"], split=q["split"], query=q["query"], category=q["category"]))
    products = defaultdict(set)
    for r in read(RUNS):
        if "error" in r:
            continue
        products[r["id"]].update(r["top"])
        products[r["id"]].update(r.get("candidates") or [])
    with POOL.open("w", encoding="utf-8") as f:
        for qid, ids in products.items():
            if ids:
                f.write(json.dumps(dict(meta[qid], product_ids=sorted(ids, key=int)), ensure_ascii=False) + "\n")
    print(f"pool: {sum(map(len, products.values()))} (query, product) pairs of {len(products)} queries -> {POOL}")


def judge(execute, budget):
    import judge as j
    import vertex
    j.POOL = POOL
    sys.argv = ["judge.py", "--split", "all", "--budget-usd", str(vertex.spent_in(ev.JUDGMENTS) + budget)] + \
        (["--execute"] if execute else [])
    j.main()


def terms():
    """Which terms of hybrid the phrases of each query go to (concept, colour, detail, negation), from the search of
    the page with the parse of its runs -> TERMS; no paid call, the query and phrase embeddings come from the cache."""
    engine = build_engine()
    with TERMS.open("w", encoding="utf-8") as f:
        for split in ("dev", "test"):
            for q in queries(split):
                if "parse" in q:
                    out = engine.search(q["query"], "hybrid", manual=q["parse"])
                    used = sorted({r["term"] for r in out.get("bank") or [] if r.get("term")})
                    f.write(json.dumps(dict(set=q["set"], id=q["id"], split=split, terms=used)) + "\n")
    print(f"-> {TERMS}; embedding calls {engine.embedder.calls}, cache hits {engine.embedder.hits}")


def latency(execute):
    """The page as a user meets it: real parser, uncached embeddings, hybrid_jev_vision, one query at a time."""
    rng = random.Random(0)
    sample = rng.sample(catalogue_rows(), LATENCY_QUERIES)
    print(f"{len(sample)} catalogue queries one at a time, estimate up to "
          f"${len(sample) * (PARSE_COST + JEV_COST):.2f}")
    if not execute:
        return
    products, meta = common.load_index()
    engine = build_engine(parser_adapter.load_parser("llm"), common.QueryEmbedder(meta["model"], meta["dim"]))
    engine.search("warm-up", "hybrid")
    for q in sample:
        out = engine.search(q["query"], "hybrid_jev_vision")
        append(LATENCY, dict(id=q["id"], query=q["query"], timings=out.get("timings", {}),
                             rerank=(out.get("rerank") or {}).get("status"), error=out.get("error")))
    print(f"-> {LATENCY}")


def scores(top, grades):
    """nDCG@10, MRR, P@1 of evaluate.py and, over the shown top 10: P@10 (share with a grade of at least 2) and
    errors@10 (share with grade 0); both 0 and None when nothing is shown."""
    m = ev.metrics(top, grades)
    shown = top[:ev.K]
    g = [grades.get(p) for p in shown]
    m["p10"] = sum(x is not None and x >= ev.RELEVANT for x in g) / len(shown) if shown else 0.0
    m["err10"] = sum(x == 0 for x in g) / len(shown) if shown else None
    return m


def table(rows_by_ranking, grades, ids, names, baseline_name):
    """Markdown rows: each ranking's metrics with 95% intervals and its nDCG difference from the baseline."""
    lines = ["| ranking | queries | nDCG@10 | vs " + baseline_name + " | MRR | P@1 | P@10 | errors@10 |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    base = {i: scores(rows_by_ranking[baseline_name][i]["top"], grades.get(i, {}))
            for i in ids if i in rows_by_ranking.get(baseline_name, {})}
    for name in names:
        runs = rows_by_ranking.get(name, {})
        m = {i: scores(runs[i]["top"], grades.get(i, {})) for i in ids if i in runs}
        if not m:
            continue
        cell = {}
        for k in ("ndcg", "mrr", "p1", "p10", "err10"):
            v = [x[k] for x in m.values() if x[k] is not None]
            mean, lo, hi = ev.bootstrap(v) if v else (float("nan"),) * 3
            cell[k] = f"{mean:.3f} [{lo:.3f}, {hi:.3f}]" if k == "ndcg" else f"{mean:.3f}"
        pairs = [m[i]["ndcg"] - base[i]["ndcg"] for i in m if i in base and m[i]["ndcg"] is not None
                 and base[i]["ndcg"] is not None]
        d, lo, hi = ev.bootstrap(pairs) if pairs and name != baseline_name else (0.0, 0.0, 0.0)
        n = sum(x["ndcg"] is not None for x in m.values())
        lines.append(f"| {name} | {n} | {cell['ndcg']} | {d:+.3f} [{lo:+.3f}, {hi:+.3f}] | {cell['mrr']} | "
                     f"{cell['p1']} | {cell['p10']} | {cell['err10']} |")
    return lines


def report():
    grades = ev.load_grades()
    runs = defaultdict(lambda: defaultdict(dict))  # (set, split) -> ranking -> id -> row
    for r in read(RUNS):
        runs[r["set"], r["split"]][r["ranking"]][r["id"]] = r
    catalogue = {r["id"]: r for r in catalogue_rows()}
    parses = {r["id"]: r for r in read(PARSES)}
    gold = {r["id"]: r for r in benchmark_parser.ROWS}
    used = {(r["set"], r["id"]): r["terms"] for r in read(TERMS)}  # what each query asks for (final.py terms)
    lines = ["# Evaluation of the frozen ranking", "",
             f"nDCG@10, MRR and P@1 as in evaluate.py (grade >= {ev.RELEVANT} relevant; a query whose judged "
             "products are all 0 has no nDCG, one without a relevant product no MRR or P@1); P@10: share of the "
             "shown top 10 with grade >= 2; errors@10: share with grade 0. Means with 95% bootstrap intervals over "
             "queries; differences are paired by query.", ""]
    names = BASELINES + PAGE
    for key in (("benchmark", "dev"), ("benchmark", "test"), ("catalogue", "test"), ("benchmark_parser", "test")):
        by = runs.get(key)
        if not by:
            continue
        hybrid = by.get("hybrid", {})
        if key[0] == "benchmark_parser":
            hybrid = {i: r for i, r in hybrid.items() if runs["benchmark", "test"]["hybrid"].get(i, {}).get("n", 0) >= 2}
        ids = list(hybrid)
        lines += [f"## {key[0]}, {key[1]}", ""]
        blends = sorted({(r.get("rerank") or {}).get("blend", FIRST_BLEND) for n in PAGE if is_jev(n)
                         for r in by.get(n, {}).values() if (r.get("rerank") or {}).get("status") == "applied"})
        if blends:
            lines += [f"First-stage weight of the Jev rankings: {', '.join(map(str, blends))}.", ""]
        good = [i for i in ids if any(g >= ev.RELEVANT for g in grades.get(i, {}).values())]
        groups = [("all", ids), ("with a good product in the catalogue", good),
                  ("without one", [i for i in ids if i not in set(good)])]
        size = {i: hybrid[i]["n"] for i in ids}
        groups += [(f"candidates {a}-{b}" if b else f"candidates {a}+", [i for i in ids if a <= size[i] and
                                                                         (not b or size[i] <= b)])
                   for a, b in ((2, 9), (10, 49), (50, None))]
        if key[0] == "catalogue":
            groups += [(f"language {g}", [i for i in ids if catalogue[i]["language"] == g]) for g in ("en", "pl")]
            groups += [("no results", [i for i in ids if size[i] == 0])]
        if used:
            asks = {i: used.get((key[0], i), ()) for i in ids}
            groups += [(f"asks for {label}", [i for i in ids if t in asks[i]]) for t, label in TERM_GROUPS]
            groups += [("nothing hybrid adds to the whole query", [i for i in ids if not asks[i]])]
        for label, sel in groups:
            lines += [f"### {label} ({len(sel)} queries)", ""]
            if sel:
                lines += table(by, grades, sel, [n for n in names if n in by], "combined"
                               if "combined" in by else "hybrid") + [""]
        if key[0] == "benchmark_parser":
            test = runs["benchmark", "test"]
            same = sum(parses.get(i, {}).get("category") == gold[i]["category"] for i in ids)
            zero = sum(size[i] == 0 for i in ids)
            few = sum(0 < size[i] < 10 for i in ids)
            pairs = [(scores(by["hybrid_jev_vision"][i]["top"], grades.get(i, {}))["ndcg"],
                      scores(test["hybrid_jev_vision"][i]["top"], grades.get(i, {}))["ndcg"])
                     for i in ids if i in by.get("hybrid_jev_vision", {}) and i in test.get("hybrid_jev_vision", {})]
            pairs = [(a, b) for a, b in pairs if a is not None and b is not None]
            d, lo, hi = ev.bootstrap([a - b for a, b in pairs]) if pairs else (float("nan"),) * 3
            lines += ["### parser against the reviewed parses", "",
                      f"- category as reviewed: {same} of {len(ids)}",
                      f"- no candidates after the parser's filters: {zero}; 1-9 candidates: {few}",
                      f"- nDCG@10 of hybrid_jev_vision, parser minus reviewed parses: {d:+.3f} [{lo:+.3f}, {hi:+.3f}] "
                      f"over {len(pairs)} queries", ""]
    costs = [r["rerank"]["cost_usd"] for by in runs.values() for x in by.values() for r in x.values()
             if (r.get("rerank") or {}).get("cost_usd")]
    parse_costs = [r["cost_usd"] for r in parses.values() if r.get("cost_usd")]
    lines += ["## Cost per query", "",
              f"- Jev second stage: ${np.mean(costs):.5f} over {len(costs)} calls" if costs else "- Jev: no calls",
              f"- parser: ${np.mean(parse_costs):.5f} over {len(parse_costs)} queries" if parse_costs else
              "- parser: no calls", ""]
    timed = read(LATENCY)
    if timed:
        lines += [f"## Time per query ({len(timed)} catalogue queries one at a time, hybrid_jev_vision)", "",
                  "| stage | p50 ms | p95 ms |", "| --- | ---: | ---: |"]
        for k in ("parsing_ms", "query_embedding_ms", "filtering_ms", "bank_ms", "rerank_ms", "ranking_ms", "total_ms"):
            v = [r["timings"][k] for r in timed if k in r["timings"]]
            if v:
                lines.append(f"| {k.removesuffix('_ms')} | {np.percentile(v, 50):.0f} | {np.percentile(v, 95):.0f} |")
        lines.append("")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"-> {REPORT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("command", choices=["parse", "run", "judge", "latency", "terms", "report"])
    ap.add_argument("--split", choices=["dev", "test"], default="dev", help="run: benchmark split")
    ap.add_argument("--execute", action="store_true", help="make the paid calls")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, help="run: at most this many (set, query) pairs")
    ap.add_argument("--only", nargs="+", choices=BASELINES + PAGE, help="run: just these rankings")
    ap.add_argument("--budget-usd", type=float, default=6.0, help="judge: at most this much on top of earlier runs")
    a = ap.parse_args()
    if a.command == "parse":
        parse(a.execute, a.workers)
    elif a.command == "run":
        run(a.split, a.execute, a.workers, a.limit, a.only)
    elif a.command == "judge":
        judge(a.execute, a.budget_usd)
    elif a.command == "latency":
        latency(a.execute)
    elif a.command == "terms":
        terms()
    else:
        report()
