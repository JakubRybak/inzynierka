import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from experiments.query_parsing.benchmark.dataset import load_dataset_rows
from experiments.query_parsing.benchmark.run import run_benchmark
from experiments.query_parsing.clients.jev import category_payload
from experiments.query_parsing.clients.llm import CerebrasClient, build_single_system_prompt
from experiments.query_parsing.core.catalog import load_query_catalog
from experiments.query_parsing.parser import QueryParser


class SingleExtractionTests(unittest.TestCase):
    def test_prompt_covers_every_category_and_definition(self):
        catalog = load_query_catalog()
        prompt = build_single_system_prompt(catalog)
        for category, features in catalog.items():
            self.assertIn(category, prompt)
            for spec in features.values():
                self.assertIn(spec["definition"], prompt)

    def test_single_stage_section_order(self):
        prompt = build_single_system_prompt(load_query_catalog())
        sections = [
            "CATEGORY DEFINITIONS", "CATEGORY CLASSIFICATION EXAMPLES",
            "Return exactly category, filters and residual.", "FILTER RULES FOR THE SELECTED CATEGORY",
            "FEATURE DEFINITIONS", "RESIDUAL RULES FOR THE SELECTED CATEGORY", "EXTRACTION EXAMPLES",
        ]
        positions = [prompt.index(section) for section in sections]
        self.assertEqual(positions, sorted(positions))

    def test_feature_residuals_appear_once_in_residual_only(self):
        from experiments.query_parsing.clients.llm import _residual_instructions

        catalog = load_query_catalog()
        prompt = build_single_system_prompt(catalog)
        residual = prompt.split("RESIDUAL RULES FOR THE SELECTED CATEGORY")[1].split("EXTRACTION EXAMPLES")[0]
        for category, features in catalog.items():
            for rule in _residual_instructions(category, features):
                rule = f"- {rule}"
                self.assertIn(rule, residual)
                self.assertEqual(prompt.count(rule), 1)

    def test_single_stage_schema_enforces_operator_groups(self):
        from experiments.query_parsing.core.catalog import build_cerebras_single_schema

        catalog = load_query_catalog()
        schema = build_cerebras_single_schema(catalog)
        clauses = schema["properties"]["filters"]["items"]["anyOf"]
        for features in catalog.values():
            for feature, spec in features.items():
                self.assertTrue(any(
                    feature in branch["properties"]["feature"]["enum"]
                    and spec["operators"] == branch["properties"]["operator"]["enum"]
                    for branch in clauses
                ))
        for branch in clauses:
            props = branch["properties"]
            if "colors" in props["feature"]["enum"]:
                self.assertNotIn("contains_any", props["operator"]["enum"])

    def test_single_stage_limits_values_per_feature_and_operator_group(self):
        from experiments.query_parsing.core.catalog import build_cerebras_single_schema

        catalog = load_query_catalog()
        schema = build_cerebras_single_schema(catalog)
        clauses = schema["properties"]["filters"]["items"]["anyOf"]
        for branch in clauses:
            props = branch["properties"]
            feature, = props["feature"]["enum"]
            if feature == "price":
                self.assertEqual(props["value"], {"type": "number"})
                continue
            items = props["values"]["items"]
            if feature == "brand":
                self.assertEqual(items, {"type": "string"})
                continue
            expected = {
                value for features in catalog.values() if feature in features
                if features[feature]["operators"] == props["operator"]["enum"]
                for value in features[feature]["values"]
            }
            self.assertTrue(expected)
            self.assertEqual(items["enum"], sorted(expected))

    def test_same_classification_examples_as_jev(self):
        examples = category_payload("test")["state"]["EXAMPLES_NOT_CURRENT_QUERY"]
        prompt = build_single_system_prompt(load_query_catalog())
        self.assertIn(json.dumps(examples, ensure_ascii=False), prompt)

    def test_one_call_and_no_jev(self):
        parser = QueryParser()
        with patch.object(parser, "_get_jev", side_effect=AssertionError), patch.object(
            CerebrasClient, "_post_structured"
        ) as post, patch.dict("os.environ", {"CEREBRAS_API_KEY": "test"}):
            for name in ("single_stage_qwen", "single_stage_gpt_oss"):
                post.return_value = ({"category": "Dresses", "filters": [], "residual": ["for work"]}, 0.5, {})
                result = parser.parse("dress for work", name, include_meta=True)
                self.assertEqual(result["residual"], ["for work"])
                self.assertEqual(result["_meta"]["total_latency_seconds"], 0.5)
            self.assertEqual(post.call_count, 2)

    def test_invalid_response_is_saved_and_resume_does_not_repeat_it(self):
        loader = patch("experiments.query_parsing.benchmark.run.load_dataset_rows", return_value=load_dataset_rows()[:2])
        loader.start()
        self.addCleanup(loader.stop)
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"CEREBRAS_API_KEY": "test"}), patch.object(
            CerebrasClient, "_post_structured"
        ) as post:
            post.return_value = ({"category": "outside", "filters": [], "residual": ["invalid"]}, 0.5, {})
            path = Path(tmp) / "result.json"
            for _ in range(2):
                result = run_benchmark(configs=["single_stage_qwen"], output_path=path)
                self.assertNotIn("summaries", result)
                self.assertNotIn("summaries", json.loads(path.read_text()))
                self.assertEqual(len(result["queries"]), 2)
                for query in result["queries"]:
                    stage = query["stages"]["single_stage_qwen"]
                    self.assertEqual(stage["status"], "invalid_response")
                    self.assertEqual(stage["raw_response"]["residual"], ["invalid"])
                    self.assertIn("Outside", stage["error"])
            self.assertEqual(post.call_count, 2)

    def test_changed_dataset_requires_fresh_before_overwriting_checkpoint(self):
        rows = load_dataset_rows()[:1]
        with tempfile.TemporaryDirectory() as tmp, patch(
            "experiments.query_parsing.benchmark.run.load_dataset_rows", return_value=rows
        ), patch("experiments.query_parsing.benchmark.run.CerebrasClient") as client:
            path = Path(tmp) / "run.json"
            client.return_value.extract_single.return_value.parsed = {"category": None, "filters": [], "residual": []}
            call = client.return_value.extract_single.return_value
            call.latency_seconds, call.cost_usd, call.metrics = 0.1, 0.001, {}
            options = dict(configs=["single_stage_qwen"], output_path=path)
            run_benchmark(**options)
            original = path.read_bytes()
            rows[0]["expected"] = {"category": None, "filters": [], "residual": []}
            with self.assertRaisesRegex(ValueError, "--fresh"):
                run_benchmark(**options)
            self.assertEqual(path.read_bytes(), original)
            client.return_value.extract_single.assert_called_once()
            run_benchmark(**options, fresh=True)
            self.assertNotEqual(path.read_bytes(), original)
            self.assertFalse(path.with_suffix(".json.tmp").exists())

    def test_single_only_benchmark_and_resume(self):
        loader = patch("experiments.query_parsing.benchmark.run.load_dataset_rows", return_value=load_dataset_rows()[:1])
        loader.start()
        self.addCleanup(loader.stop)
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"CEREBRAS_API_KEY": "test"}), patch(
            "experiments.query_parsing.benchmark.run.JevClient", side_effect=AssertionError
        ), patch.object(CerebrasClient, "_post_structured") as post:
            post.side_effect = lambda *args: ({"category": "outside", "filters": [], "residual": []}, 0.5, {})
            configs = ["single_stage_qwen", "single_stage_gpt_oss"]
            for _ in range(2):
                result = run_benchmark(configs=configs, output_path=Path(tmp) / "run.json")
                self.assertNotIn("summaries", result)
                self.assertEqual(set(result["queries"][0]["stages"]), set(configs))
                if _ == 0:
                    checkpoint = dict(result, summaries={"old": {}})
                    (Path(tmp) / "run.json").write_text(json.dumps(checkpoint))
            self.assertEqual(post.call_count, 2)
