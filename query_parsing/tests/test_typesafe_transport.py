"""Offline TypeSafe transport regression checks for all three parser copies."""
import importlib
import json
import unittest
import httpx2
try:
    from compression.zstd import decompress
except ImportError:
    from backports.zstd import decompress
from typesafe_sdk import TypeSafeClient, RetryPolicy


MODULES = (
    'query_parsing.clients.jev',
    'experiments.query_parsing.clients.jev',
    'evaluation.query_parsing.clients.jev',
)
KEY = 'offline-typesafe-test-key'


class TypeSafeTransportTests(unittest.TestCase):
    def client(self, name, handler):
        module = importlib.import_module(name)
        client = module.JevClient(api_key=KEY)
        client.session.close()
        client.session = TypeSafeClient(
            api_key=KEY, model=module.MODEL, compression='zstd',
            base_url='https://api.typesafe.ai',
            retry=RetryPolicy(max_retries=2, backoff_initial=0, backoff_max=0),
            transport=httpx2.MockTransport(handler),
        )
        self.addCleanup(client.session.close)
        return module, client

    def response(self, request, category='T-shirts', tokens=100):
        return httpx2.Response(200, request=request, json={
            'model': 'jev-1.14.0', 'answers': {
                'category': {'type': 'choice', 'choice': category,
                             'confidence': .9, 'probabilities': {category: 1.0}}},
            'usage': {'input_tokens': tokens, 'output_tokens': 10},
        })

    def test_direct_endpoint_zstd_payload_and_token_cost(self):
        for name in MODULES:
            with self.subTest(module=name):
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
                module, client = self.client(name, handler)
                result = client.call(module.category_payload('black t-shirt'))
                self.assertEqual(len(seen), 1)
                self.assertEqual(result.answers['category']['choice'], 'T-shirts')
                self.assertAlmostEqual(result.cost_usd, 100 * .042 / 1_000_000)
                self.assertAlmostEqual(client.total_cost_usd, result.cost_usd)
                client.budget_usd = result.cost_usd
                with self.assertRaisesRegex(RuntimeError, 'budget exceeded'):
                    client.call(module.category_payload('another t-shirt'))
                self.assertEqual(len(seen), 1)

    def test_retry_then_success_and_exhaustion(self):
        for name in MODULES:
            for succeed in (True, False):
                with self.subTest(module=name, succeed=succeed):
                    seen = []
                    def handler(request):
                        seen.append(request)
                        if succeed and len(seen) == 2:
                            return self.response(request)
                        return httpx2.Response(503, request=request, json={'detail': 'Unavailable'})
                    module, client = self.client(name, handler)
                    if succeed:
                        client.call(module.category_payload('black t-shirt'))
                        self.assertEqual(len(seen), 2)
                    else:
                        with self.assertRaisesRegex(RuntimeError, 'HTTP 503'):
                            client.call(module.category_payload('black t-shirt'))
                        self.assertEqual(len(seen), 3)

    def test_permanent_error_redacts_key_and_does_not_retry(self):
        for name in MODULES:
            with self.subTest(module=name):
                seen = []
                def handler(request):
                    seen.append(request)
                    return httpx2.Response(401, request=request, json={'detail': KEY})
                module, client = self.client(name, handler)
                with self.assertRaises(RuntimeError) as caught:
                    client.call(module.category_payload('black t-shirt'))
                self.assertNotIn(KEY, str(caught.exception))
                self.assertIn('[REDACTED]', str(caught.exception))
                self.assertEqual(len(seen), 1)

    def test_rejects_missing_usage_and_unknown_category(self):
        for name in MODULES:
            for category, tokens in [('Shoes', 100), ('T-shirts', None)]:
                with self.subTest(module=name, category=category, tokens=tokens):
                    module, client = self.client(
                        name, lambda request: self.response(request, category, tokens))
                    with self.assertRaises((ValueError, RuntimeError)):
                        client.call(module.category_payload('black t-shirt'))


if __name__ == '__main__':
    unittest.main()
