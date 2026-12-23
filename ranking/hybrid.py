"""Hybrid scores: the part of the search engine that orders the candidates."""
import time

import numpy as np

import common

# detail 0.25: chosen on the dev queries of the benchmark (0.25, 0.5 and 1.0 measured)
HYBRID = dict(concept=0.5, negation=1.0, colour=1.0, detail=0.25)
COLOUR_IMAGE_WEIGHT = 2.0
POSITIVE = {"in", "contains_any", "contains_all", "contains_exactly", "contains_only_one_of"}


def asks_colour(filters, routes):
    """A colour filter that requires a colour, or a residual phrase the phrase bank reads as a shade."""
    return any(f.get("feature") == "colors" and f.get("operator") in POSITIVE for f in filters) \
        or any(r["kind"] == "shade" and not r["skipped"] for r in routes)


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
    """Hybrid scores of the candidates, from the embeddings, phrase bank and thread pool of the search engine."""

    def base_jobs(self, q, routes, jobs, variants, timings, out):
        """The query embeddings of the similarity of the whole query: of the query without its negated phrases when
        it has any (bank.base_query), from variants when started earlier, otherwise jobs."""
        base = self.bank.base_query(q, routes)
        if base is None:
            return jobs
        out["base_query"] = base
        return (variants or {}).get(base) or self.query_vectors(base, timings)

    def rank(self, q, cand, category, timings, out, jobs=None, prefetched=None, variants=None):
        """-> (score, description similarity, image similarity, {name: part of the score}) of the candidates."""
        t = time.perf_counter()
        jobs = jobs or self.query_vectors(q, timings)
        terms, routes = dict(concept=[], negation=[], colour=[], detail=[]), []
        if self.bank is not None:
            terms, routes = self.bank.adjustments(out["parsed"]["residual"], cand, category, query=q,
                                                  prefetched=prefetched, stats=timings)
            out["bank"] = routes
            jobs = self.base_jobs(q, routes, jobs, variants, timings, out)
        timings["bank_ms"] = ms(t)
        out["image_weight"] = COLOUR_IMAGE_WEIGHT if asks_colour(out["parsed"]["filters"], routes) else 1.0
        parts = {}
        base, s_t, s_i = self.query_similarity(jobs, cand, timings, t, image_weight=out["image_weight"], parts=parts)
        columns = {k: iter(v) for k, v in terms.items()}
        for r in routes:
            if r.get("term"):
                sign = -1 if r["term"] == "negation" else 1
                parts[f"{r['term']} · {r['phrase']}"] = sign * self.weights[r["term"]] * next(columns[r["term"]])
        return self.combine(base, terms), s_t, s_i, parts

    def combine(self, base, terms, weights=None):
        """Hybrid score: the similarity of the whole query plus the concept, colour and detail terms minus the
        negation terms."""
        w = weights or self.weights
        total = base - w["negation"] * sum(terms["negation"], np.zeros(len(base)))
        for kind in ("concept", "colour", "detail"):
            total = total + w.get(kind, 0.0) * sum(terms.get(kind, []), np.zeros(len(base)))
        return total

    def query_vectors(self, q, timings=None):
        """Starts the embeddings of the query for the descriptions and feature texts and for the images."""
        start = time.perf_counter()
        jobs = dict(t=self.pool.submit(self.embedder, common.query_text(q)), i=self.pool.submit(self.embedder, q))
        if timings is not None:
            for f in jobs.values():
                f.add_done_callback(lambda _: timings.__setitem__(
                    "query_embedding_ms", max(timings.get("query_embedding_ms", 0), ms(start))))
        return jobs

    def query_similarity(self, jobs, cand, timings, t, image_weight=1.0, parts=None):
        """Mean z-score of the query's similarity to the description, image and feature text."""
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
