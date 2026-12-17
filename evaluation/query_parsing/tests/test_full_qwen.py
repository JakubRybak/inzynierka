"""Offline regression checks for the fixed Jev and Qwen evaluation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ..benchmark import run
from ..run import BASE


class FullQwenTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name) / "checkpoint.json"
        self.data = BASE / "benchmark" / "test_100_seed42.csv"

    def evaluate(self):
        return run.run_benchmark(dataset_path=self.data, output_path=self.output, budget_usd=1.)

    def test_published_results_replay_without_clients(self):
        saved = json.loads((BASE / "results/evaluation_100.json").read_text())
        self.output.write_text(json.dumps({**saved, "summaries": {}}))
        with patch.object(run, "JevClient", side_effect=AssertionError), patch.object(
            run, "CerebrasClient", side_effect=AssertionError
        ):
            self.assertEqual(self.evaluate(), saved)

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
            self.assertEqual(state["selected_configs"], ["full_qwen"])
            self.assertNotIn("full_qwen", state["queries"][0]["stages"])
            self.assertEqual(state["summaries"]["full_qwen"]["admissibility"]["invalid"], 1)
            self.assertEqual(self.evaluate(), state)
            self.assertEqual(jev.return_value.call.call_count, 2)
            qwen.return_value.extract_full.assert_called_once()
