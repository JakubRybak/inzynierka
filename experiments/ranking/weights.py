"""
The weights of the hybrid formula, measured on the dev queries: the formula of the search UI, the same formula
without each of its parts, equal weights, and weights fitted to the judge's grades with a pairwise logistic
regression (of two graded products of a query, the higher grade should score higher), out of fold: every query is
ranked with weights fitted without its fold.

    python experiments/ranking/weights.py            # metrics; data/weights_pool.json lists the new top-10 pairs
    python experiments/ranking/weights.py --pool     # also add the new top-10 pairs to data/pool.jsonl for judge.py

Query embeddings come from data/embeddings.sqlite, so a rerun makes no paid calls.
"""
import argparse
import json
import zlib

import numpy as np
from sklearn.linear_model import LogisticRegression

import evaluate as ev
from evaluate import common
import hybrid
from cache import CachedEmbedder

FOLDS = 5
PAIRS = 4000
PARTS = ("description", "image", "image_colour", "features", "concept", "colour", "detail", "negation")
EMBEDDINGS = ev.DATA / "embeddings.sqlite"


def z(x):
    x = np.asarray(x, float)
    s = x.std()
    return (x - x.mean()) / s if s > 0 else np.zeros_like(x)


def columns(engine, q):
    """{part: column over the candidates}: the z-scores of the description, image and feature similarity of the
    whole query, the image again where the query asks for a colour, and the sum of each kind of phrase term."""
    cand = np.array(q["candidates"])
    v = {k: common.normalize(f.result()) for k, f in engine.query_vectors(q["query"]).items()}
    terms, routes = engine.bank.adjustments(q["residual"], cand, q["category"], query=q["query"])
    zi = hybrid.image_z(engine.I[cand] @ v["i"], engine.has_image[cand])
    asks = hybrid.asks_colour(q["filters"], routes)
    zero = np.zeros(len(cand))
    out = dict(description=z(engine.T[cand] @ v["t"]), image=zi, image_colour=zi if asks else zero,
               features=z(engine.F[cand] @ v["t"]))
    for kind in ("concept", "colour", "detail", "negation"):
        out[kind] = sum(terms[kind], zero)
    return out, asks


def ui_score(c, asks, drop=(), image_weight=None):
    """The score of the search UI (hybrid.Ranker.query_similarity + combine), without the parts in drop."""
    w = image_weight if image_weight is not None else (hybrid.COLOUR_IMAGE_WEIGHT if asks else 1.0)
    base = [(1.0, c["description"]), (w, c["image"]), (1.0, c["features"])]
    names = ("description", "image", "features")
    base = [(a, x) for (a, x), n in zip(base, names) if n not in drop]
    score = sum(a * x for a, x in base) / max(sum(a for a, _ in base), 1e-9) if base else 0 * c["description"]
    for kind, sign in (("concept", 1), ("colour", 1), ("detail", 1), ("negation", -1)):
        if kind not in drop:
            score = score + sign * hybrid.HYBRID[kind] * c[kind]
    return score


def linear(c, weights):
    return sum(weights[k] * c[k] for k in PARTS)


def fold(qid):
    return zlib.crc32(qid.encode()) % FOLDS


def fit(data):
    """data: [(columns, grades with nan for ungraded)] -> {part: weight}, the description scaled to 1."""
    D, W = [], []
    for c, g in data:
        judged = ~np.isnan(g)
        if judged.sum() < 2:
            continue
        X, gg = np.column_stack([c[k] for k in PARTS])[judged], g[judged]
        i, j = np.nonzero(gg[:, None] > gg[None, :])
        if len(i) > PAIRS:
            keep = np.random.default_rng(0).choice(len(i), PAIRS, replace=False)
            i, j = i[keep], j[keep]
        if len(i):
            D.append(X[i] - X[j])
            W.append((gg[i] - gg[j]) / len(i))
    D, W = np.vstack(D), np.concatenate(W)
    sign = np.where(np.arange(len(D)) % 2 == 0, 1.0, -1.0)
    m = LogisticRegression(C=1.0, fit_intercept=False, max_iter=5000)
    m.fit(D * sign[:, None], (sign > 0).astype(int), sample_weight=W * len(W))
    w = dict(zip(PARTS, m.coef_[0]))
    return {k: float(v / w["description"]) for k, v in w.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--pool", action="store_true", help="add the new top-10 pairs to data/pool.jsonl")
    args = ap.parse_args()
    real = common.QueryEmbedder
    common.QueryEmbedder = lambda model, dim: CachedEmbedder(real(model, dim), EMBEDDINGS)
    built = ev.engines()
    engine = built["main"]
    queries = ev.load_queries(engine.products, engine.vocabulary, "dev")
    grades = ev.load_grades()
    pid = np.array([p["product_id"] for p in engine.products])
    data = {}
    for q in queries:
        c, asks = columns(engine, q)
        g = grades.get(q["id"], {})
        data[q["id"]] = (q, c, asks, np.array([g.get(pid[i], np.nan) for i in q["candidates"]], float))
    print(f"{len(data)} dev queries; embedding calls {engine.embedder.calls}, cache hits {engine.embedder.hits}")

    folds = [fit([(c, g) for qid, (q, c, a, g) in data.items() if fold(qid) != k]) for k in range(FOLDS)]
    full = fit([(c, g) for q, c, a, g in data.values()])
    equal = {k: 1.0 for k in PARTS} | dict(negation=-1.0, image_colour=1.0)

    variants = {"ui (current)": lambda qid, c, a: ui_score(c, a)}
    for part in ("description", "image", "features", "concept", "colour", "detail", "negation"):
        variants[f"ui without {part}"] = (lambda p: lambda qid, c, a: ui_score(c, a, drop=(p,)))(part)
    variants["ui without image x2 for colour"] = lambda qid, c, a: ui_score(c, a, image_weight=1.0)
    variants["equal weights"] = lambda qid, c, a: linear(c, equal)
    variants["fitted (out of fold)"] = lambda qid, c, a: linear(c, folds[fold(qid)])

    tops, new = {}, {}
    for name, fn in variants.items():
        tops[name] = {}
        for qid, (q, c, a, g) in data.items():
            score = fn(qid, c, a)
            top = [str(pid[q["candidates"][i]]) for i in np.argsort(-score, kind="stable")[:ev.K]]
            tops[name][qid] = top
            new.setdefault(qid, set()).update(p for p in top if p not in grades.get(qid, {}))
    base = {qid: ev.metrics(t, grades.get(qid, {})) for qid, t in tops["ui (current)"].items()}
    lines = ["| variant | nDCG@10 | vs current [95% CI] | wins / losses | ungraded in top 10 |", "| --- | ---: | ---: | ---: | ---: |"]
    for name, t in tops.items():
        m = {qid: ev.metrics(top, grades.get(qid, {})) for qid, top in t.items()}
        nd = [x["ndcg"] for x in m.values() if x["ndcg"] is not None]
        d = np.array([m[i]["ndcg"] - base[i]["ndcg"] for i in m if m[i]["ndcg"] is not None and base[i]["ndcg"] is not None])
        mean, lo, hi = ev.bootstrap(d)
        lines.append(f"| {name} | {np.mean(nd):.3f} | {mean:+.3f} [{lo:+.3f}, {hi:+.3f}] | {(d > 1e-9).sum()} / {(d < -1e-9).sum()} "
                     f"| {np.mean([x['unjudged'] for x in m.values()]):.2f} |")
    print("\n".join(lines))
    print("\nfitted weights on all dev queries (description = 1):", {k: round(v, 3) for k, v in full.items()})
    print("fold weights:", [{k: round(v, 2) for k, v in w.items()} for w in folds])
    n_new = sum(map(len, new.values()))
    print(f"\nnew top-10 pairs without a grade: {n_new} in {sum(bool(v) for v in new.values())} queries")
    (ev.DATA / "weights_pool.json").write_text(json.dumps({k: sorted(v) for k, v in new.items() if v}), encoding="utf-8")
    (ev.DATA / "weights_report.md").write_text("\n".join(lines) + "\n\nfitted: " + json.dumps(full) + "\n", encoding="utf-8")
    if args.pool and n_new:
        pool = [json.loads(l) for l in ev.POOL.open(encoding="utf-8")]
        for r in pool:
            r["product_ids"] = sorted(set(r["product_ids"]) | new.get(r["id"], set()), key=int)
        with ev.POOL.open("w", encoding="utf-8") as f:
            for r in pool:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"added to {ev.POOL}")


if __name__ == "__main__":
    main()
