"""Production parser and HTTP-client regression tests; never call external APIs."""
import copy
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from query_parsing.clients.jev import JevCallResult, JevClient
from query_parsing.clients.qwen import LLMCallResult, QwenClient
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

    def parse_case(self, query, choice, filters, residual):
        jev, qwen = Mock(), Mock()
        jev.call.return_value = JevCallResult({"category": {"choice": choice}}, 0.1, 0.001, {})
        qwen.extract_full.return_value = LLMCallResult(
            {"filters": filters, "residual": residual}, 0.2, 0.002, "test-model", {}
        )
        parser = QueryParser(jev_client=jev, qwen_client=None if choice == "outside" else qwen)
        with patch("query_parsing.parser.QwenClient") as factory:
            result = parser.parse(query, include_meta=True)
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

    def test_http_requests_forward_query_to_both_clients(self):
        query = 'black cotton t-shirt for a concert'
        clauses = [
            {'feature': 'colors', 'operator': 'contains_exactly', 'values': ['Black']},
            {'feature': 'main_composition', 'operator': 'contains_exactly', 'values': ['Cotton']},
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

    def test_http_response_trims_residual_whitespace(self):
        jev, qwen = self.clients()
        with patch.object(jev.session, 'system_one', return_value=jev_response()), \
             patch.object(qwen.session, 'post', return_value=qwen_response([], [' for a concert '])):
            result = QueryParser(jev_client=jev, qwen_client=qwen).parse('t-shirt for a concert')
        self.assertEqual(result, {'category': 'T-shirts', 'filters': [], 'residual': ['for a concert']})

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

    def test_metadata_sums_stage_cost_and_latency_and_is_optional(self):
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
