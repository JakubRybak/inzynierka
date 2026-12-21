import sys
import unittest
from pathlib import Path

import numpy as np

TESTS = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS), str(TESTS.parent), str(TESTS.parents[1] / "ranking")]
import parser_adapter as pa
from engine import SearchEngine
from test_conditions import P


class Counter:
    def __init__(self, f):
        self.f, self.n = f, 0

    def __call__(self, *a):
        self.n += 1
        return self.f(*a)


def fake_parse(q):
    if "shoes" in q:
        return {"category": None, "filters": []}
    return {"category": "Dresses" if "dress" in q else "Jeans", "filters": []}


def engine(parser=None):
    products = [dict(p, name=f"Product {p['product_id']}", images=[f"images/train/{p['product_id']}/x.png"]) for p in P]
    rng = np.random.default_rng(0)
    T = rng.normal(size=(len(products), 8)).astype(np.float32)
    I = rng.normal(size=(len(products), 8)).astype(np.float32)
    parser = parser or pa.Parser("test", Counter(fake_parse))
    embedder = Counter(lambda text: rng.normal(size=8).astype(np.float32))
    e = SearchEngine(products, T / np.linalg.norm(T, axis=1, keepdims=True),
                     I / np.linalg.norm(I, axis=1, keepdims=True), parser, embedder)
    return e, embedder


class Search(unittest.TestCase):
    def test_parser_and_api_called_every_time(self):
        e, embedder = engine()
        a = e.search("black jeans", "hybrid")
        b = e.search("black jeans", "hybrid")
        self.assertEqual(e.parser.function.n, 2)
        self.assertEqual(embedder.n, 4)
        self.assertEqual(a["counts"]["candidates"], 2)
        self.assertIn("query_embedding_ms", b["timings"])

    def test_out_of_catalog_skips_ranking(self):
        # the query embeddings start together with the parser, before it tells the query is out of the catalog
        e, embedder = engine()
        d = e.search("red shoes")
        self.assertEqual((d["match"], d["results"]), ("out_of_catalog", []))
        self.assertNotIn("ranking_ms", d["timings"])
        self.assertIn("parsing_ms", d["timings"])
        self.assertNotIn("filtering_ms", d["timings"])

    def test_manual_filters_skip_the_parser(self):
        e, embedder = engine()
        manual = {"category": "Jeans", "filters": [{"feature": "fit", "operator": "in", "values": ["Slim"]}]}
        d = e.search("", "hybrid", manual)
        self.assertEqual((e.parser.function.n, embedder.n, d["counts"]["candidates"]), (0, 0, 1))
        self.assertNotIn("parsing_ms", d["timings"])
        e.search("slim jeans", "hybrid", manual)
        self.assertEqual((e.parser.function.n, embedder.n), (0, 2))

    def test_no_match_gives_no_results(self):
        e, _ = engine()
        d = e.search("", "hybrid", {"category": "Dresses", "filters": [{"feature": "colors", "operator": "contains_any",
                                                                         "values": ["White"]}]})
        self.assertEqual((d["match"], d["results"]), ("none", []))

    def test_ranking_uses_the_full_query(self):
        calls = []
        e, embedder = engine(pa.Parser("test", lambda q: {"category": "Dresses", "filters": [], "residual": "for a wedding"}))
        embedder.f = lambda text: calls.append(text) or np.ones(8, np.float32)
        e.search("black dress for a wedding", "hybrid")
        self.assertEqual(sorted(calls), ["black dress for a wedding",
                                         "task: search result | query: black dress for a wedding"])

    def test_the_query_is_embedded_for_the_descriptions_and_the_images(self):
        e, embedder = engine()
        e.search("jeans", "hybrid")
        self.assertEqual(embedder.n, 2)

    def test_parser_error_is_reported_with_timings(self):
        def broken(q):
            raise RuntimeError("parser is down")
        e, _ = engine(pa.Parser("broken", broken))
        d = e.search("anything")
        self.assertEqual(d["error"]["stage"], "parsing")
        self.assertIn("parser is down", d["error"]["message"])
        self.assertIn("parsing_ms", d["timings"])

if __name__ == "__main__":
    unittest.main()
