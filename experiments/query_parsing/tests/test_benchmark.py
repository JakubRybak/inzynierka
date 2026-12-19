import unittest

from experiments.query_parsing.benchmark import canonicalize_clause, canonicalize_filters, summarize_latencies


class BenchmarkTests(unittest.TestCase):
    def test_evaluation_equivalence_and_metrics(self) -> None:
        c1 = canonicalize_clause({"feature": "colors", "operator": "contains_only_one_of", "values": ["Black"]})
        c2 = canonicalize_clause({"feature": "colors", "operator": "contains_exactly", "values": ["Black"]})
        self.assertEqual(c1, c2)

        colors = {"feature": "colors", "values": ["Black", "White"]}
        together = canonicalize_clause(dict(colors, operator="contains_exactly"))
        alternatives = canonicalize_clause(dict(colors, operator="contains_only_one_of"))
        self.assertNotEqual(together, alternatives)
        self.assertNotEqual(alternatives, canonicalize_clause(dict(colors, operator="contains_any")))

        b1 = canonicalize_filters([{"feature": "brand", "operator": "in", "values": ["adidas"]}])
        b2 = canonicalize_filters([{"feature": "brand", "operator": "in", "values": ["Adidas"]}])
        self.assertEqual(b1, b2)

        lat = summarize_latencies([0.5, 0.6, 0.8, 1.1])
        self.assertEqual(lat["under_0_7s"], 2)
        self.assertEqual(lat["under_1_0s"], 3)
