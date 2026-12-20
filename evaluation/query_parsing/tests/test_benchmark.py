"""Offline regression checks for the fixed Jev and Qwen evaluation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from evaluation.query_parsing.benchmark import run
from evaluation.query_parsing.benchmark.evaluate import canonicalize_clause, canonicalize_filters, summarize_latencies
from evaluation.query_parsing.run import BASE


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "checkpoint.json"
        self.data = BASE / "benchmark" / "test_100_seed42.csv"

    def evaluate(self):
        return run.run_benchmark(dataset_path=self.data, output_path=self.output, budget_usd=1.)

    def test_current_sample_replays_without_clients(self):
        rows = run.load_dataset_rows(self.data)
        queries = []
        for i, row in enumerate(rows):
            expected = row["expected"]
            timing = dict(latency_seconds=0.1, cost_usd=0.001)
            stages = {"category": dict(category=expected["category"], **timing)}
            if expected["category"] is not None:
                stages["two_stage_loose_qwen"] = dict(filters=expected["filters"], residual=expected["residual"], **timing)
            queries.append(dict(index=i, query=row["query"], expected=expected, stages=stages))
        self.output.write_text(json.dumps(dict(queries=queries, selected_configs=["two_stage_loose_qwen"])))
        with patch.object(run, "JevClient", side_effect=AssertionError), patch.object(
            run, "CerebrasClient", side_effect=AssertionError
        ):
            saved = self.evaluate()
            self.assertEqual(saved["summaries"]["two_stage_loose_qwen"]["full_query_exact"], len(rows))
            self.assertEqual(self.evaluate(), saved)
            saved["queries"][0]["expected"] = {}
            self.output.write_text(json.dumps(saved))
            with self.assertRaisesRegex(ValueError, "Checkpoint"):
                self.evaluate()

    def test_outside_and_invalid_response_are_checkpointed(self):
        rows = [dict(query=q, language="en", source="fixture",
                     expected=dict(category=None, filters=[], residual=[]))
                for q in ("outside fixture", "inside fixture")]
        with patch.object(run, "load_dataset_rows", return_value=rows), patch.object(
            run, "JevClient"
        ) as jev, patch.object(run, "CerebrasClient") as qwen:
            jev.return_value.call.side_effect = [
                SimpleNamespace(answers={"category": {"choice": choice}},
                                latency_seconds=0.1, cost_usd=0.001)
                for choice in ("outside", "T-shirts")
            ]
            qwen.return_value.extract_full.side_effect = run.InvalidModelResponse(
                "invalid", "bad response", 0.2
            )
            state = self.evaluate()
            self.assertEqual(state["selected_configs"], ["two_stage_loose_qwen"])
            self.assertNotIn("two_stage_loose_qwen", state["queries"][0]["stages"])
            self.assertEqual(state["summaries"]["two_stage_loose_qwen"]["admissibility"]["invalid"], 1)
            self.assertEqual(self.evaluate(), state)
            self.assertEqual(jev.return_value.call.call_count, 2)
            qwen.return_value.extract_full.assert_called_once()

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
