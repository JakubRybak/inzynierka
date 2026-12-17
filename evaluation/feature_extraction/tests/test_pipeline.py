"""Offline evaluation tests: real preparation, fake transport, and scoring cases."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.feature_extraction import run
from evaluation.feature_extraction.llm import run as llm
from evaluation.feature_extraction.keywords import run as rules
from evaluation.feature_extraction.shared.common import load_dataset
from evaluation.feature_extraction.shared.storage import write_json


class PipelineTests(unittest.TestCase):
    def fixture(self):
        expected = dict(gender='Men', colors=['Black'], main_composition={'Cotton':100},
                        pattern='Solid', neckline='Crewneck', fit='Regular', length='Regular', sleeve_length='Short Sleeve')
        row = dict(product=dict(product_id='x', category='T-shirts', section='Tops'),
                   annotation=dict(features=expected))
        original = dict(product_id='x', category='T-shirts', section='Tops', status='pending',
                        exclusion_reasons=[], features={k:expected[k] for k in ('gender','main_composition')})
        record = dict(product_id='x', category='T-shirts', prediction=original)
        response = dict(product_status='ok', product_reason='', outside_schema_reasons={},
                        features={k:v for k,v in expected.items() if k not in original['features']})
        return row, original, record, response

    def test_separate_stages_reuse_saved_keywords_offline(self):
        rows = load_dataset()[:2]
        with tempfile.TemporaryDirectory() as tmp, patch('sys.argv', ['run', '--output', tmp]):
            output = Path(tmp)
            with self.assertRaisesRegex(ValueError, 'keywords.run'):
                llm.load_keyword_output(output, rows)
            with patch.object(rules, 'load_dataset', return_value=rows):
                rules.main()
            path = output / 'keywords/products.json'
            saved = path.read_bytes()
            with patch.object(llm, 'load_dataset', return_value=rows), patch.object(
                    llm, 'execute', side_effect=AssertionError), patch.object(
                    rules, 'keyword_results', side_effect=AssertionError):
                llm.main()
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual(json.loads((output / 'plan.json').read_text())['llm_calls'], 2)
            with self.assertRaisesRegex(ValueError, 'identity or order'):
                llm.load_keyword_output(output, rows[::-1])

    def test_prepare_real_220_without_transport(self):
        with tempfile.TemporaryDirectory() as tmp, patch('evaluation.feature_extraction.llm.client.VertexSession', side_effect=AssertionError('Network forbidden')):
            rows, keywords, jobs, cfg = run.prepare(Path(tmp), 2.)
            self.assertEqual(len(rows),220)
            self.assertEqual(len(jobs),220)
            self.assertTrue(all(r['prediction']['status'] != 'excluded' for r in keywords))
            self.assertTrue(all('colors' not in r['prediction']['features'] for r in keywords))
            self.assertEqual(sum(len(r['checks']) for r in keywords),2080)
            for row, original, prompt in jobs:
                self.assertEqual(set(prompt['generation_config']['responseSchema']['properties']['features']['properties']),
                                 set(row['annotation']['features'])-set(original['features']))
                self.assertFalse(any('REFERENCE 1' in p.get('text','') for p in prompt['parts']))
                self.assertNotIn('annotation', prompt)
            self.assertEqual(cfg['thinking_level'],'LOW')
            self.assertEqual(cfg['media_resolution'],'MEDIA_RESOLUTION_MEDIUM')
            # Persistent resume cannot silently change inputs or budget.
            with self.assertRaises(ValueError):run.prepare(Path(tmp),3.)

    def test_changed_prompt_does_not_overwrite_saved_run(self):
        row = load_dataset()[0]
        with tempfile.TemporaryDirectory() as tmp, patch.object(run, 'load_dataset', return_value=[row]):
            output = Path(tmp)
            run.prepare(output, 2.)
            path = next((output / 'llm/prompts').glob('*.json'))
            saved = json.loads(path.read_text())
            saved['prompt']['system_instruction'] = 'Previous instructions'
            write_json(path, saved)
            with self.assertRaisesRegex(ValueError, 'Saved prompt differs'):
                run.prepare(output, 2.)
            self.assertEqual(json.loads(path.read_text()), saved)

    def test_unparseable_composition_is_recorded_without_dataset_rejection(self):
        rows = copy.deepcopy(load_dataset())
        rows[0]['product']['composition'] = 'bad composition'
        pid = rows[0]['product']['product_id']
        with tempfile.TemporaryDirectory() as tmp:
            dataset = Path(tmp) / 'products.json'
            write_json(dataset, rows)
            loaded = load_dataset(dataset)
            output = Path(tmp) / 'results'
            with patch.object(run, 'load_dataset', return_value=loaded), patch(
                    'evaluation.feature_extraction.llm.client.VertexSession',
                    side_effect=AssertionError('Network forbidden')):
                _, keywords, jobs, _ = run.prepare(output, 2.)
            saved = json.loads((output / 'keywords/products.json').read_text())
            prediction = next(r['prediction'] for r in saved if r['product_id'] == pid)
            self.assertEqual(prediction['status'], 'excluded')
            self.assertIn(dict(feature='main_composition', reason='unparsed_composition'),
                          prediction['exclusion_reasons'])
            self.assertEqual(len(saved), 220)
            self.assertNotIn(pid, [original['product_id'] for _, original, _ in jobs])
            summary = json.loads((output / 'keywords/summary.json').read_text())
            self.assertEqual(summary['excluded'], 1)
            self.assertNotIn('f1', summary)

    def test_success_and_resume_reuses_saved_request(self):
        from evaluation.feature_extraction.llm.client import ExtractionClient
        from evaluation.feature_extraction.llm.evaluation import evaluate
        from evaluation.feature_extraction.llm.request import request_body
        from evaluation.feature_extraction.shared.storage import digest
        row, original, record, response = self.fixture()
        prompt=dict(system_instruction='test',parts=[{'text':'test'}],generation_config={})
        body,_=request_body(prompt,2048)
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'requests'
            attempt=dict(product_id='x',status='completed',request_sha256=digest(json.dumps(body,sort_keys=True).encode()),
                         parsed_output=response,accounted_usd=.01,usage={})
            write_json(folder/'x_attempt_1.json',attempt)
            client=ExtractionClient(dict(max_output_tokens=2048),folder)
            with patch('evaluation.feature_extraction.llm.client.VertexSession',side_effect=AssertionError('Must reuse cache')):
                parsed, saved=client.generate('x',prompt,{})
            result=evaluate(row,original,parsed,saved)
            self.assertTrue(result['response_valid'])
            self.assertEqual(result['completed_product'], row['annotation']['features'])
            self.assertTrue(result['all_requested_correct'])

    def test_rejection_preserves_rule_features_and_metadata_without_llm_credit(self):
        from evaluation.feature_extraction.llm.evaluation import evaluate

        row, original, _, _ = self.fixture()
        original['feature_metadata'] = {
            'gender': {'source': 'source_column'},
            'main_composition': {'source': 'parser'},
            'colors': {'status': 'undefined', 'source': None},
        }
        before = copy.deepcopy(original)
        for status in ('out_of_category', 'unusable_product'):
            with self.subTest(status=status):
                response = dict(product_status=status, product_reason='Wrong garment',
                                features=None, outside_schema_reasons={})
                result = evaluate(row, original, response, dict(status='completed'))
                self.assertTrue(result['response_valid'])
                self.assertEqual(result['status'], 'rejected_by_llm')
                self.assertEqual(result['product_status'], status)
                self.assertEqual(result['product_reason'], response['product_reason'])
                self.assertEqual(result['completed_product'], before['features'])
                self.assertEqual(result['feature_metadata'], before['feature_metadata'])
                self.assertEqual(original, before)
                self.assertTrue(result['checks'])
                self.assertFalse(any(c['assigned'] or c['correct'] for c in result['checks']))
                self.assertFalse(result['all_requested_correct'])

    def test_invalid_llm_cannot_earn_credit_or_overwrite_keywords(self):
        from evaluation.feature_extraction.llm.evaluation import evaluate
        row, original, record, response=self.fixture()
        initial_features = copy.deepcopy(original['features'])
        response['outside_schema_reasons']={'colors':'unwanted reason'}
        result=evaluate(row,original,response,dict(status='completed'))
        self.assertFalse(result['response_valid'])
        self.assertTrue(all(not c['correct'] for c in result['checks']))
        self.assertIsNone(result['completed_product'])
        self.assertEqual(original['features'], initial_features)

    def test_transport_failure_is_saved_and_not_retried(self):
        row,original,record,_=self.fixture()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            saved=dict(product_id='x',status='transport_uncertain',accounted_usd=.1,error='timeout')
            write_json(output/'llm/requests/x_attempt_1.json',saved)
            with patch.object(llm.ExtractionClient,'generate',side_effect=AssertionError('No automatic retry')):
                llm.execute(output, [(row, original, {})], {'budget_usd': 2.})
            summary=json.loads((output/'summary.json').read_text())
            self.assertTrue(summary['complete'])
            variant = summary['variants']['lite_low_medium']
            self.assertEqual(variant['valid_responses'], 0)
            self.assertEqual(summary['accounted_usd'], .1)
            self.assertEqual(variant, json.loads((output / 'llm/summary.json').read_text()))
            self.assertNotIn('f1', variant)
            self.assertFalse((output / 'combined').exists())
            self.assertFalse((output / 'REPORT.md').exists())


if __name__ == '__main__':
    unittest.main()
