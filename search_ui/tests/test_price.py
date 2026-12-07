"""Price boundary and search integration regressions (offline)."""
import copy
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "core"),
                str(Path(__file__).resolve().parents[2] / "ranking")]
import conditions
import parser_adapter
import server


def price(op, value):
    return {"feature": "price", "operator": op, "value": value}


def products():
    return [dict(product_id=str(i), category="T-shirts", section="Tops", name=f"Tee {i}",
                 images=[], features={"colors": ["Black" if i != 2 else "White"]}, msrpUSD=value)
            for i, value in enumerate([99.5, 100, 200, 200.01, 0, None, "", "bad", float("nan"), float("inf")])]


class PriceTests(unittest.TestCase):
    def setUp(self):
        self.products = [conditions.prepare_product(p) for p in products()]

    def test_numeric_boundaries_and_unknown_prices(self):
        for op, expected in [("lt", [0, 1]), ("lte", [0, 1, 2]), ("gt", [3]),
                             ("gte", [2, 3]), ("eq", [2])]:
            with self.subTest(op=op):
                self.assertEqual(conditions.filter_products(price(op, 200), self.products)["candidates"], expected)
        self.assertEqual(conditions.filter_products(None, self.products)["candidates"], list(range(10)))
        self.assertEqual(conditions.filter_products(price("eq", 0), self.products)["candidates"], [])

    def test_range_and_price_kept(self):
        raw = {"category": "T-shirts", "filters": [price("gte", 100), price("lt", 200)]}
        tree, warnings = conditions.canonicalize(parser_adapter.to_condition(raw), conditions.Vocabulary(self.products))
        self.assertFalse(warnings)
        self.assertEqual(conditions.filter_products(tree, self.products)["candidates"], [1])
        self.assertIn("price < 200", conditions.describe(tree))
        # An index with no known prices must not discard the condition and return everything.
        empty_prices = self.products[4:]
        tree, _ = conditions.canonicalize(tree, conditions.Vocabulary(empty_prices))
        self.assertEqual(conditions.filter_products(tree, empty_prices)["candidates"], [])

    def test_invalid_price_rejected(self):
        invalid = [price("lt", v) for v in ["200", True, None, -1, float("nan"), float("inf")]]
        invalid += [price("contains_any", 200), price("lt", 200) | {"values": ["200"]}]
        for f in invalid:
            with self.subTest(f=f), self.assertRaises(conditions.ConditionError):
                parser_adapter.to_condition({"category": "T-shirts", "filters": [f]})

    def test_search_and_manual_filters(self):
        filters = [{"feature": "colors", "operator": "contains_any", "values": ["Black"]}, price("lte", 100)]
        parsed = {"query": "black tee up to 100 euros", "category": "T-shirts", "filters": filters, "residual": []}
        vectors = np.ones((len(self.products), 4))
        engine = server.SearchEngine(copy.deepcopy(self.products), vectors, vectors,
                                     parser_adapter.Parser("test", lambda q: parsed), lambda q: np.ones(4))
        self.addCleanup(engine.pool.shutdown)
        result = engine.search("black tee up to 100 euros", "hybrid")
        self.assertNotIn("error", result)
        self.assertEqual([p["id"] for p in result["results"]], ["0", "1"])
        self.assertEqual(result["results"][0]["price"], "99.50 USD")
        self.assertIn("price", result["results"][0]["matched"])
        self.assertEqual(engine.product("0")["price"], "99.50 USD")
        numeric = next(f for f in engine.facets["T-shirts"] if f["feature"] == "price")
        self.assertEqual(numeric["kind"], "number")
        self.assertEqual(set(numeric["operators"]), {"lt", "lte", "gt", "gte", "eq"})
        manual = {"category": "T-shirts", "filters": [price("gte", 100), price("lt", 200)]}
        result = engine.search("", manual=manual)
        self.assertEqual([p["id"] for p in result["results"]], ["1"])
        self.assertEqual(result["parsed"]["filters"], manual["filters"])


if __name__ == "__main__":
    unittest.main()
