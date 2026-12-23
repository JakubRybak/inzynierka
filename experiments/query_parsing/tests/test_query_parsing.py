"""Offline checks for parser configurations and stage orchestration."""

from __future__ import annotations

import unittest
from unittest.mock import Mock, patch

from experiments.query_parsing import (
    CONFIGS,
    QueryParser,
    parse_query,
    resolve_config_list,
    resolve_config_name,
)
from experiments.query_parsing.benchmark import required_stages_for_configs
from experiments.query_parsing.clients import JevCallResult, LLMCallResult
from experiments.query_parsing.core import load_query_catalog


class _FakeJevClient:
    def __init__(self, category_choice: str = "T-shirts") -> None:
        self.category_choice = category_choice
        self.calls = 0

    def call(self, payload: dict) -> JevCallResult:
        self.calls += 1
        if "category" in payload["questions"]:
            return JevCallResult(
                answers={"category": {"choice": self.category_choice}},
                latency_seconds=0.21,
                cost_usd=0.00012,
                usage={},
            )
        answers = {qid: {"choice": "not_specified"} for qid in payload["questions"]}
        for qid, qspec in payload["questions"].items():
            if qid.endswith("_relation"):
                answers[qid] = {"choice": next(iter(qspec["criteria"]))}
            elif "'Black'" in qspec.get("instructions", ""):
                answers[qid] = {"choice": "requested"}
        return JevCallResult(
            answers=answers,
            latency_seconds=0.31,
            cost_usd=0.00045,
            usage={},
        )


class _FakeLLMClient:
    def extract_full(self, query: str, category: str, catalog: dict) -> LLMCallResult:
        return LLMCallResult(
            parsed={
                "filters": [
                    {"feature": "colors", "operator": "contains_exactly", "values": ["Black"]},
                    {"feature": "brand", "operator": "in", "values": ["Nike"]},
                ],
                "residual": ["for gym"],
            },
            latency_seconds=0.45,
            cost_usd=0.0002,
            model="fake",
            usage={},
        )

    def extract_open(
        self, query: str, category: str, closed_filters: list, catalog: dict
    ) -> LLMCallResult:
        return LLMCallResult(
            parsed={
                "filters": [{"feature": "brand", "operator": "in", "values": ["Nike"]}],
                "residual": ["for gym"],
            },
            latency_seconds=0.38,
            cost_usd=0.00015,
            model="fake",
            usage={},
        )


class QueryParsingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = load_query_catalog()

    def parse_case(self, query, choice, filters, residual):
        jev, qwen = Mock(), Mock()
        jev.call.return_value = JevCallResult({"category": {"choice": choice}}, 0.1, 0.001, {})
        qwen.extract_full.return_value = LLMCallResult(
            {"filters": filters, "residual": residual}, 0.2, 0.002, "test-model", {}
        )
        clients = {} if choice == "outside" else {CONFIGS["two_stage_loose_qwen"]["model"]: qwen}
        parser = QueryParser(catalog=self.catalog, jev_client=jev, cerebras_clients=clients)
        with patch("experiments.query_parsing.clients.llm.CerebrasClient") as factory:
            result = parser.parse(query, config="two_stage_loose_qwen", include_meta=True)
        factory.assert_not_called()
        jev.call.assert_called_once()
        self.assertEqual(jev.call.call_args.args[0]["state"]["CURRENT_QUERY"], query)
        if choice == "outside":
            qwen.extract_full.assert_not_called()
        else:
            qwen.extract_full.assert_called_once_with(query, choice, parser.catalog)
        meta = result.pop("_meta")
        return result, meta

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

    def test_config_resolution_and_required_stages(self) -> None:
        self.assertEqual(resolve_config_name("two_stage_loose_qwen"), "two_stage_loose_qwen")
        self.assertEqual(resolve_config_name("three_stage_qwen"), "three_stage_qwen")
        self.assertEqual(resolve_config_list(["all"]), list(CONFIGS.keys()))
        self.assertEqual(
            resolve_config_list(["two_stage_loose_qwen,three_stage_qwen", "three_stage_gpt_oss"]),
            ["two_stage_loose_qwen", "three_stage_qwen", "three_stage_gpt_oss"],
        )
        self.assertEqual(
            required_stages_for_configs(["two_stage_loose_qwen"]),
            {"category", "two_stage_loose_qwen"},
        )
        self.assertEqual(
            required_stages_for_configs(["three_stage_qwen"]),
            {"category", "closed_features", "three_stage_qwen"},
        )
        with self.assertRaises(ValueError):
            resolve_config_name("unknown_config")

    def test_parse_query_full_split_and_outside_category(self) -> None:
        fake_llm = _FakeLLMClient()
        parser_inst = QueryParser(
            catalog=self.catalog,
            jev_client=_FakeJevClient("T-shirts"),
            gemini_client=fake_llm,
            cerebras_clients={"qwen-3.8-27b": fake_llm, "gpt-oss-120b": fake_llm},
        )

        res_full = parse_query("black nike tee for gym", config="two_stage_loose_qwen", include_meta=True, parser=parser_inst)
        self.assertEqual(res_full["category"], "T-shirts")
        self.assertEqual(len(res_full["filters"]), 2)
        self.assertEqual(res_full["residual"], ["for gym"])
        self.assertEqual(res_full["_meta"]["config"], "two_stage_loose_qwen")
        self.assertAlmostEqual(res_full["_meta"]["total_latency_seconds"], 0.66, places=2)

        res_split = parse_query("black nike tee for gym", config="three_stage_qwen", include_meta=True, extractor=parser_inst)
        self.assertEqual(res_split["category"], "T-shirts")
        self.assertEqual(
            res_split["filters"],
            [
                {"feature": "colors", "operator": "contains_exactly", "values": ["Black"]},
                {"feature": "brand", "operator": "in", "values": ["Nike"]},
            ],
        )
        self.assertEqual(res_split["_meta"]["config"], "three_stage_qwen")
        self.assertAlmostEqual(res_split["_meta"]["total_latency_seconds"], 0.90, places=2)

        outside_parser = QueryParser(
            catalog=self.catalog,
            jev_client=_FakeJevClient("outside"),
        )
        res_out = parse_query("iphone 16 charger", config="two_stage_loose_qwen", parser=outside_parser)
        self.assertEqual(res_out, {"category": None, "filters": [], "residual": []})
