"""Evaluation of the search on queries the ranking was not tuned on, one step after another. Without --execute a step
makes no paid call and prints a cost estimate.

    python evaluation/ranking/run.py parse --execute     # the real parser on the test queries
    python evaluation/ranking/run.py rank --execute      # the first 10 products of every ranking
    python evaluation/ranking/run.py judge --execute     # relevance grades of the new products
    python evaluation/ranking/run.py latency --execute   # 50 searches one at a time
    python evaluation/ranking/report.py                  # results/
"""
import os

# several threads search at once and a threaded BLAS stalls them
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import random
import sys
import threading
import time
import zlib

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "product_search"), str(HERE.parents[1] / "ranking")]
from bank import zscore
import benchmark_queries
import common
import database
from engine import load_engine
import jev_reranker
import parser_adapter
import vertex

from cache import CachedEmbedder
from judge import judge
from metrics import K

DATA = HERE / "data"  # not in git: paid calls and their results
PARSES = DATA / "parses.jsonl"
RUNS = DATA / "runs.jsonl"
POOL = DATA / "pool.jsonl"
LATENCY = DATA / "latency.jsonl"
EMBEDDINGS = DATA / "embeddings.sqlite"
CATALOGUE = HERE / "catalogue_queries" / "queries.csv"
NEGATION = HERE / "negation_queries" / "queries.csv"
# the same queries in English and Polish, simple and complex, of the parser evaluation, and the parses of its parser
BILINGUAL = HERE.parents[1] / "evaluation" / "query_parsing" / "benchmark" / "datasets"
BILINGUAL_PARSES = HERE.parents[1] / "evaluation" / "query_parsing" / "results" / "benchmark_all.json"
# random and combined order the products that pass the filters; vsm_text (the description) and vsm (the description and
# the photo) order the whole catalogue by vector similarity alone, without the parser
SEARCH = ("hybrid", "hybrid_jev_vision")
BASELINES = ("random", "combined")
VSM = ("vsm_text", "vsm")
RANKINGS = dict(benchmark=BASELINES + SEARCH, benchmark_parser=VSM + SEARCH, catalogue=VSM + BASELINES + SEARCH,
                negation=("combined",) + SEARCH, bilingual=BASELINES + SEARCH, bilingual_parser=SEARCH)
COMPLETE = 20  # with at most this many candidates all of them are graded
PARSE_COST, JEV_COST = 0.002, 0.001  # estimates in dollars per query
LATENCY_QUERIES = 50
lock = threading.Lock()


def append(path, row):
    with lock, path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def catalogue_rows():
    return [dict(r, id="cat-" + hashlib.sha256(f"{r['language']}|{r['category']}|{r['query']}".encode()).hexdigest()[:12])
            for r in read_csv(CATALOGUE)]


def negation_rows():
    """Queries that rule out a detail ("denim skirt without lace")."""
    return [dict(id=r["id"], query=r["query"], category=r["category"], filters=[], residual=[r["residual"]])
            for r in read_csv(NEGATION)]


def bilingual_rows():
    """Pairs of the same query in English and Polish with their reviewed parses. A pair is left out when its English
    query is a dev query of the benchmark, on which the ranking was tuned, or outside the catalogue. The products of
    both languages are graded against the English query, under the id of the pair (judge_id)."""
    dev = {parser_adapter.normalize_text(r["query"]) for r in benchmark_queries.ROWS if r["split"] == "dev"}
    out = []
    for kind in ("simple", "complex"):
        for k, (en, pl) in enumerate(zip(*(read_csv(BILINGUAL / f"{lang}_{kind}.csv") for lang in ("en", "pl")))):
            if json.loads(en["expected_output"])["category"] is None or parser_adapter.normalize_text(en["query"]) in dev:
                continue
            for language, r in (("en", en), ("pl", pl)):
                out.append(dict(json.loads(r["expected_output"]), id=f"bi-{kind}-{k:02d}-{language}", query=r["query"],
                                language=language, kind=kind, judge_id=f"bi-{kind}-{k:02d}", judge_query=en["query"]))
    return out


def bilingual_parses():
    """{(language, kind, query): the parse of the parser evaluation}."""
    out = {}
    for q in json.loads(BILINGUAL_PARSES.read_text(encoding="utf-8"))["queries"]:
        stages = q["stages"]
        parse = stages.get("two_stage_loose_qwen", {})
        out[q["language"], q["complexity"], q["query"]] = dict(category=stages["category"]["category"],
                                                               filters=parse.get("filters", []),
                                                               residual=parse.get("residual", []))
    return out


def benchmark_rows(split):
    """The benchmark queries with something to rank: a residual and at least two products that pass the filters."""
    db = database.connect(common.DATA / common.CATALOG)
    return [r for r in benchmark_queries.ROWS if r["split"] == split and r["category"] and r["residual"]
            and len(database.filter_products(parser_adapter.to_condition(r), db)) > 1]


def parses():
    return {r["id"]: r for r in vertex.read_log(PARSES)}


def latest_runs():
    """{(set, query id, ranking): the last run}."""
    return {(r["set"], r["id"], r["ranking"]): r for r in vertex.read_log(RUNS)}


def queries(split):
    """The queries of a split: benchmark (reviewed parses) and for dev the negation queries, for test the benchmark
    again and the catalogue queries with the parses of the real parser, and the bilingual queries with both."""
    out = [dict(r, set="benchmark", parse=r) for r in benchmark_rows(split)]
    if split == "dev":
        out += [dict(r, set="negation", split=split, parse=r) for r in negation_rows()]
    else:
        parsed = parses()
        for name, rows in (("benchmark_parser", benchmark_rows(split)), ("catalogue", catalogue_rows())):
            out += [dict(r, set=name, split=split, parse=parsed[r["id"]]) for r in rows]
        parsed = bilingual_parses()
        for r in bilingual_rows():
            out += [dict(r, set="bilingual", split=split, parse=r),
                    dict(r, set="bilingual_parser", split=split, parse=parsed[r["language"], r["kind"], r["query"]])]
    return out


def parse(execute, workers):
    done = {i for i, r in parses().items() if "error" not in r}
    todo = [r for r in benchmark_rows("test") + catalogue_rows() if r["id"] not in done]
    print(f"{len(todo)} queries to parse, estimate up to ${len(todo) * PARSE_COST:.2f}")
    if not (execute and todo):
        return
    parser = parser_adapter.load_parser("llm")

    def one(q):
        start = time.perf_counter()
        try:
            raw = parser(q["query"])
            row = dict(category=raw.get("category"), filters=raw.get("filters") or [],
                       residual=raw.get("residual") or [], cost_usd=parser_adapter.parser_info(raw)["cost_usd"])
        except Exception as e:
            row = dict(error=f"{type(e).__name__}: {str(e)[:300]}")
        append(PARSES, dict(id=q["id"], query=q["query"], **row, seconds=round(time.perf_counter() - start, 3)))

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, todo))


def search(engine, q, ranking):
    """-> (the run of a ranking of the search, all its products in order)."""
    if "error" in q["parse"]:
        return dict(n=0, top=[], error=f"parse: {q['parse']['error']}"), []
    out = engine.search(q["query"], ranking, manual=q["parse"])
    if "error" in out:
        return dict(n=0, top=[], error=f"{out['error']['stage']}: {out['error']['message']}"), []
    ids = [r["id"] for r in out["results"]]
    row = dict(n=len(ids), top=ids[:K], timings=out["timings"])
    if "rerank" in out:
        row["rerank"] = out["rerank"]
    if ranking == "hybrid":
        row["terms"] = sorted({r["term"] for r in out.get("bank", []) if r["term"]})
        if len(ids) <= COMPLETE:
            row["candidates"] = ids
    return row, ids


def baseline(engine, q, ranking, ids):
    """-> the run of random or combined over the products ids, or of a vector search over the catalogue."""
    cand = np.arange(len(engine.products)) if ranking in VSM else np.array(sorted(engine.position[i] for i in ids), int)
    if not len(cand):
        return dict(n=0, top=[])
    if ranking == "random":
        score = np.random.default_rng(zlib.crc32(q["id"].encode())).random(len(cand))
    else:
        v = {k: common.normalize(f.result()) for k, f in engine.query_vectors(q["query"]).items()}
        score = engine.T[cand] @ v["t"]
        if ranking != "vsm_text":
            score = zscore(score) + zscore(engine.I[cand] @ v["i"])
    return dict(n=len(cand), top=[engine.products[i]["product_id"] for i in cand[np.argsort(-score, kind="stable")[:K]]])


def kept(run):
    """A run that does not have to be repeated; a Jev run counts only with the current weight of the first stage."""
    if "error" in run:
        return False
    rerank = run.get("rerank")
    return rerank is None or rerank["status"] == "skipped" \
        or rerank["status"] == "applied" and rerank["blend"] == jev_reranker.BLEND


def rank(split, execute, workers, limit):
    done = {key for key, run in latest_runs().items() if kept(run)}
    todo = []
    for q in queries(split)[:limit]:
        names = [r for r in RANKINGS[q["set"]] if (q["set"], q["id"], r) not in done]
        if names:
            todo.append((q, names))
    jev = sum("hybrid_jev_vision" in names for _, names in todo)
    print(f"{split}: {len(todo)} queries with {sum(len(names) for _, names in todo)} rankings to run, "
          f"{jev} of them with Jev, estimate up to ${jev * JEV_COST:.2f}")
    if not (execute and todo):
        return
    _, meta = common.load_index()
    engine = load_engine(parser_adapter.Parser("saved parses", None),
                         CachedEmbedder(common.QueryEmbedder(meta["model"], meta["dim"]), EMBEDDINGS))

    def one(item):
        q, names = item
        first, ids = search(engine, q, "hybrid")
        for r in names:
            if r == "hybrid" or "error" in first and r in BASELINES:  # the baselines order the products of hybrid
                row = first
            else:
                row = search(engine, q, r)[0] if r in SEARCH else baseline(engine, q, r, ids)
            append(RUNS, dict(set=q["set"], id=q["id"], split=split, ranking=r, **row))

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, todo))
    print(f"-> {RUNS}; {engine.embedder.calls} new query embeddings")


def load_pool():
    """{query id: products returned by the rankings that keep to the filters}, also by earlier runs."""
    return {r["id"]: set(r["product_ids"]) for r in vertex.read_log(POOL)}


def grade(execute, budget_usd):
    """Grades the products the rankings returned; a bilingual pair has one id and the English query."""
    every = [q for split in ("dev", "test") for q in queries(split)]
    key = {q["id"]: q.get("judge_id", q["id"]) for q in every}
    asked = {key[q["id"]]: dict(q, query=q.get("judge_query", q["query"])) for q in every}
    pool, shown = load_pool(), {}
    for (name, qid, ranking), run in latest_runs().items():
        if name == "negation":  # graded only by attribute_judge.py
            continue
        products = {*run["top"], *run.get("candidates", [])}
        shown.setdefault(key[qid], set()).update(products)
        if ranking not in VSM:
            pool.setdefault(key[qid], set()).update(products)
    POOL.write_text("".join(json.dumps(dict(id=i, product_ids=sorted(p, key=int))) + "\n" for i, p in pool.items()))
    judge([dict(id=i, query=asked[i]["query"], category=asked[i]["category"],
                product_ids=sorted(shown[i] | pool[i], key=int)) for i in asked if i in shown], execute, budget_usd)


def latency(execute):
    """The whole search with its real parser, embeddings and Jev, one query at a time."""
    sample = random.Random(0).sample(catalogue_rows(), LATENCY_QUERIES)
    print(f"{len(sample)} searches, estimate up to ${len(sample) * (PARSE_COST + JEV_COST):.2f}")
    if not execute:
        return
    engine = load_engine()
    engine.search("warm-up", "hybrid")
    LATENCY.write_text("")
    for q in sample:
        out = engine.search(q["query"])
        append(LATENCY, dict(id=q["id"], timings=out["timings"], error=out.get("error")))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["parse", "rank", "judge", "latency"])
    ap.add_argument("--execute", action="store_true", help="make the paid calls")
    ap.add_argument("--split", choices=["dev", "test"], default="test", help="rank: benchmark queries to run")
    ap.add_argument("--limit", type=int, help="rank: at most this many queries")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--budget-usd", type=float, default=6.0, help="judge: at most this much on top of earlier runs")
    a = ap.parse_args()
    if a.step == "parse":
        parse(a.execute, a.workers)
    elif a.step == "rank":
        rank(a.split, a.execute, a.workers, a.limit)
    elif a.step == "judge":
        grade(a.execute, a.budget_usd)
    else:
        latency(a.execute)
