"""Offline tests for Vertex usage and billing."""
import unittest

from experiments.feature_extraction.llm.metrics import call_metrics


class CallMetricsTests(unittest.TestCase):
    def test_cache_discount_preserves_the_configured_rate_multiplier(self):
        raw = dict(promptTokenCount=1000, cachedContentTokenCount=400,
                   candidatesTokenCount=50, thoughtsTokenCount=10,
                   promptTokensDetails=[dict(modality="TEXT", tokenCount=600),
                                        dict(modality="IMAGE", tokenCount=400)])
        for factor in (1, 0.5):
            rates = dict(input_usd_per_million=0.30 * factor, output_usd_per_million=2.50 * factor)
            result = call_metrics(raw, rates)
            self.assertEqual(result["usage"]["total_tokens"], 1060)
            self.assertEqual(result["usage"]["input_image_tokens"], 400)
            self.assertEqual(result["usage"]["input_text_tokens"], 600)
            self.assertIsNone(result["timing"]["latency_seconds"])
            self.assertAlmostEqual(result["cost"]["total_usd"], 0.000342 * factor)
            self.assertAlmostEqual(result["cost"]["total_without_cache_discount_usd"], 0.00045 * factor)
