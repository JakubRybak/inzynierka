"""Offline checks for preparation, request recovery and raw results."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from experiments.feature_extraction import run as pipeline
from experiments.feature_extraction.keywords import run as keywords
from experiments.feature_extraction.llm import run
from experiments.feature_extraction.llm.client import APIError, ExtractionClient, VertexSession
from experiments.feature_extraction.llm.results import product_result
from experiments.feature_extraction.shared.common import load_dataset, read_json, run_lock
from experiments.feature_extraction.shared.settings import load_settings
from experiments.feature_extraction.shared.storage import write_json


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.argv = ['run', '--output', tmp.name]
        self.folder = self.root / 'llm/lite_low_medium'
        self.rows = load_dataset()[:2]
        self.cfg = load_settings()['api']

    def prepare(self, *extra):
        with patch('sys.argv', self.argv + list(extra)):
            args = run.parse_args('test')
        return run.prepare(args, self.rows, keywords.save(self.root, self.rows))

    def test_real_dataset_prepares_without_transport_or_scoring(self):
        with patch('sys.argv', self.argv), patch.object(run, 'execute', side_effect=AssertionError):
            pipeline.main()
        records = read_json(self.root / 'keywords/products.json')
        self.assertEqual(len(records), 220)
        self.assertNotIn('checks', records[0])
        self.assertFalse(list(self.root.rglob('summary.json')))
        self.assertFalse(list(self.root.rglob('plan.json')))
        self.assertEqual(len(list((self.folder / 'prompts').glob('*.json'))), 220)
        for row, record in zip(load_dataset(), records):
            pred = record['prediction']
            saved = read_json(self.folder / 'prompts' / (pred['product_id'] + '.json'))
            prompt = saved['prompt']
            self.assertNotIn('annotation', prompt)
            self.assertNotIn('REFERENCE 1', str(prompt))
            config = prompt['generation_config']
            self.assertEqual(config['thinkingConfig']['thinkingLevel'], 'LOW')
            self.assertEqual(config['mediaResolution'], 'MEDIA_RESOLUTION_MEDIUM')
            actual = config['responseSchema']['properties']['features']['properties']
            self.assertEqual(set(actual), set(row['annotation']['features']) - set(pred['features']))

    def test_separate_stages_reuse_saved_keywords(self):
        with self.assertRaisesRegex(ValueError, 'keywords.run'):
            keywords.load_keyword_output(self.root, self.rows)
        with patch.object(keywords, 'load_dataset', return_value=self.rows), patch('sys.argv', self.argv):
            keywords.main()
        with patch('sys.argv', self.argv), patch.object(run, 'load_dataset', return_value=self.rows), \
                patch.object(keywords, 'keyword_results', side_effect=AssertionError):
            run.main()
        with self.assertRaisesRegex(ValueError, 'identity or order'):
            keywords.load_keyword_output(self.root, self.rows[::-1])

    def test_unchanged_inputs_resume_but_changes_are_blocked(self):
        self.prepare()
        self.prepare()
        for path, label in [(next((self.folder / 'prompts').glob('*.json')), 'prompt'),
                            (self.root / 'keywords/products.json', 'keyword predictions')]:
            original = path.read_bytes()
            write_json(path, {'older': True})
            with self.assertRaisesRegex(ValueError, label):
                self.prepare()
            self.assertEqual(read_json(path), {'older': True})
            path.write_bytes(original)
        settings = load_settings()
        settings['api']['max_output_tokens'] += 1
        with patch.object(run, 'load_settings', return_value=settings):
            with self.assertRaisesRegex(ValueError, 'configuration'):
                self.prepare()

    def test_resume_allows_operational_changes_and_keeps_spending(self):
        self.prepare()
        requests = self.folder / 'requests'
        write_json(requests / '123_attempt_1.json', {'accounted_usd': 0.25})
        settings = load_settings()
        changes = dict(timeout_seconds=240, max_attempts=3, retry_delay_seconds=20)
        settings['api'].update(changes)
        with patch.object(run, 'load_settings', return_value=settings):
            plan = self.prepare('--budget-usd', '12')
        manifest = read_json(self.root / 'llm/manifest.json')
        for name, config, _ in plan:
            self.assertEqual(config, manifest['configurations'][name])
            for key, value in dict(changes, budget_usd=12).items():
                self.assertEqual(config[key], value)
        self.assertEqual(run.spent(self.root / 'llm'), 0.25)

    def test_budget_override_and_retry_count_from_yaml(self):
        settings = load_settings()
        settings['api'].update(budget_usd=12, max_attempts=3)
        with patch.object(run, 'load_settings', return_value=settings):
            _, cfg, _ = self.prepare('--budget-usd', '7')[0]
        self.assertEqual(cfg['budget_usd'], 7)
        self.assertEqual(cfg['max_attempts'], 3)

    def test_lock_is_exclusive(self):
        with run_lock(self.root), self.assertRaises(BlockingIOError), run_lock(self.root):
            self.fail('Concurrent writer acquired the lock')

    def test_invalid_annotation_is_rejected(self):
        rows = load_dataset()
        rows[0]['annotation']['features']['colors'] = ['Invalid']
        path = self.root / 'invalid.json'
        write_json(path, rows)
        with self.assertRaisesRegex(ValueError, 'Invalid annotation'):
            load_dataset(path)

    def test_keyword_exclusion_preserves_product_without_llm_call(self):
        self.rows[0]['product']['composition'] = 'bad composition'
        _, config, jobs = self.prepare()[0]
        self.assertEqual(config['budget_usd'], self.cfg['budget_usd'])
        self.assertEqual(config['max_attempts'], self.cfg['max_attempts'])
        records = read_json(self.root / 'keywords/products.json')
        self.assertEqual(records[0]['prediction']['status'], 'excluded')
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0][0]['product_id'], records[1]['product_id'])

    def test_rejection_and_invalid_response_preserve_keywords(self):
        original = self.prepare()[0][2][0][0]
        before = copy.deepcopy(original)
        for status in ('out_of_category', 'unusable_product'):
            response = dict(product_status=status, product_reason='Wrong garment',
                            features=None, outside_schema_reasons={})
            result = product_result(original, response, dict(status='completed'))
            self.assertTrue(result['response_valid'])
            self.assertEqual(result['status'], 'rejected_by_llm')
            self.assertEqual(result['completed_product'], before['features'])
            self.assertEqual(result['feature_metadata'], before['feature_metadata'])
        for response in ([], {'product_status': 'ok'}):
            result = product_result(original, response, dict(status='completed'))
            self.assertFalse(result['response_valid'])
            self.assertIsNone(result['completed_product'])
        self.assertEqual(original, before)

    def test_failures_continue_and_replay_without_payment(self):
        name, config, jobs = self.prepare('--budget-usd', '3')[0]
        self.assertEqual(config['budget_usd'], 3)
        count = Mock(ok=True)
        count.json.return_value = {'totalTokens': 100}
        invalid = Mock(ok=True, status_code=200)
        invalid.json.return_value = {'usageMetadata': {'promptTokenCount': 100}, 'candidates': []}
        with patch.object(VertexSession, '__init__',
                          return_value=None), patch.object(
                VertexSession, 'post',
                side_effect=[count, TimeoutError('timeout'), count, invalid]) as post:
            for _ in range(2):
                run.execute(self.root, [(name, config, jobs)])
            self.assertEqual(post.call_count, 4)
        results = read_json(self.root / 'llm' / name / 'products.json')
        self.assertEqual([r['attempt_status'] for r in results], ['transport_uncertain', 'invalid_response'])
        self.assertGreater(results[0]['accounted_usd'], 0)
        self.assertNotIn('checks', results[0])
        self.assertIsNotNone(results[1]['cost'])
        original, prompt, context = jobs[0]
        prompt['system_instruction'] += ' changed'
        client = ExtractionClient(config, self.root / 'llm' / name / 'requests')
        with self.assertRaisesRegex(APIError, 'Changed request'):
            client.generate(original['product_id'], prompt, context)

    def test_success_and_resume_reuses_saved_request(self):
        _, config, jobs = self.prepare()[0]
        original, prompt, context = jobs[0]
        expected = self.rows[0]['annotation']['features']
        missing = {k: v for k, v in expected.items() if k not in original['features']}
        response = dict(product_status='ok', product_reason='', features=missing, outside_schema_reasons={})
        client = ExtractionClient(config, self.folder / 'requests')
        client.transport = Mock()
        count = Mock(ok=True)
        count.json.return_value = {'totalTokens': 100}
        reply = Mock(ok=True, status_code=200)
        reply.json.return_value = dict(usageMetadata=dict(promptTokenCount=100, candidatesTokenCount=50),
            candidates=[dict(finishReason='STOP', content=dict(parts=[dict(text=json.dumps(response))]))])
        client.transport.post.side_effect = [count, reply]
        for _ in range(2):
            parsed, attempt = client.generate(original['product_id'], prompt, context)
            result = product_result(original, parsed, attempt)
            self.assertTrue(result['response_valid'], result['validation_error'])
            self.assertEqual(result['completed_product'], {**original['features'], **missing})
            self.assertEqual(result['usage']['total_tokens'], 150)
            self.assertIn('total_without_cache_discount_usd', result['cost'])
        self.assertEqual(client.transport.post.call_count, 2)

    def test_selected_configuration_and_category_limit(self):
        self.rows = load_dataset()
        plan = self.prepare('--variants', 'lite_low', '--resolutions', 'MEDIUM', '--limit-per-category', '1')
        self.assertEqual([name for name, _, _ in plan], ['lite_low_medium'])
        jobs = plan[0][2]
        self.assertEqual(len(jobs), 22)
        self.assertEqual(len({pred['category'] for pred, _, _ in jobs}), 22)
