"""Offline checks for Gemini requests and responses on Vertex AI."""
import json
import unittest
from unittest.mock import Mock, call, patch

import requests

from experiments.query_parsing.clients import llm
from experiments.query_parsing.core.catalog import build_vertex_full_schema, load_query_catalog


def response(status=200, text='{"filters": [], "residual": []}'):
    result = Mock(ok=status == 200, status_code=status, text="offline response")
    result.json.return_value = {
        "candidates": [{"content": {"parts": [
            {"thought": True, "text": "Ignored reasoning"},
            {"text": text[:8]}, {"text": text[8:]},
        ]}}],
        "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 20, "thoughtsTokenCount": 5},
    }
    return result


class VertexTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_query_catalog()
        self.client = llm.VertexGeminiClient(project="offline", location="global")
        self.client._session = Mock()
        self.post = self.client.session.post
        timer = patch.object(llm.time, "sleep")
        self.sleep = timer.start()
        self.addCleanup(timer.stop)

    def extract(self):
        return self.client.extract_full("T-shirt for a concert", "T-shirts", self.catalog)

    def test_request_schema_and_response_parts(self):
        self.post.return_value = response(text=json.dumps({"filters": [], "residual": [" for a concert "]}))
        result = self.extract()
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.args[0],
                         "https://aiplatform.googleapis.com/v1/projects/offline/locations/global/"
                         f"publishers/google/models/{llm.GEMINI_MODEL}:generateContent")
        payload = self.post.call_args.kwargs["json"]
        self.assertIn("T-shirt for a concert", payload["contents"][0]["parts"][0]["text"])
        config = payload["generationConfig"]
        self.assertEqual(config["responseMimeType"], "application/json")
        self.assertEqual(config["responseSchema"], build_vertex_full_schema("T-shirts", self.catalog))
        self.assertEqual(result.parsed, {"filters": [], "residual": ["for a concert"]})

    def test_cached_input_discount_is_reflected_in_both_cost_and_budget(self):
        reply = response()
        reply.json.return_value["usageMetadata"]["cachedContentTokenCount"] = 80
        self.post.return_value = reply
        result = self.extract()
        rate, output = llm.PRICING[llm.GEMINI_MODEL]
        self.assertAlmostEqual(result.cost_usd, 28 * rate + 25 * output)
        self.assertEqual(self.client.total_cost_usd, result.cost_usd)
        self.assertAlmostEqual(result.metrics["cost"]["total_without_cache_discount_usd"],
                               100 * rate + 25 * output)

    def test_cost_includes_thinking_tokens(self):
        self.post.return_value = response()
        input_rate, output_rate = llm.PRICING[llm.GEMINI_MODEL]
        expected = 100 * input_rate + 25 * output_rate
        self.assertAlmostEqual(self.extract().cost_usd, expected)
        self.extract()
        self.assertAlmostEqual(self.client.total_cost_usd, 2 * expected)

    def test_transient_http_error_is_retried_then_succeeds(self):
        self.post.side_effect = [response(429), response(503), response()]
        self.assertEqual(self.extract().parsed, {"filters": [], "residual": []})
        self.assertEqual(self.post.call_count, 3)
        self.assertEqual(self.sleep.call_args_list, [call(2.0), call(4.0)])

    def test_timeout_exhaustion_stops_after_three_attempts(self):
        self.post.side_effect = requests.Timeout("timeout")
        with self.assertRaisesRegex(RuntimeError, "network error"):
            self.extract()
        self.assertEqual(self.post.call_count, 3)
        self.assertEqual(self.sleep.call_args_list, [call(2.0), call(4.0)])

    def test_permanent_http_error_does_not_retry(self):
        self.post.return_value = response(403)
        with self.assertRaisesRegex(RuntimeError, "HTTP 403"):
            self.extract()
        self.post.assert_called_once()
        self.sleep.assert_not_called()

    def test_missing_candidates(self):
        self.post.return_value = response()
        self.post.return_value.json.return_value = {"candidates": []}
        with self.assertRaisesRegex(RuntimeError, "no candidates"):
            self.extract()

    def test_invalid_json_and_missing_fields(self):
        for text in ("not json", '{"filters": []}'):
            with self.subTest(text=text):
                self.post.return_value = response(text=text)
                with self.assertRaises(llm.InvalidModelResponse):
                    self.extract()
