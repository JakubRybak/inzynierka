import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS), str(TESTS.parent), str(TESTS.parents[1] / "ranking")]
import conditions as c
import database
import parser_adapter as pa
from test_conditions import product


def parsed(category, *filters, residual=""):
    return {"query": "q", "category": category, "residual": residual,
            "filters": [{"feature": f, "operator": op, "values": list(v)} for f, op, v in filters]}


class ToCondition(unittest.TestCase):
    def test_operators(self):
        tree = pa.to_condition(parsed("Jeans",
                                      ("colors", "contains_any", ["Black", "Blue"]),
                                      ("fit", "not_in", ["Slim"]),
                                      ("colors", "contains_all", ["Black", "White"]),
                                      ("main_composition", "contains_exactly", ["Cotton"]),
                                      ("main_composition", "contains_none", ["Polyester"]),
                                      ("brand", "in", ["Acne Studios"])))
        self.assertEqual(tree["args"], [
            {"feature": "category", "values": ["Jeans"]},
            {"feature": "colors", "values": ["Black", "Blue"]},
            {"op": "not", "arg": {"feature": "fit", "values": ["Slim"]}},
            {"feature": "colors", "values": ["Black", "White"], "match": "all"},
            {"feature": "main_composition", "values": ["Cotton"], "match": "exact"},
            {"op": "not", "arg": {"feature": "main_composition", "values": ["Polyester"]}},
            {"feature": "brand", "values": ["Acne Studios"]}])

    def test_category_only(self):
        self.assertEqual(pa.to_condition(parsed("Dresses", residual="for a wedding")),
                         {"op": "and", "args": [{"feature": "category", "values": ["Dresses"]}]})

    def test_color_modes_distinguish_single_colors_from_the_exact_combination(self):
        colors = [["Black"], ["White"], ["Black", "White"], ["Black", "Red"], []]
        db = database.create([product(str(i), "Dresses", "Dresses", dict(colors=values)) for i, values in enumerate(colors)])
        for operator, expected in (("contains_only_one_of", {"0", "1"}), ("contains_exactly", {"2"})):
            with self.subTest(operator=operator):
                tree = pa.to_condition(parsed("Dresses", ("colors", operator, ["black", "White"])))
                self.assertEqual(database.filter_products(tree, db), expected)

    def test_one_material_excludes_blends(self):
        materials = [{"Cotton": 100}, {"Linen": 100}, {"Cotton": 55, "Linen": 45}, {"Wool": 100}]
        db = database.create([product(str(i), "Dresses", "Dresses", dict(main_composition=m))
                              for i, m in enumerate(materials)])
        tree = pa.to_condition(parsed("Dresses", ("main_composition", "contains_only_one_of", ["Cotton", "Linen"])))
        self.assertEqual(database.filter_products(tree, db), {"0", "1"})

    def test_single_value_alternatives_reject_empty_or_wrong_features(self):
        for feature, values in (("colors", []), ("brand", ["Acne Studios"]), ("colors", [None])):
            with self.subTest(feature=feature, values=values), self.assertRaises(c.ConditionError):
                pa.to_condition(parsed("Dresses", (feature, "contains_only_one_of", values)))

    def test_out_of_catalog(self):
        with self.assertRaises(pa.OutOfCatalog):
            pa.to_condition(parsed(None, residual="blue skinny jeans"))

    def test_bad_format(self):
        for bad in [None, ["Jeans"], {"filters": []}, parsed("Jeans", ("fit", "gte", ["Slim"])),
                    parsed("Jeans", ("fit", "in", []))]:
            with self.assertRaises(c.ConditionError, msg=bad):
                pa.to_condition(bad)

    def test_parser_info(self):
        raw = parsed("Dresses", residual="for a wedding") | {"step1_latency_seconds": 0.7, "step2_latency_seconds": 1.1,
                                                             "metadata": {"estimated_cost_usd": 0.002}}
        i = pa.parser_info(raw)
        self.assertEqual((i["category"], i["residual"], i["step2_s"], i["cost_usd"]), ("Dresses", ["for a wedding"], 1.1, 0.002))


class LoadParser(unittest.TestCase):
    def test_module_function(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "test_parser_module.py").write_text(
                'NAME = "test"\ndef parse(q):\n    return {"category": q.title(), "filters": []}\n', encoding="utf-8")
            sys.path.insert(0, d)
            try:
                p = pa.load_parser("test_parser_module:parse")
                self.assertEqual(p.name, "test")
                self.assertEqual(pa.to_condition(p("jeans"))["args"], [{"feature": "category", "values": ["Jeans"]}])
            finally:
                sys.path.remove(d)

    def test_bad_spec(self):
        with self.assertRaises(SystemExit):
            pa.load_parser("no_colon")


if __name__ == "__main__":
    unittest.main()
