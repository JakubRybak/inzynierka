"""Offline checks for the two two-stage representations."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments.query_parsing.benchmark.dataset import load_dataset_rows
from experiments.query_parsing.benchmark.run import run_benchmark
from experiments.query_parsing.clients.jev import JevCallResult
from experiments.query_parsing.clients.llm import (
    CerebrasClient, InvalidModelResponse, build_full_system_prompt, build_open_system_prompt,
)
from experiments.query_parsing.core.catalog import build_cerebras_open_schema, load_query_catalog, validate_response
from experiments.query_parsing.core.feature_output import build_feature_schema, feature_example, normalize_features
from experiments.query_parsing.core.few_shots import PER_CATEGORY_FEW_SHOTS


class FeatureOutputTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_query_catalog()
        self.category = "T-shirts"
        self.raw = feature_example({"filters": [], "residual": []}, self.catalog[self.category])

    def test_examples_and_shared_open_rules_for_every_category(self):
        for category, features in self.catalog.items():
            schema = build_feature_schema(category, self.catalog)
            self.assertEqual(list(schema["properties"]["closed_features"]["properties"]), list(features))
            for key, field in build_cerebras_open_schema()["properties"].items():
                self.assertEqual(schema["properties"][key], field)
            prompt = build_full_system_prompt(category, self.catalog, feature_based=True)
            opened = build_open_system_prompt(category, self.catalog)
            self.assertEqual(prompt.split("BRAND & PRICE RULES")[1].split("FEW-SHOT")[0],
                             opened.split("BRAND & PRICE RULES")[1].split("FEW-SHOT")[0])
            for example in PER_CATEGORY_FEW_SHOTS[category]:
                raw = feature_example(example["output"], features)
                self.assertIn(json.dumps(raw, ensure_ascii=False), prompt)
                parsed = normalize_features(raw, category, self.catalog)
                expected = validate_response(example["output"], category, self.catalog)
                self.assertCountEqual(parsed["filters"], expected["filters"])
                self.assertEqual(parsed["residual"], expected["residual"])

    def test_optional_features_with_required_inner_fields(self):
        schema = build_feature_schema(self.category, self.catalog)
        self.assertEqual(schema["required"], ["closed_features", "filters", "residual"])
        closed = schema["properties"]["closed_features"]
        self.assertEqual(closed["required"], [])
        self.assertFalse(closed["additionalProperties"])
        self.assertEqual(closed["properties"]["colors"]["required"], ["requested", "excluded", "relation"])
        self.assertEqual(closed["properties"]["fit"]["required"], ["requested", "excluded"])
        self.assertEqual(self.raw["closed_features"], {})
        self.assertEqual(normalize_features(self.raw, self.category, self.catalog)["filters"], [])
        self.raw["closed_features"] = {"colors": dict(requested=["Black"], excluded=[], relation="contains_exactly")}
        parsed = normalize_features(self.raw, self.category, self.catalog)
        self.assertEqual(feature_example(parsed, self.catalog[self.category]), self.raw)

    def test_empty_lists_are_equivalent_to_omitting_the_feature(self):
        closed = self.raw["closed_features"]
        closed["colors"] = dict(requested=["Black"], excluded=[], relation="contains_exactly")
        expected = normalize_features(self.raw, self.category, self.catalog)
        closed["fit"] = dict(requested=[], excluded=[])
        for relation in (None, "contains_any"):
            closed["main_composition"] = dict(requested=[], excluded=[], relation=relation)
            self.assertEqual(normalize_features(self.raw, self.category, self.catalog), expected)

    def test_rejects_null_unknown_and_incomplete_features(self):
        for closed in ({"fit": None}, {"unknown": {}}, {"fit": {"requested": ["Slim"]}},
                       {"fit": {"requested": None, "excluded": []}},
                       {"colors": {"requested": ["Black"], "excluded": []}}):
            with self.subTest(closed=closed), self.assertRaises(ValueError):
                normalize_features(dict(self.raw, closed_features=closed), self.category, self.catalog)

    def test_positive_negative_and_singleton_normalization(self):
        self.raw["closed_features"].update(
            fit=dict(requested=["Slim"], excluded=["Oversized"]),
            colors=dict(requested=["Black"], excluded=["Red"], relation="contains_only_one_of"),
            main_composition=dict(requested=[], excluded=["Wool"], relation=None),
        )
        parsed = normalize_features(self.raw, self.category, self.catalog)
        self.assertCountEqual([c["operator"] for c in parsed["filters"]],
                              ["in", "not_in", "contains_exactly", "contains_none", "contains_none"])

    def test_conflicts_duplicates_and_wrong_relation_are_invalid(self):
        client = CerebrasClient(model="gpt-oss-120b", reasoning_effort="low", api_key="offline")
        for requested, excluded, relation in [
            (["Black"], ["Black"], "contains_exactly"),
            (["Black", "Black"], [], "contains_exactly"),
            (["Black"], [], "contains_any"),
            ([], ["Red"], "contains_exactly"),
        ]:
            self.raw["closed_features"]["colors"] = dict(requested=requested, excluded=excluded, relation=relation)
            with patch.object(client, "_post_structured", return_value=(self.raw, 0.1, {})):
                with self.assertRaises(InvalidModelResponse):
                    client.extract_features("black tee", self.category, self.catalog)

    def test_shared_classification_separate_results_and_resume(self):
        loader = patch("experiments.query_parsing.benchmark.run.load_dataset_rows", return_value=load_dataset_rows()[:1])
        loader.start()
        self.addCleanup(loader.stop)
        with TemporaryDirectory() as folder, patch("experiments.query_parsing.benchmark.run.JevClient") as jev, \
                patch.object(CerebrasClient, "warmup_full"), patch.object(CerebrasClient, "_post_structured") as post, \
                patch("experiments.query_parsing.clients.llm.load_cerebras_key", return_value="offline"):
            jev.return_value.warmup.return_value = 0.1
            jev.return_value.call.return_value = JevCallResult(
                answers={"category": {"choice": self.category}}, latency_seconds=0.1, cost_usd=0, usage={})
            post.side_effect = [(self.raw, 0.1, {}), ({"filters": [], "residual": []}, 0.1, {})]
            target = Path(folder) / "results.json"
            configs = ["two_stage_gpt_oss", "two_stage_loose_gpt_oss"]
            for _ in range(2):
                state = run_benchmark(configs=configs, output_path=target)
                self.assertEqual(set(state["queries"][0]["stages"]), {"category", *configs})
            self.assertEqual(jev.return_value.call.call_count, 1)
            self.assertEqual(post.call_count, 2)
            self.assertEqual(["closed_features" in call.args[-1]["properties"] for call in post.call_args_list],
                             [True, False])
            del state["schema_version"]
            target.write_text(json.dumps(state))
            with self.assertRaisesRegex(ValueError, "Legacy"):
                run_benchmark(configs=configs, output_path=target)
