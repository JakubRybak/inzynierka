"""The scores of hybrid and of the sentence ranking: the part of the search engine that orders the candidates."""
import json
import time
from pathlib import Path

import numpy as np

import common

# detail 0.25: chosen on the dev queries of the benchmark (0.25, 0.5 and 1.0 measured); colour 1.0 is not measured
HYBRID = dict(concept=0.5, negation=1.0, colour=1.0, detail=0.25)
COLOUR_IMAGE_WEIGHT = 2.0
# the weights of the sentence ranking, fitted on the judge's grades of the dev queries
SENTENCE_WEIGHTS = common.RANKING_DATA / "sentence_weights.json"
SENTENCE_PARTS = ("description", "sentences", "image", "features", "concept", "phrase")
POSITIVE = {"in", "contains_any", "contains_all", "equals_set", "equals_any_set"}


def asks_colour(filters, routes):
    """A colour filter that requires a colour, or a residual phrase the phrase bank reads as a shade."""
    return any(f.get("feature") == "colors" and f.get("operator") in POSITIVE for f in filters) \
        or any(r["kind"] == "shade" and not r["skipped"] for r in routes)


def load_sentence_weights(path=SENTENCE_WEIGHTS):
    """{part: weight} of the sentence ranking, or None when the file is missing."""
    if not Path(path).exists():
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))["weights"]


def ms(t):
    return round((time.perf_counter() - t) * 1000, 1)


def _z(s, mask):
    if not mask.any():
        return np.zeros_like(s)
    return (s - s[mask].mean()) / (s[mask].std() + 1e-9)


def image_z(s_i, mask):
    """z-scores of the image similarity among the candidates with an image; the others come last."""
    z = _z(s_i, mask)
    z[~mask] = z[mask].min() - 1 if mask.any() else 0
    return z


class Ranker:
    """Hybrid and sentence scores of the candidates, from the embeddings, phrase bank and thread pool of the search
    engine (search_ui/server.py)."""

    def base_jobs(self, q, routes, jobs, variants, timings, out):
        """The query embeddings of the similarity of the whole query: of the query without its negated phrases when
        it has any (bank.base_query), from variants when started earlier, otherwise jobs."""
        base = self.bank.base_query(q, routes)
        if base is None:
            return jobs
        out["base_query"] = base
        return (variants or {}).get(base) or self.query_vectors(base, timings)

    def rank(self, q, ranking, cand, category, timings, out, jobs=None, prefetched=None, variants=None):
        """-> (score, description similarity, image similarity) of the candidates by hybrid or sentences. jobs: the
        query embeddings, when started earlier; prefetched: phrase embeddings started earlier (bank.prefetch);
        variants: {query without a negated span: its query embeddings}, started earlier (base_jobs)."""
        t = time.perf_counter()
        jobs = jobs or self.query_vectors(q, timings)
        if ranking == "sentences":
            columns, s_t, s_i = self.sentence_columns(jobs, q, cand, category, timings, out, t, prefetched, variants)
            w = self.sentence_weights
            out["_parts"] = {label: w[part] * column for part, label, column in columns if w.get(part)}
            names = dict(sentences="best sentences", concept="concepts of each phrase",
                         phrase="best sentence of each phrase")
            out["formula"] = " + ".join(f"{w[k]:.3g} × {names.get(k, k)}" for k in SENTENCE_PARTS if w.get(k)) \
                + "; a negated phrase counts with a minus"
            return sum(out["_parts"].values(), np.zeros(len(cand))), s_t, s_i
        terms, routes = dict(concept=[], negation=[], colour=[], detail=[]), []
        if self.bank is not None:
            terms, routes = self.bank.adjustments(out["parsed"]["residual"], cand, category, query=q,
                                                  prefetched=prefetched, stats=timings)
            out["bank"] = routes
            jobs = self.base_jobs(q, routes, jobs, variants, timings, out)
        timings["bank_ms"] = ms(t)
        out["image_weight"] = COLOUR_IMAGE_WEIGHT if asks_colour(out["parsed"]["filters"], routes) else 1.0
        parts = out["_parts"] = {}
        base, s_t, s_i = self.query_similarity(jobs, cand, timings, t, image_weight=out["image_weight"], parts=parts)
        columns = {k: iter(v) for k, v in terms.items()}
        for r in routes:
            if r.get("term"):
                sign = -1 if r["term"] == "negation" else 1
                parts[f"{r['term']} · {r['phrase']}"] = sign * self.weights[r["term"]] * next(columns[r["term"]])
        return self.combine(base, terms), s_t, s_i

    def sentence_columns(self, jobs, q, cand, category, timings, out, t, prefetched=None, variants=None):
        """The parts of the sentence ranking before their weights, [(part, label, column over the candidates)]:
        the z-scores of the similarity of the whole query to the description, to the two best sentences, to the
        image and to the feature text; and for every residual phrase its concept scores and its best sentence
        (bank.sentence_terms). -> (columns, description similarity, image similarity)."""
        terms, out["bank"] = self.bank.sentence_terms(out["parsed"]["residual"], cand, category, query=q,
                                                      prefetched=prefetched, stats=timings)
        timings["bank_ms"] = ms(t)
        jobs = self.base_jobs(q, out["bank"], jobs, variants, timings, out)
        v = {k: common.normalize(f.result()) for k, f in jobs.items()}
        timings["embedding_wait_ms"] = ms(t)
        s_t, s_i = self.T[cand] @ v["t"], self.I[cand] @ v["i"]
        everyone = np.ones(len(cand), bool)
        out["image_weight"] = 1.0
        columns = [("description", "description", _z(s_t, everyone)),
                   ("sentences", "sentences", _z(self.sentences.whole(v["t"], cand), everyone)),
                   ("image", "image", image_z(s_i, self.has_image[cand])),
                   ("features", "features", _z(self.F[cand] @ v["t"], everyone))]
        # a sentence term is shown around the mean of the candidates, like the z-scores; the order stays the same
        columns += [("concept", f"{term} · {phrase}", column) if term == "concept" else
                    ("phrase", f"{term} · {phrase}", column - column.mean()) for term, phrase, column in terms]
        return columns, s_t, s_i

    def combine(self, base, terms, weights=None):
        """Hybrid score: the similarity of the whole query plus the concept, colour and detail terms minus the
        negation terms."""
        w = weights or self.weights
        total = base - w["negation"] * sum(terms["negation"], np.zeros(len(base)))
        for kind in ("concept", "colour", "detail"):
            total = total + w.get(kind, 0.0) * sum(terms.get(kind, []), np.zeros(len(base)))
        return total

    def query_vectors(self, q, timings=None):
        """Starts the embeddings of the query: for the descriptions and feature texts (query format) and for the
        images (plain); the jobs never wait on other jobs of the pool. timings gets query_embedding_ms: from the start
        until the last embedding arrived."""
        start = time.perf_counter()
        jobs = dict(t=self.pool.submit(self.embedder, common.query_text(q)), i=self.pool.submit(self.embedder, q))
        if timings is not None:
            for f in jobs.values():
                f.add_done_callback(lambda _: timings.__setitem__(
                    "query_embedding_ms", max(timings.get("query_embedding_ms", 0), ms(start))))
        return jobs

    def query_similarity(self, jobs, cand, timings, t, image_weight=1.0, parts=None):
        """The similarity of the whole query in hybrid: the mean of the z-scores of its similarity to the description,
        the image and, when there are feature embeddings, the feature text, the image counting image_weight times.
        parts: a dict that gets the share of each. -> (score, description similarity, image similarity)."""
        v = {k: common.normalize(f.result()) for k, f in jobs.items()}
        timings["embedding_wait_ms"] = ms(t)
        s_t, s_i = self.T[cand] @ v["t"], self.I[cand] @ v["i"]
        everyone = np.ones(len(cand), bool)
        shares = {"description": _z(s_t, everyone), "image" + (f" ×{image_weight:g}" if image_weight != 1 else ""):
                  image_weight * image_z(s_i, self.has_image[cand])}
        if self.F is not None:
            shares["features"] = _z(self.F[cand] @ v["t"], everyone)
        shares = {k: x / (len(shares) - 1 + image_weight) for k, x in shares.items()}
        if parts is not None:
            parts.update(shares)
        return sum(shares.values()), s_t, s_i
