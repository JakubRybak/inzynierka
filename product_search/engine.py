"""Search engine: query -> parser -> filters -> ranking, with the time of every stage."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import threading
import time
import traceback

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ranking"))
import bank
import colours
import common
import concepts
import conditions
import database
import details
import hybrid
import jev_reranker
import parser_adapter

RANKINGS = ("hybrid", "hybrid_jev_vision")
DEFAULT_RANKING = "hybrid_jev_vision"


class SearchEngine(hybrid.Ranker):
    def __init__(self, products, T, I, parser, embedder, bank=None, F=None, reranker=None, db=None):
        """T, I, F: the embeddings of the descriptions, photos and feature texts, aligned with the products."""
        self.products, self.T, self.I, self.F = products, T, I, F
        self.has_image = np.linalg.norm(I, axis=1) > 0
        self.position = {p["product_id"]: i for i, p in enumerate(products)}
        self.parser, self.embedder, self.bank, self.weights = parser, embedder, bank, hybrid.HYBRID
        self.reranker = reranker or jev_reranker.JevReranker(image_dir=common.DATASET, timeout=15.0,
                                                             photo_cache=jev_reranker.PHOTO_CACHE)
        self.db, self.db_lock = db or database.create(products), threading.Lock()
        self.vocabulary = conditions.Vocabulary(self.db)
        self.pool = ThreadPoolExecutor(8)

    def search(self, q, ranking=DEFAULT_RANKING, manual=None):
        """manual: {"category", "filters", "residual"} in the parser format; when given, the parser is not called."""
        if ranking not in RANKINGS:
            raise ValueError(f"unknown ranking {ranking}, expected one of {', '.join(RANKINGS)}")
        start = time.perf_counter()
        timings = {}
        out = dict(query=q, ranking=ranking, timings=timings, counts=dict(index=len(self.products)), warnings=[])

        def finish(**fields):
            timings["total_ms"] = hybrid.ms(start)
            return out | fields

        def fail(stage, e):
            traceback.print_exc()
            return finish(error=dict(stage=stage, message=f"{type(e).__name__}: {str(e)[:500]}"))

        # the embeddings ranking will need start while the parser works: of the query, of its spans, which the
        # residual phrases usually are, and of the query without each span that could be a negated phrase
        jobs = self.query_vectors(q, timings) if q else None
        prefetched = self.bank.prefetch(q) if q and self.bank is not None and manual is None else None
        variants = {v: self.query_vectors(v) for v in bank.negation_variants(q)} \
            if q and self.bank is not None else None
        try:
            parse = self.parse(q, timings, out) if manual is None else manual
            out["parsed"] = dict(category=parse.get("category"),
                                 filters=parser_adapter.expand_price(parse.get("filters") or []),
                                 residual=parser_adapter.residual_list(parse.get("residual")))
            tree = parser_adapter.to_condition(parse)
        except parser_adapter.OutOfCatalog as e:
            out["counts"]["candidates"] = 0
            return finish(match="out_of_catalog", message=str(e), results=[])
        except Exception as e:
            return fail("parsing", e)

        t = time.perf_counter()
        tree, out["warnings"] = conditions.canonicalize(tree, self.vocabulary)
        with self.db_lock:  # one SQLite connection does not serve several threads at once
            ids = database.filter_products(tree, self.db)
        cand = np.array(sorted(self.position[i] for i in ids), dtype=int)
        timings["filtering_ms"] = hybrid.ms(t)
        out.update(condition=conditions.describe(tree), match="full" if len(cand) else "none")
        out["counts"]["candidates"] = len(cand)
        if not (len(cand) and q):
            return finish(results=[dict(id=self.products[i]["product_id"]) for i in cand])

        t = time.perf_counter()
        category, grades = out["parsed"]["category"], {}
        try:
            score, s_t, s_i, parts = self.rank(q, cand, category, timings, out, jobs, prefetched, variants)
        except Exception as e:
            return fail("ranking", e)
        order = np.argsort(-score, kind="stable")
        if ranking == "hybrid_jev_vision":
            order, grades = self.rerank(q, category, cand, score, order, timings, out)
        timings["ranking_ms"] = hybrid.ms(t)
        ids = [self.products[i]["product_id"] for i in cand]
        return finish(results=[dict(id=ids[j], score=round(float(score[j]), 4), score_text=round(float(s_t[j]), 4),
                                    score_image=round(float(s_i[j]), 4),
                                    parts={k: round(float(v[j]), 3) for k, v in parts.items()},
                                    rerank=grades.get(ids[j])) for j in order])

    def parse(self, q, timings, out):
        t = time.perf_counter()
        try:
            raw = self.parser(q)
        finally:
            timings["parsing_ms"] = hybrid.ms(t)
        out["parser_info"] = parser_adapter.parser_info(raw)
        return raw

    def rerank(self, q, category, cand, score, order, timings, out):
        """Jev's order of the first products, the rest behind them; without an answer of Jev the order stays.
        -> (order, {product_id: Jev's grade and the final score})"""
        t = time.perf_counter()
        top = order[:jev_reranker.DEPTH]
        products = [self.products[i] for i in cand[top]]
        try:
            ids, grades, out["rerank"] = self.reranker(q, category, products, score[top])
            photos = out["rerank"].get("images", len(top))
            if photos < len(top):
                out["warnings"].append(f"Jev received photos of {photos} of {len(top)} products and judged the others "
                                       "from the text only.")
            position = {p["product_id"]: j for p, j in zip(products, top)}
            order = np.concatenate(([position[i] for i in ids], order[len(top):]))
        except Exception as e:
            grades, error = {}, f"{type(e).__name__}: {str(e)[:200]}"
            out["rerank"] = dict(status="fallback", count=0, error=error)
            out["warnings"].append(f"Jev is unavailable, showing the hybrid ranking. {error}")
        timings["rerank_ms"] = hybrid.ms(t)
        return order, grades


def load_product_embeddings(products, meta):
    """Embeddings of the descriptions and of the 1024 px photos, aligned with the products."""
    _, text, _ = common.load_embeddings(meta["embeddings"])
    stored = pd.read_parquet(common.ENHANCED_IMAGE_EMBEDDINGS, columns=["product_id", "embedding"])
    image = dict(zip(stored["product_id"], stored["embedding"]))
    missing = [p["product_id"] for p in products if p["product_id"] not in text or p["product_id"] not in image]
    if missing:
        raise SystemExit(f"No embeddings for {len(missing)} products, e.g. {missing[:3]}")
    return [common.normalize(np.stack([np.asarray(vectors[p["product_id"]], np.float32) for p in products]))
            for vectors in (text, image)]


def load_feature_embeddings(products, folder=common.DATA):
    """Embeddings of the feature texts, aligned with the products."""
    stored = np.load(folder / common.FEATURE_VECTORS)
    position = {i: k for k, i in enumerate(stored["ids"].tolist())}
    if any(p["product_id"] not in position for p in products):
        raise SystemExit("The feature embeddings do not match the index; rerun prepare.py")
    return stored["vectors"][[position[p["product_id"]] for p in products]]


def load_engine(parser=None, embedder=None, folder=common.DATA):
    """The engine over the index and the data of prepare.py; by default with the real parser and embeddings (paid)."""
    products, meta = common.load_index(folder)
    rows, stored = bank.load_rows(), np.load(folder / bank.VECTORS)
    colour_data, detail_data = colours.load(products, folder), details.load(products, folder)
    db = database.connect(folder / database.FILE)
    if {i for i, in db.execute("select product_id from products")} != {p["product_id"] for p in products} \
            or stored["phrases"].tolist() != [r["phrase"] for r in rows] or colour_data is None or detail_data is None:
        raise SystemExit("The index does not match the ranking data; rerun prepare.py")
    T, I = load_product_embeddings(products, meta)
    embedder = embedder or common.QueryEmbedder(meta["model"], meta["dim"])
    concept_ids, concept_vectors = concepts.load(folder, meta)
    ranker = bank.BankRanker(products, T, I, meta["dataset"], rows, stored["vectors"], embedder,
                             concepts.scored_concepts(meta["concepts"]), concept_ids, concept_vectors,
                             colour_data, detail_data)
    return SearchEngine(products, T, I, parser or parser_adapter.load_parser("llm"), embedder, ranker,
                        load_feature_embeddings(products, folder), db=db)
