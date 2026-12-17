"""Check experiment preparation with products rejected by keyword extraction."""
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from experiments.feature_extraction import run as pipeline
from experiments.feature_extraction.llm import run
from experiments.feature_extraction.shared.storage import write_json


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
    def test_pipeline_prepares_baseline_and_selected_variant_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = ['run', '--keywords', str(root / 'keywords'), '--output', str(root / 'llm'),
                    '--variants', 'lite_low', '--resolutions', 'MEDIUM', '--limit-per-category', '1']
            with patch('sys.argv', args), patch.object(run, 'execute', side_effect=AssertionError):
                pipeline.main()
            self.assertFalse((root / 'keywords/manifest.json').exists())
            self.assertTrue((root / 'keywords/summary.json').is_file())
            self.assertTrue((root / 'llm/manifest.json').is_file())
            self.assertEqual(len(json.loads((root / 'keywords/products.json').read_text())), 220)
            self.assertEqual(json.loads((root / 'llm/plan.json').read_text())['calls'], 22)
            self.assertEqual(len(list((root / 'llm/lite_low_medium/prompts').glob('*.json'))), 22)

    def test_keyword_rejection_keeps_sample_and_prepares_other_products(self):
        rows = [dict(product=dict(product_id=pid, section='Tops', category='T-shirts', images=[]),
                     annotation=dict(features=dict(gender='Men', colors=['Black'])))
                for pid in ('excluded', 'pending')]
        records = [dict(product_id=row['product']['product_id'], prediction=dict(
            product_id=row['product']['product_id'], section='Tops', category='T-shirts',
            features=dict(gender='Men'), status=row['product']['product_id'],
            exclusion_reasons=[dict(feature='main_composition', reason='unparsed_composition')]
                             if row['product']['product_id'] == 'excluded' else [])) for row in rows]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            keywords = folder / 'keywords'
            write_json(keywords / 'products.json', records)
            matrix = folder / 'variants.json'
            write_json(matrix, dict(variants=[dict(name='lite_low', model='test', thinking_level='LOW')],
                                    media_resolutions=['MEDIUM']))
            args = SimpleNamespace(mode='online', dataset=folder/'products.json', keywords=keywords,
                                   limit_per_category=None, variants_file=matrix, variants=None,
                                   resolutions=None, output=folder/'results', references=False, budget_usd=1.)
            settings = dict(dataset=str(folder), api=dict(temperature=0))
            prompt = dict(parts=[], generation_config={})
            with patch.object(run, 'load_dataset', return_value=rows), \
                 patch.object(run, 'load_settings', return_value=settings), \
                 patch.object(run, 'build_prompt', return_value=prompt) as build:
                plan = run.prepare(args)
            build.assert_called_once()
            self.assertEqual(plan[0][2][0][1]['product_id'], 'pending')
            manifest = json.loads((args.output/'manifest.json').read_text())
            self.assertEqual(manifest['product_ids'], ['excluded', 'pending'])
            self.assertEqual(manifest['llm_product_ids'], ['pending'])
            saved_plan = json.loads((args.output/'plan.json').read_text())
            self.assertEqual(saved_plan['products'], 2)
            self.assertEqual(saved_plan['keyword_excluded_products'], 1)
            self.assertEqual(saved_plan['calls'], 1)
            self.assertEqual(json.loads((keywords/'products.json').read_text()), records)

    def test_success_and_resume_reuses_saved_request(self):
        from experiments.feature_extraction.llm.client import ExtractionClient
        from experiments.feature_extraction.llm.evaluation import evaluate
        from experiments.feature_extraction.llm.request import request_body
        from experiments.feature_extraction.shared.storage import digest
        row, original, record, response = self.fixture()
        prompt=dict(system_instruction='test',parts=[{'text':'test'}],generation_config={})
        body,_=request_body(prompt,2048)
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'requests'
            attempt=dict(product_id='x',status='completed',request_sha256=digest(json.dumps(body,sort_keys=True).encode()),
                         parsed_output=response,accounted_usd=.01,usage={})
            write_json(folder/'x_attempt_1.json',attempt)
            client=ExtractionClient(dict(max_output_tokens=2048),folder)
            with patch('experiments.feature_extraction.llm.client.VertexSession',side_effect=AssertionError('Must reuse cache')):
                parsed, saved=client.generate('x',prompt,{})
            result=evaluate(row,original,parsed,saved)
            self.assertTrue(result['response_valid'])
            self.assertEqual(result['completed_product'], row['annotation']['features'])
            self.assertTrue(result['all_requested_correct'])

    def test_rejection_preserves_rule_features_and_metadata_without_llm_credit(self):
        from experiments.feature_extraction.llm.evaluation import evaluate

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
        from experiments.feature_extraction.llm.evaluation import evaluate
        row, original, record, response=self.fixture()
        initial_features = copy.deepcopy(original['features'])
        response['outside_schema_reasons']={'colors':'unwanted reason'}
        result=evaluate(row,original,response,dict(status='completed'))
        self.assertFalse(result['response_valid'])
        self.assertTrue(all(not c['correct'] for c in result['checks']))
        self.assertIsNone(result['completed_product'])
        self.assertEqual(original['features'], initial_features)


if __name__ == '__main__':
    unittest.main()
