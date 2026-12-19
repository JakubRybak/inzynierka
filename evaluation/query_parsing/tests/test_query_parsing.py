"""Exercise both stages of the evaluation pipeline with offline clients."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evaluation.query_parsing.benchmark import run


class QueryParsingTests(unittest.TestCase):
    def parse_case(self, query, choice, filters, residual):
        expected = dict(category=None if choice == "outside" else choice,
                        filters=filters, residual=residual)
        row = dict(query=query, language="en", source="fixture", expected=expected)
        with TemporaryDirectory() as folder, patch.object(
            run, "load_dataset_rows", return_value=[row]
        ), patch.object(run, "JevClient") as jev, patch.object(run, "CerebrasClient") as qwen:
            jev.return_value.call.return_value = SimpleNamespace(
                answers={"category": {"choice": choice}}, latency_seconds=0.1, cost_usd=0.001
            )
            extract = qwen.return_value.extract_full
            extract.return_value = SimpleNamespace(
                parsed=dict(filters=filters, residual=residual), latency_seconds=0.2, cost_usd=0.002
            )
            state = run.run_benchmark(dataset_path=Path(folder) / "queries.csv",
                                      output_path=Path(folder) / "result.json", budget_usd=1.)
            jev.return_value.call.assert_called_once_with(run.category_payload(query))
            if choice == "outside":
                qwen.assert_not_called()
            else:
                extract.assert_called_once_with(query, choice, run.load_query_catalog())
            case = run.score_case(state["queries"][0])
            self.assertEqual(case["predicted"], expected)
            return case["predicted"], case

    def test_full_parser_passes_query_category_filters_and_residual(self):
        clauses = [
            {"feature": "colors", "operator": "contains_exactly", "values": ["Black"]},
            {"feature": "main_composition", "operator": "contains_exactly", "values": ["Cotton"]},
        ]
        result, _ = self.parse_case("black cotton t-shirt for a concert", "T-shirts", clauses, ["for a concert"])
        self.assertEqual(result, {"category": "T-shirts", "filters": clauses, "residual": ["for a concert"]})

    def test_outside_category_does_not_create_or_call_qwen(self):
        result, meta = self.parse_case("phone charger", "outside", [], [])
        self.assertEqual(result, {"category": None, "filters": [], "residual": []})
        self.assertEqual(meta["total_latency_seconds"], 0.1)
        self.assertEqual(meta["total_cost_usd"], 0.001)

    def test_residual_only_response_keeps_empty_filters(self):
        result, _ = self.parse_case("T-shirt for a concert", "T-shirts", [], ["for a concert"])
        self.assertEqual(result, {"category": "T-shirts", "filters": [], "residual": ["for a concert"]})

    def test_negative_filter_reaches_final_result_without_sign_change(self):
        clauses = [{"feature": "main_composition", "operator": "contains_none", "values": ["Elastane"]}]
        for residual in ([], ["for hiking"]):
            with self.subTest(residual=residual):
                query = "T-shirt without elastane" + (" for hiking" if residual else "")
                result, _ = self.parse_case(query, "T-shirts", clauses, residual)
                self.assertEqual(result, {"category": "T-shirts", "filters": clauses, "residual": residual})

    def test_combined_cost_and_latency(self):
        _, meta = self.parse_case("T-shirt", "T-shirts", [], [])
        self.assertAlmostEqual(meta["total_latency_seconds"], 0.3)
        self.assertAlmostEqual(meta["total_cost_usd"], 0.003)
