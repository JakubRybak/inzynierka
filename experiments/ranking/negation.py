"""Negated phrases ("dress without lace"): the first stage against subtracting the embedding of the detail from the
embedding of the query, on the generated queries of evaluation/ranking/negation_queries/.

    python experiments/ranking/negation.py parse [--execute]   # the real parser, to see where it puts the negation
    python experiments/ranking/negation.py run
    python experiments/ranking/negation.py judge [--execute]
    python experiments/ranking/negation.py report              # negation_report.md
"""
import argparse
from concurrent.futures import Future
import csv
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "evaluation" / "ranking"))
import run
import bank
import common
import hybrid
import parser_adapter
import vertex
from cache import CachedEmbedder
from engine import load_engine
from judge import judge, load_grades
from metrics import K, bootstrap, metrics

QUERIES = HERE.parents[1] / "evaluation" / "ranking" / "negation_queries" / "queries.csv"
PARSES = HERE / "data" / "negation_parses.jsonl"
RUNS = HERE / "data" / "negation_runs.jsonl"
REPORT = HERE / "negation_report.md"
FACTORS = (0.5, 1.0)
METHODS = ["similarity of the whole query", "hybrid"] + [f"subtraction {a:g}" for a in FACTORS] \
    + [f"hybrid with subtraction {a:g}" for a in FACTORS]
EXAMPLES = {  # query id -> what happens in it, from the products of both top 10s
    "neg023": "\"faded finish\" is read as the colour \"faded black\" instead of a detail, so 9 of the 10 are faded; "
              "the same happens in \"denim jacket not faded\"",
    "neg028": "six products have other embroidery, patches or appliqués, which the label \"logo embroidery\" does not "
              "cover",
    "neg029": "a mohair sweater is fuzzy but has no such label",
    "neg021": "subtraction brings in casual T-shirt dresses"}


def queries():
    with QUERIES.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def parse(execute):
    done = {r["id"] for r in vertex.read_log(PARSES) if "error" not in r}
    todo = [q for q in queries() if q["id"] not in done]
    print(f"{len(todo)} queries to parse, estimate up to ${len(todo) * run.PARSE_COST:.2f}")
    if not (execute and todo):
        return
    parser = parser_adapter.load_parser("llm")
    PARSES.parent.mkdir(exist_ok=True)
    for q in todo:
        raw = parser(q["query"])
        run.append(PARSES, dict(id=q["id"], category=raw.get("category"), filters=raw.get("filters") or [],
                                residual=raw.get("residual") or [],
                                cost_usd=parser_adapter.parser_info(raw)["cost_usd"]))


def ready(vector):
    f = Future()
    f.set_result(vector)
    return f


def similarity(engine, cand, t, i):
    """The similarity of the whole query of the first stage for given query embeddings, made unit length."""
    unit = lambda v: v / (np.linalg.norm(v) + 1e-12)
    return engine.query_similarity(dict(t=ready(unit(t)), i=ready(unit(i))), cand, {}, time.perf_counter())[0]


def embed(engine, text):
    """The embeddings of a query for the descriptions and feature texts and for the images."""
    return [common.normalize(np.asarray(engine.embedder(x), np.float32)) for x in (common.query_text(text), text)]


def rankings(engine, q):
    """{method: top 10 among the products of the category}: the search itself (hybrid), the whole query with its
    negation, and the query without the negated phrase minus the embedding of the detail."""
    phrase = q["residual"]
    cand = np.array([k for k, p in enumerate(engine.products) if p["category"] == q["category"]])
    ids = np.array([engine.products[k]["product_id"] for k in cand])
    first = lambda score: ids[np.argsort(-score, kind="stable")[:K]].tolist()
    base = embed(engine, bank.without_phrases(q["query"], [phrase]) or q["query"])
    detail = embed(engine, engine.bank.detail_text(bank.normalize_phrase(phrase)))
    terms, _ = engine.bank.adjustments([phrase], cand, q["category"], query=q["query"])
    negation = hybrid.HYBRID["negation"] * sum(terms["negation"], np.zeros(len(cand)))
    out = engine.search(q["query"], "hybrid", manual=dict(category=q["category"], filters=[], residual=[phrase]))
    tops = {"similarity of the whole query": first(similarity(engine, cand, *embed(engine, q["query"]))),
            "hybrid": [r["id"] for r in out["results"][:K]]}
    for a in FACTORS:
        score = similarity(engine, cand, *(b - a * d for b, d in zip(base, detail)))
        tops[f"subtraction {a:g}"], tops[f"hybrid with subtraction {a:g}"] = first(score), first(score - negation)
    return tops


def run_methods():
    _, meta = common.load_index()
    engine = load_engine(parser_adapter.Parser("generated queries", None),
                         CachedEmbedder(common.QueryEmbedder(meta["model"], meta["dim"]), run.EMBEDDINGS))
    RUNS.write_text("")
    for q in queries():
        for method, top in rankings(engine, q).items():
            run.append(RUNS, dict(id=q["id"], method=method, top=top))
    print(f"-> {RUNS}; {engine.embedder.calls} new query embeddings")


def tops():
    out = {}
    for r in vertex.read_log(RUNS):
        out.setdefault(r["method"], {})[r["id"]] = r["top"]
    return out


def grade(execute, budget_usd):
    shown = {}
    for by in tops().values():
        for i, top in by.items():
            shown.setdefault(i, set()).update(top)
    judge([dict(id=q["id"], query=q["query"], category=q["category"], product_ids=sorted(shown[q["id"]], key=int))
           for q in queries()], execute, budget_usd)


def kept_by_parser(parsed):
    """True when the parser left a negated phrase in the residual."""
    return any(bank.negated_text(bank.normalize_phrase(p)) for p in parsed["residual"])


def interval(values, sign=""):
    mean, lo, hi = bootstrap(values)
    return f"{mean:{sign}.3f} [{lo:{sign}.3f}, {hi:{sign}.3f}]"


def table(ids, scores, share):
    lines = ["| method | nDCG@10 | vs hybrid | queries better / worse | top 10 with the detail |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for method in METHODS:
        d = np.array([scores[method][i] - scores["hybrid"][i] for i in ids])
        cells = ["", ""] if method == "hybrid" else [interval(d, "+"), f"{(d > 1e-9).sum()} / {(d < -1e-9).sum()}"]
        lines.append(" | ".join([f"| {method}", f"{np.mean([scores[method][i] for i in ids]):.3f}", *cells,
                                 f"{np.mean([share[method][i] for i in ids]):.0%} |"]))
    return lines + [""]


def report():
    qs, grades, by_method = {q["id"]: q for q in queries()}, load_grades(), tops()
    parses = {r["id"]: r for r in vertex.read_log(PARSES) if "error" not in r}
    labelled = pd.read_parquet(common.RANKING_DATA / "product_details.parquet", columns=["product_id", "name"])
    having = labelled.groupby("name")["product_id"].apply(lambda s: set(s.astype(str)))
    scores = {m: {i: metrics(top, grades.get(i, {}))["ndcg"] for i, top in by.items()} for m, by in by_method.items()}
    share = {m: {i: np.mean([p in having.get(qs[i]["detail"], set()) for p in top]) for i, top in by.items()}
             for m, by in by_method.items()}
    ungraded = sum(p not in grades.get(i, {}) for by in by_method.values() for i, top in by.items() for p in top)
    kept = [i for i in qs if kept_by_parser(parses[i])]
    graded = f"{ungraded} shown products have no grade" if ungraded else "every shown product has a grade"
    lines = ["# Negated phrases: subtracting embeddings", "",
             "For \"dress without lace\" the first stage ranks by the query without the negated phrase and lowers the "
             "products that have the detail (`hybrid`). The experiment compares it with subtracting the embedding of "
             "the detail from the embedding of the query, with a factor of 0.5 or 1.", "",
             f"Gemini wrote {len(qs)} queries, each naming a garment and ruling out one detail "
             "([negation_queries](../../evaluation/ranking/negation_queries/)). Every method ranks all products of the "
             "category, without filters; `hybrid` is the search itself, and the subtraction methods always drop the "
             "negated phrase from the query. nDCG@10 over the judge's grades, differences paired by query with 95% "
             f"bootstrap intervals; {graded}. "
             "The last column is the share of the top 10 with the ruled out detail, by Gemini's detail labels. The "
             "queries were written from the same labels that `hybrid` uses, which favours it over the similarity of "
             "the whole query.", "",
             f"## All queries ({len(qs)})", ""] + table(list(qs), scores, share) + [
             f"## Negation left to the ranking by the parser ({len(kept)})", "",
             f"The parser turns the other {len(qs) - len(kept)} negations into filters or loses them, so in the search "
             f"only these {len(kept)} reach the ranking as negations.", ""] + table(kept, scores, share)
    if EXAMPLES:
        lines += ["## Examples", "", "| query | hybrid | hybrid with subtraction 1 | what happens |",
                  "| --- | ---: | ---: | --- |"]
        lines += [f"| {qs[i]['query']} | {scores['hybrid'][i]:.2f} | {scores['hybrid with subtraction 1'][i]:.2f} | "
                  f"{text} |" for i, text in EXAMPLES.items()] + [""]
    dev = [r for (s, _, ranking), r in run.latest_runs().items() if s == "benchmark" and ranking == "hybrid"
           and r["split"] == "dev"]
    rare = [r for r in dev if "negation" in r.get("terms", [])]
    d = np.array([scores["hybrid with subtraction 1"][i] - scores["hybrid"][i] for i in kept])
    alone = bootstrap([scores["subtraction 1"][i] - scores["hybrid"][i] for i in kept])
    lines.append(f"Subtraction was not added to the ranking. On the {len(kept)} queries the parser leaves to the ranking "
                 f"subtraction alone changes nDCG@10 by {alone[0]:+.3f} [{alone[1]:+.3f}, {alone[2]:+.3f}]; together "
                 f"with `hybrid` by {interval(d, '+')}, better in {(d > 1e-9).sum()} queries and worse in "
                 f"{(d < -1e-9).sum()}. Negation is rare in real queries: it reaches the ranking in {len(rare)} of the "
                 f"{len(dev)} dev queries of the benchmark.")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"-> {REPORT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["parse", "run", "judge", "report"])
    ap.add_argument("--execute", action="store_true", help="make the paid calls")
    ap.add_argument("--budget-usd", type=float, default=0.5, help="judge: at most this much on top of earlier runs")
    a = ap.parse_args()
    if a.step == "parse":
        parse(a.execute)
    elif a.step == "run":
        run_methods()
    elif a.step == "judge":
        grade(a.execute, a.budget_usd)
    else:
        report()
