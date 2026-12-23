"""Exercise Cerebras validation and HTTP retries without network access."""
import json
import unittest
from unittest.mock import Mock, call, patch

import requests

from experiments.query_parsing.clients import llm
from experiments.query_parsing.core.catalog import load_query_catalog


KEY = "offline-test-key"


def response(status=200, content='{"filters": [], "residual": []}'):
    result = Mock(ok=status == 200, status_code=status, text="Rejected credential " + KEY)
    result.json.return_value = {
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20},
    }
    return result


class CerebrasTests(unittest.TestCase):
    def setUp(self):
        self.catalog = load_query_catalog()
        self.client = llm.CerebrasClient(llm.QWEN_MODEL, "none", api_key=KEY)
        self.addCleanup(self.client.session.close)
        self.post = Mock()
        self.client.session.post = self.post
        timer = patch.object(llm.time, "sleep")
        self.sleep = timer.start()
        self.addCleanup(timer.stop)

    def extract(self):
        return self.client.extract_full("black t-shirt", "T-shirts", self.catalog)

    def test_request_forwards_query_and_trims_residual(self):
        parsed = {"filters": [], "residual": [" for a concert "]}
        self.post.return_value = response(content=json.dumps(parsed))
        query = "T-shirt for a concert"
        result = self.client.extract_full(query, "T-shirts", self.catalog)
        self.post.assert_called_once()
        self.assertIn(query, self.post.call_args.kwargs["json"]["messages"][1]["content"])
        self.assertEqual(result.parsed, {"filters": [], "residual": ["for a concert"]})

    def test_transient_http_error_is_retried_then_succeeds(self):
        for status in (429, 503):
            with self.subTest(status=status):
                self.post.reset_mock()
                self.sleep.reset_mock()
                self.post.side_effect = [response(status), response()]
                self.assertEqual(self.extract().parsed, {"filters": [], "residual": []})
                self.assertEqual(self.post.call_count, 2)
                self.sleep.assert_called_once_with(2.0)

    def test_timeout_and_http_exhaustion_stop_after_three_attempts(self):
        for failure in (requests.Timeout("timeout"), response(503)):
            with self.subTest(failure=failure):
                self.post.reset_mock()
                self.sleep.reset_mock()
                self.post.side_effect = [failure] * 3
                with self.assertRaisesRegex(RuntimeError, "network error|HTTP 503"):
                    self.extract()
                self.assertEqual(self.post.call_count, 3)
                self.assertEqual(self.sleep.call_args_list, [call(2.0), call(4.0)])

    def test_permanent_http_error_does_not_retry_or_expose_api_key(self):
        for status in (400, 401):
            with self.subTest(status=status):
                self.post.reset_mock()
                self.post.return_value = response(status)
                with self.assertRaisesRegex(RuntimeError, f"HTTP {status}") as caught:
                    self.extract()
                self.assertIn("[REDACTED]", str(caught.exception))
                self.assertNotIn(KEY, str(caught.exception))
                self.post.assert_called_once()
                self.sleep.assert_not_called()

    def test_malformed_json_and_missing_response_fields_do_not_return_success(self):
        invalid = response()
        invalid.json.side_effect = requests.exceptions.JSONDecodeError("malformed", "{", 1)
        empty = response()
        empty.json.return_value = {"choices": []}
        for data, error, attempts in (
            (invalid, RuntimeError, 3), (empty, IndexError, 1),
            (response(content="not json"), ValueError, 1),
            (response(content='{"filters": []}'), ValueError, 1),
        ):
            with self.subTest(data=data):
                self.post.reset_mock()
                self.post.return_value = data
                with self.assertRaises(error):
                    self.extract()
                self.assertEqual(self.post.call_count, attempts)

    def test_rejects_unsupported_feature_value_and_operator(self):
        for feature, operator, value in (
            ("shoe_size", "in", "42"),
            ("colors", "contains_exactly", "Ultraviolet"),
            ("colors", "approximately", "Black"),
        ):
            with self.subTest(feature=feature, operator=operator):
                self.post.reset_mock()
                clause = {"feature": feature, "operator": operator, "values": [value]}
                self.post.return_value = response(content=json.dumps({"filters": [clause], "residual": []}))
                with self.assertRaises(ValueError):
                    self.extract()
                self.post.assert_called_once()

    def test_gpt_oss_uses_configured_reasoning_effort(self):
        client = llm.CerebrasClient(llm.GPT_OSS_MODEL, "low", api_key=KEY)
        self.addCleanup(client.session.close)
        with patch.object(client.session, "post", return_value=response()) as post:
            result = client.extract_full("black t-shirt", "T-shirts", self.catalog)
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["model"], llm.GPT_OSS_MODEL)
        self.assertEqual(payload["reasoning_effort"], "low")
        self.assertEqual(result.model, llm.GPT_OSS_MODEL)
