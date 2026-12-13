"""Offline evaluation tests: real preparation, fake transport, and scoring cases."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluation.feature_extraction import run
from evaluation.feature_extraction.metrics import summarize
from evaluation.feature_extraction.shared.common import checks, load_dataset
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
            final = run.final_results(loaded, keywords, [])
            rejected = next(r for r in final if r['product_id'] == pid)
            self.assertEqual(len(final), 220)
            self.assertEqual(rejected['status'], 'excluded')
            self.assertTrue(all(not c['correct'] for c in rejected['checks']))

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
            final=run.final_results([row],[record],[result])[0]
            self.assertEqual(final['status'],'ready')
            self.assertTrue(all(c['correct'] for c in final['checks']))

    def test_invalid_llm_cannot_earn_credit_or_overwrite_keywords(self):
        from evaluation.feature_extraction.llm.evaluation import evaluate
        row, original, record, response=self.fixture()
        response['outside_schema_reasons']={'colors':'unwanted reason'}
        result=evaluate(row,original,response,dict(status='completed'))
        self.assertFalse(result['response_valid'])
        self.assertTrue(all(not c['correct'] for c in result['checks']))
        final=run.final_results([row],[record],[result])[0]
        self.assertEqual(final['features'],original['features'])
        self.assertEqual(final['status'],'needs_review')

    def test_transport_failure_is_saved_and_not_retried(self):
        row,original,record,_=self.fixture()
        with tempfile.TemporaryDirectory() as tmp:
            output=Path(tmp);write_json(output/'keywords/summary.json',summarize([dict(category='T-shirts', checks=[])]))
            saved=dict(product_id='x',status='transport_uncertain',accounted_usd=.1,error='timeout')
            write_json(output/'llm/requests/x_attempt_1.json',saved)
            with patch.object(run.ExtractionClient,'generate',side_effect=AssertionError('No automatic retry')):
                run.execute(output,[row],[record],[(row,original,{})],{})
            summary=json.loads((output/'summary.json').read_text())
            self.assertTrue(summary['complete'])
            self.assertEqual(summary['llm']['received_responses'],0)
            self.assertEqual(summary['llm']['uncertain_reservation_usd'],.1)

    def test_f1_partial_multilabel_and_abstention(self):
        records=[dict(category='test',checks=checks(
            {'colors':['Black','White'],'fit':'Slim','main_composition':{'Cotton':100}},
            {'colors':['Black'],'fit':'outside_schema','main_composition':{'Cotton':100}},
            ['colors','fit','main_composition']))]
        s=summarize(records)
        self.assertEqual(s['f1']['tp'],1)
        self.assertEqual(s['f1']['fp'],1)
        self.assertEqual(s['f1']['fn'],2)
        self.assertEqual(s['f1']['label_micro_f1'],.4)
        self.assertEqual(s['f1']['composition_checks_excluded'],1)
        self.assertEqual(s['metrics']['all']['correct'],1)


if __name__ == '__main__':
    unittest.main()
