"""Offline billing and timing checks."""
import unittest

from experiments.query_parsing.clients.metrics import cerebras_metrics, jev_metrics


class CallMetricsTests(unittest.TestCase):
    def test_cerebras_reasoning_is_already_billed_and_cache_is_full_price(self):
        raw = {"prompt_tokens": 4630, "completion_tokens": 112,
               "prompt_tokens_details": {"cached_tokens": 1000},
               "completion_tokens_details": {"reasoning_tokens": 30},
               "time_info": {"queue_time": 0.003, "completion_time": 0.035}}
        result = cerebras_metrics(raw, 0.512, 0.35e-6, 0.75e-6)
        self.assertEqual(result["usage"]["output_tokens"], 82)
        self.assertEqual(result["usage"]["total_tokens"], 4742)
        self.assertEqual(result["usage"]["cached_tokens"], 1000)
        self.assertEqual(result["timing"]["generation_seconds"], 0.035)
        self.assertEqual(result["timing"]["queue_seconds"], 0.003)
        self.assertAlmostEqual(result["cost"]["total_usd"], 0.0017045)
        self.assertEqual(result["cost"]["total_usd"], result["cost"]["total_without_cache_discount_usd"])

    def test_jev_reports_free_output_and_unknown_cache(self):
        result = jev_metrics({"input_tokens": 2788, "output_tokens": 226}, 0.36, 0.000117096)
        self.assertEqual(result["usage"]["total_tokens"], 3014)
        self.assertIsNone(result["usage"]["cached_tokens"])
        self.assertIsNone(result["timing"]["server_total_seconds"])
        self.assertEqual(result["cost"]["output_usd"], 0)
