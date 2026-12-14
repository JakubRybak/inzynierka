"""Production parser and HTTP-client regression tests; never call external APIs."""
import copy
import json
import unittest
from unittest.mock import patch

import requests
from types import SimpleNamespace

from query_parsing.clients.jev import JevCallResult, JevClient, category_payload
from query_parsing.clients.qwen import LLMCallResult, QwenClient
from query_parsing.core.catalog import load_query_catalog
from query_parsing.parser import QueryParser


API_KEY = 'offline-test-key-not-a-real-credential'


class Response:
    def __init__(self, data=None, status=200, text=None):
        self.status_code = status
        self.ok = 200 <= status < 300
        self.data = data
        self.text = text if text is not None else str(data) if isinstance(data, Exception) else json.dumps(data)

    def json(self):
        if isinstance(self.data, Exception):
            raise self.data
        return copy.deepcopy(self.data)


def jev_response(category='T-shirts'):
    return jev_data({'answers': {'category': {'choice': category}}, 'usage': {'input_tokens': 100}})


def jev_data(data):
    return SimpleNamespace(model_dump=lambda: copy.deepcopy(data))


def qwen_response(features=None, residual=None):
    parsed = {'filters': [] if features is None else features,
              'residual': [] if residual is None else residual}
    return Response({'choices': [{'message': {'content': json.dumps(parsed)}}],
                     'usage': {'prompt_tokens': 100, 'completion_tokens': 20}})


class QueryParsingTests(unittest.TestCase):
    """Eleven agreed scenarios, with boundary cases covered using subTest."""

    @classmethod
    def setUpClass(cls):
        cls.catalog = load_query_catalog()

    def setUp(self):
        self.network_guard = patch('requests.sessions.Session.request',
                                   side_effect=AssertionError('Unmocked network request forbidden'))
        self.network_guard.start()
        sdk_guard = patch('httpx2.Client.send', side_effect=AssertionError('Unmocked SDK network request forbidden'))
        sdk_guard.start()
        self.addCleanup(sdk_guard.stop)
        self.addCleanup(self.network_guard.stop)

    def clients(self):
        jev = JevClient(api_key=API_KEY)
        qwen = QwenClient(api_key=API_KEY)
        self.addCleanup(jev.session.close)
        self.addCleanup(qwen.session.close)
        return jev, qwen

    def client_case(self, kind):
        jev, qwen = self.clients()
        if kind == 'jev':
            return jev, lambda: jev.call(category_payload('black t-shirt')), jev_response()
        return qwen, lambda: qwen.extract_full('black t-shirt', 'T-shirts', self.catalog), qwen_response()

    def test_full_parser_passes_query_category_filters_and_residual(self):
        query = 'black cotton t-shirt for a concert'
        clauses = [
            {'feature': 'colors', 'operator': 'equals_set', 'values': ['Black']},
            {'feature': 'main_composition', 'operator': 'contains_any', 'values': ['Cotton']},
        ]
        jev, qwen = self.clients()
        with patch.object(jev.session, 'system_one', return_value=jev_response()) as classify, \
             patch.object(qwen.session, 'post', return_value=qwen_response(clauses, ['for a concert'])) as extract:
            result = QueryParser(jev_client=jev, qwen_client=qwen).parse(query)
        self.assertEqual(result, {'category': 'T-shirts', 'filters': clauses, 'residual': ['for a concert']})
        classify.assert_called_once()
        extract.assert_called_once()
        self.assertEqual(classify.call_args.kwargs['state']['CURRENT_QUERY'], query)
        self.assertIn(query, extract.call_args.kwargs['json']['messages'][1]['content'])
        self.assertNotIn('_meta', result)

    def test_outside_category_does_not_create_or_call_qwen(self):
        jev, _ = self.clients()
        with patch.object(jev.session, 'system_one', return_value=jev_response('outside')), \
             patch('query_parsing.parser.QwenClient', side_effect=AssertionError('Qwen must not be used')):
            result = QueryParser(jev_client=jev).parse('phone charger')
        self.assertEqual(result, {'category': None, 'filters': [], 'residual': []})

    def test_residual_only_response_keeps_empty_filters(self):
        jev, qwen = self.clients()
        with patch.object(jev.session, 'system_one', return_value=jev_response()), \
             patch.object(qwen.session, 'post', return_value=qwen_response([], [' for a concert '])):
            result = QueryParser(jev_client=jev, qwen_client=qwen).parse('t-shirt for a concert')
        self.assertEqual(result, {'category': 'T-shirts', 'filters': [], 'residual': ['for a concert']})

    def test_negative_filter_reaches_final_result_without_sign_change(self):
        clauses = [{'feature': 'main_composition', 'operator': 'contains_none', 'values': ['Elastane']}]
        jev, qwen = self.clients()
        with patch.object(jev.session, 'system_one', return_value=jev_response()), \
             patch.object(qwen.session, 'post', return_value=qwen_response(clauses)):
            result = QueryParser(jev_client=jev, qwen_client=qwen).parse('t-shirt without elastane')
        self.assertEqual(result['filters'], clauses)
        self.assertEqual(result['residual'], [])

    def test_jev_rejects_unknown_category_missing_or_extra_question_ids(self):
        responses = [
            {'answers': {'category': {'choice': 'Shoes'}}},
            {'answers': {}},
            {'answers': {'wrong_question': {'choice': 'T-shirts'}}},
            {'answers': {'category': {'choice': 'T-shirts'}, 'unexpected': {'choice': 'T-shirts'}}},
        ]
        for data in responses:
            with self.subTest(data=data):
                jev, _ = self.clients()
                with patch.object(jev.session, 'system_one', return_value=jev_data(data)) as post, \
                     patch('query_parsing.parser.QwenClient', side_effect=AssertionError('Invalid category must stop parsing')):
                    with self.assertRaises(ValueError):
                        QueryParser(jev_client=jev).parse('black t-shirt')
                post.assert_called_once()

    def test_qwen_rejects_unsupported_feature_value_and_operator(self):
        clauses = [
            {'feature': 'shoe_size', 'operator': 'in', 'values': ['42']},
            {'feature': 'colors', 'operator': 'equals_set', 'values': ['Ultraviolet']},
            {'feature': 'colors', 'operator': 'approximately', 'values': ['Black']},
        ]
        for clause in clauses:
            with self.subTest(clause=clause):
                _, qwen = self.clients()
                with patch.object(qwen.session, 'post', return_value=qwen_response([clause])) as post:
                    with self.assertRaises(ValueError):
                        qwen.extract_full('black t-shirt', 'T-shirts', self.catalog)
                post.assert_called_once()

    def test_malformed_json_and_missing_response_fields_do_not_return_success(self):
        # Response.json uses requests' exception (also a RequestException); a
        # malformed Qwen message instead fails in stdlib json.loads immediately.
        cases = [
            ('qwen', Response(requests.exceptions.JSONDecodeError('malformed provider JSON', '{', 1)), RuntimeError, 3),
            ('qwen', Response({'choices': []}), IndexError, 1),
            ('qwen', Response({'choices': [{'message': {'content': 'not json'}}]}), ValueError, 1),
            ('qwen', Response({'choices': [{'message': {'content': '{"filters": []}'}}]}), ValueError, 1),
        ]
        for kind, response, error_type, attempts in cases:
            with self.subTest(kind=kind, response=response.data):
                client, call, _ = self.client_case(kind)
                with patch.object(client.session, 'post', return_value=response) as post, \
                     patch('query_parsing.clients.' + kind + '.time.sleep'):
                    with self.assertRaises(error_type):
                        call()
                self.assertEqual(post.call_count, attempts)

    def test_transient_http_error_is_retried_then_succeeds(self):
        for kind in ('qwen',):
            for status in (429, 503):
                with self.subTest(client=kind, status=status):
                    client, call, success = self.client_case(kind)
                    module = 'query_parsing.clients.' + kind
                    with patch.object(client.session, 'post', side_effect=[Response({}, status), success]) as post, \
                         patch(module + '.time.sleep') as sleep:
                        result = call()
                    self.assertEqual(post.call_count, 2)
                    sleep.assert_called_once_with(2.0)
                    if kind == 'jev':
                        self.assertEqual(result.answers['category']['choice'], 'T-shirts')
                    else:
                        self.assertEqual(result.parsed, {'filters': [], 'residual': []})

    def test_timeout_and_http_exhaustion_stop_after_three_attempts(self):
        for kind in ('qwen',):
            for failure in ('timeout', 'http503'):
                with self.subTest(client=kind, failure=failure):
                    client, call, _ = self.client_case(kind)
                    effect = [requests.Timeout('simulated timeout') for _ in range(3)] if failure == 'timeout' else [Response({}, 503) for _ in range(3)]
                    with patch.object(client.session, 'post', side_effect=effect) as post, \
                         patch('query_parsing.clients.' + kind + '.time.sleep') as sleep:
                        with self.assertRaisesRegex(RuntimeError, 'network error|HTTP 503'):
                            call()
                    self.assertEqual(post.call_count, 3)
                    self.assertEqual([args.args[0] for args in sleep.call_args_list], [2.0, 4.0])

    def test_permanent_http_error_does_not_retry_or_expose_api_key(self):
        for kind in ('qwen',):
            for status in (400, 401):
                with self.subTest(client=kind, status=status):
                    client, call, _ = self.client_case(kind)
                    response = Response({}, status, text=f'Rejected credential {API_KEY}')
                    with patch.object(client.session, 'post', return_value=response) as post, \
                         patch('query_parsing.clients.' + kind + '.time.sleep') as sleep:
                        with self.assertRaises(RuntimeError) as caught:
                            call()
                    self.assertIn(f'HTTP {status}', str(caught.exception))
                    self.assertIn('[REDACTED]', str(caught.exception))
                    self.assertNotIn(API_KEY, str(caught.exception))
                    post.assert_called_once()
                    sleep.assert_not_called()

    def test_metadata_sums_stage_cost_and_latency_and_is_optional(self):
        from unittest.mock import Mock
        jev = Mock(spec=JevClient)
        qwen = Mock(spec=QwenClient)
        jev.call.return_value = JevCallResult({'category': {'choice': 'T-shirts'}}, .25, .0001, {})
        qwen.extract_full.return_value = LLMCallResult({'filters': [], 'residual': []}, .5, .0002, 'test-model', {})
        parser = QueryParser(jev_client=jev, qwen_client=qwen)
        self.assertNotIn('_meta', parser.parse('t-shirt'))
        meta = parser.parse('t-shirt', include_meta=True)['_meta']
        self.assertEqual(meta['category_latency_seconds'], .25)
        self.assertEqual(meta['llm_latency_seconds'], .5)
        self.assertEqual(meta['total_latency_seconds'], .75)
        self.assertEqual(meta['total_cost_usd'], .0003)
        jev.call.return_value = JevCallResult({'category': {'choice': 'outside'}}, .25, .0001, {})
        before = qwen.extract_full.call_count
        outside = parser.parse('phone charger', include_meta=True)
        self.assertIsNone(outside['category'])
        self.assertEqual(outside['_meta']['total_latency_seconds'], .25)
        self.assertEqual(outside['_meta']['total_cost_usd'], .0001)
        self.assertEqual(qwen.extract_full.call_count, before)


if __name__ == '__main__':
    unittest.main()
