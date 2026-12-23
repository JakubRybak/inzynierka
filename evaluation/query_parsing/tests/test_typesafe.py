"""Offline TypeSafe transport regression checks for the local Jev client."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx2

try:
    from compression.zstd import decompress
except ImportError:
    from backports.zstd import decompress
from typesafe_sdk import TypeSafeClient, RetryPolicy

from evaluation.query_parsing.clients import jev

KEY = 'offline-typesafe-test-key'


class TypeSafeTransportTests(unittest.TestCase):
    def client(self, handler):
        client = jev.JevClient(api_key=KEY)
        client.session.close()
        client.session = TypeSafeClient(
            api_key=KEY, model=jev.MODEL, compression='zstd',
            base_url='https://api.typesafe.ai',
            retry=RetryPolicy(max_retries=2, backoff_initial=0, backoff_max=0),
            transport=httpx2.MockTransport(handler),
        )
        self.addCleanup(client.session.close)
        return client

    def response(self, request, category='T-shirts', tokens=100):
        return httpx2.Response(200, request=request, json={
            'model': 'jev-1.14.0', 'answers': {
                'category': {'type': 'choice', 'choice': category,
                             'confidence': .9, 'probabilities': {category: 1.0}}},
            'usage': {'input_tokens': tokens, 'output_tokens': 10},
        })

    def test_rejects_invalid_category_answers(self):
        client = jev.JevClient(api_key=KEY)
        self.addCleanup(client.session.close)
        for answers in (
            {}, {"category": {"choice": "Shoes"}},
            {"wrong_question": {"choice": "T-shirts"}},
            {"category": {"choice": "T-shirts"}, "extra": {"choice": "T-shirts"}},
        ):
            with self.subTest(answers=answers):
                data = {"answers": answers, "usage": {"input_tokens": 100}}
                response = SimpleNamespace(model_dump=lambda: data)
                with patch.object(client.session, "system_one", return_value=response) as post:
                    with self.assertRaises(ValueError):
                        client.call(jev.category_payload("black t-shirt"))
                    post.assert_called_once()

    def test_direct_endpoint_zstd_payload_and_token_cost(self):
        seen = []

        def handler(request):
            seen.append(request)
            self.assertEqual(str(request.url), 'https://api.typesafe.ai/v1/systemone')
            self.assertEqual(request.headers['content-encoding'], 'zstd')
            payload = json.loads(decompress(request.content))
            self.assertEqual(payload['model'], 'jev-1.14.0')
            self.assertEqual(payload['state']['CURRENT_QUERY'], 'black t-shirt')
            self.assertIn('category', payload['questions'])
            return self.response(request)
        client = self.client(handler)
        result = client.call(jev.category_payload('black t-shirt'))
        self.assertEqual(len(seen), 1)
        self.assertEqual(result.answers['category']['choice'], 'T-shirts')
        self.assertAlmostEqual(result.cost_usd, 100 * .042 / 1_000_000)
        self.assertAlmostEqual(client.total_cost_usd, result.cost_usd)
        client.budget_usd = result.cost_usd
        with self.assertRaisesRegex(RuntimeError, 'budget exceeded'):
            client.call(jev.category_payload('another t-shirt'))
        self.assertEqual(len(seen), 1)

    def test_retry_then_success_and_exhaustion(self):
        for succeed in (True, False):
            with self.subTest(succeed=succeed):
                seen = []

                def handler(request):
                    seen.append(request)
                    if succeed and len(seen) == 2:
                        return self.response(request)
                    return httpx2.Response(503, request=request, json={'detail': 'Unavailable'})
                client = self.client(handler)
                if succeed:
                    client.call(jev.category_payload('black t-shirt'))
                    self.assertEqual(len(seen), 2)
                else:
                    with self.assertRaisesRegex(RuntimeError, 'HTTP 503'):
                        client.call(jev.category_payload('black t-shirt'))
                    self.assertEqual(len(seen), 3)

    def test_permanent_error_redacts_key_and_does_not_retry(self):
        seen = []

        def handler(request):
            seen.append(request)
            return httpx2.Response(401, request=request, json={'detail': KEY})
        client = self.client(handler)
        with self.assertRaises(RuntimeError) as caught:
            client.call(jev.category_payload('black t-shirt'))
        self.assertNotIn(KEY, str(caught.exception))
        self.assertIn('[REDACTED]', str(caught.exception))
        self.assertEqual(len(seen), 1)

    def test_rejects_missing_usage_and_unknown_category(self):
        for category, tokens in [('Shoes', 100), ('T-shirts', None)]:
            with self.subTest(category=category, tokens=tokens):
                client = self.client(
                    lambda request: self.response(request, category, tokens))
                with self.assertRaises((ValueError, RuntimeError)):
                    client.call(jev.category_payload('black t-shirt'))
