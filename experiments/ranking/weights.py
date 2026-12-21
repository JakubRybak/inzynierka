"""Weights of the first stage on the dev queries of the benchmark: without each part, equal and fitted weights.

    python experiments/ranking/weights.py   # weights_report.md
"""
from pathlib import Path
import sys
import zlib

import numpy as np
from sklearn.linear_model import LogisticRegression

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "evaluation" / "ranking"))
import run
import common
import hybrid
import parser_adapter
from cache import CachedEmbedder
from engine import load_engine
from judge import load_grades
from metrics import K, bootstrap, metrics

REPORT = HERE / "weights_report.md"
FOLDS = 5
PAIRS = 4000  # at most this many pairs of products of one query in the fit
PARTS = ("description", "image", "image_colour", "features", "concept", "colour", "detail", "negation")
NAMES = dict(description="description", image="image", features="feature text", concept="concepts", colour="shades",
             detail="details", negation="negation")


def columns(engine, q):
    """The candidates of a query and {part: column}, taken from the hybrid score of the search: the z-scores of the
    similarity of the whole query, the image again where the query asks for a colour, the sum of each kind of term."""
    kept = {}

    def rank(*args):
        kept["cand"], kept["out"] = args[1], args[4]
        result = type(engine).rank(engine, *args)
        kept["parts"] = result[3]
        return result

    engine.rank = rank
    try:
        engine.search(q["query"], "hybrid", manual=q["parse"])
    finally:
        del engine.rank
    weight = kept["out"]["image_weight"]
    total = 2 + weight
    c = {part: np.zeros(len(kept["cand"])) for part in PARTS}
    for name, value in kept["parts"].items():
        if name in ("description", "features"):
            c[name] = value * total
        elif name.startswith("image"):
            c["image"] = value * total / weight
            if weight > 1:
                c["image_colour"] = c["image"]
        else:
            kind = name.split(" · ")[0]
            c[kind] = c[kind] + (-value if kind == "negation" else value) / hybrid.HYBRID[kind]
    return kept["cand"], c, weight


def current(c, weight, drop=(), image_weight=None):
    """The score of the first stage without the parts in drop."""
    weight = image_weight or weight
    base = [(a, c[n]) for a, n in ((1.0, "description"), (weight, "image"), (1.0, "features")) if n not in drop]
    score = sum(a * x for a, x in base) / sum(a for a, _ in base)
    for kind in ("concept", "colour", "detail", "negation"):
        if kind not in drop:
            score = score + (-1 if kind == "negation" else 1) * hybrid.HYBRID[kind] * c[kind]
    return score


def fold(qid):
    return zlib.crc32(qid.encode()) % FOLDS


def fit(data):
    """Logistic regression on the differences of pairs of products with different grades -> {part: weight}, the
    description as 1."""
    X, W = [], []
    for c, g in data:
        known = ~np.isnan(g)
        if known.sum() < 2:
            continue
        x, gg = np.column_stack([c[k] for k in PARTS])[known], g[known]
        i, j = np.nonzero(gg[:, None] > gg[None, :])
        if len(i) > PAIRS:
            keep = np.random.default_rng(0).choice(len(i), PAIRS, replace=False)
            i, j = i[keep], j[keep]
        if len(i):
            X.append(x[i] - x[j])
            W.append((gg[i] - gg[j]) / len(i))
    X, W = np.vstack(X), np.concatenate(W)
    sign = np.where(np.arange(len(X)) % 2 == 0, 1.0, -1.0)
    model = LogisticRegression(C=1.0, fit_intercept=False, max_iter=5000)
    model.fit(X * sign[:, None], (sign > 0).astype(int), sample_weight=W * len(W))
    w = dict(zip(PARTS, model.coef_[0]))
    return {k: float(v / w["description"]) for k, v in w.items()}


def interval(values, sign=""):
    mean, lo, hi = bootstrap(values)
    return f"{mean:{sign}.3f} [{lo:{sign}.3f}, {hi:{sign}.3f}]"


def main():
    _, meta = common.load_index()
    engine = load_engine(parser_adapter.Parser("reviewed parses", None),
                         CachedEmbedder(common.QueryEmbedder(meta["model"], meta["dim"]), run.EMBEDDINGS))
    grades = load_grades()
    data = {}
    for q in run.queries("dev"):
        if q["set"] == "benchmark":
            cand, c, weight = columns(engine, q)
            ids = [engine.products[i]["product_id"] for i in cand]
            g = np.array([grades.get(q["id"], {}).get(p, np.nan) for p in ids], float)
            data[q["id"]] = (c, weight, ids, g)
    folds = [fit([(c, g) for i, (c, _, _, g) in data.items() if fold(i) != k]) for k in range(FOLDS)]
    fitted = fit([(c, g) for c, _, _, g in data.values()])
    variants = {"current": lambda i, c, w: current(c, w)}
    for part in NAMES:
        variants[f"without {NAMES[part]}"] = lambda i, c, w, part=part: current(c, w, (part,))
    variants["image weight 1 instead of 2 for colour queries"] = lambda i, c, w: current(c, w, image_weight=1.0)
    variants["all weights 1"] = lambda i, c, w: sum((-1 if k == "negation" else 1) * c[k] for k in PARTS)
    variants["fitted weights"] = lambda i, c, w: sum(folds[fold(i)][k] * c[k] for k in PARTS)
    uses = {f"without {NAMES[p]}": sum(np.any(c[p]) for c, *_ in data.values()) for p in NAMES}
    uses["image weight 1 instead of 2 for colour queries"] = sum(w > 1 for _, w, _, _ in data.values())
    scores, ungraded = {}, 0
    for name, score in variants.items():
        scores[name] = {}
        for i, (c, w, ids, _) in data.items():
            top = [ids[j] for j in np.argsort(-score(i, c, w), kind="stable")[:K]]
            scores[name][i] = metrics(top, grades.get(i, {}))["ndcg"]
            ungraded = max(ungraded, sum(p not in grades.get(i, {}) for p in top))
    base = scores["current"]
    ids = [i for i in data if base[i] is not None]
    worse = {name for name, s in scores.items() if bootstrap([s[i] - base[i] for i in ids])[2] < 0}
    lines = ["# Weights of the hybrid formula", "",
             f"First stage of the ranking (`hybrid`) on the {len(data)} dev queries of the benchmark, on which the "
             "ranking was developed: the formula without each part, with equal weights and with fitted weights. "
             "nDCG@10 over the judge's grades, differences paired by query with 95% bootstrap intervals; "
             f"{len(data) - len(ids)} query has no product graded above 0 and no nDCG. Each variant shows at most "
             f"{ungraded} product without a grade in a top 10.", "",
             "| variant | nDCG@10 | vs current | queries better / worse | queries with the part |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for name, s in scores.items():
        d = np.array([s[i] - base[i] for i in ids])
        cells = ["", ""] if name == "current" else [interval(d, "+"), f"{(d > 1e-9).sum()} / {(d < -1e-9).sum()}"]
        mean = np.mean([s[i] for i in ids])
        lines.append(" | ".join([f"| {name}", f"{mean:.3f}", *cells, f"{uses.get(name, '')} |"]))
    lines += ["", "Removing " + ", ".join(NAMES[p] for p in NAMES if f"without {NAMES[p]}" in worse)
              + " lowers nDCG@10 with a 95% interval below zero. Negation reaches the ranking in only "
              f"{uses['without negation']} of these queries; [negation_report.md](negation_report.md) measures it.", "",
              "## Fitted weights", "",
              f"Logistic regression on pairs of products with different grades, in {FOLDS} folds over queries; each "
              "query is ranked with the weights fitted on the other folds. Weights fitted on all queries, with the "
              "description as 1:", "",
              "| | description | image | image, extra for colour queries | feature text | concept | shade | detail "
              "| negation |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
              "| fitted | " + " | ".join(f"{fitted[k]:.2f}" for k in PARTS) + " |", "",
              "The current weights were set by hand and kept: the gain of the fitted ones is small, and it was not "
              "measured after the second stage."]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"-> {REPORT}; {engine.embedder.calls} new query embeddings")


if __name__ == "__main__":
    main()
