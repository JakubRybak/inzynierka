"""Check experiment preparation with products rejected by keyword extraction."""
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from experiments.feature_extraction.llm import run
from experiments.feature_extraction.shared.common import fingerprint
from experiments.feature_extraction.shared.storage import write_json


class PreparationTests(unittest.TestCase):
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
            write_json(keywords / 'manifest.json', dict(dataset_sha256=fingerprint(rows), code_sha256='frozen'))
            matrix = folder / 'variants.json'
            write_json(matrix, dict(variants=[dict(name='lite_low', model='test', thinking_level='LOW')],
                                    media_resolutions=['MEDIUM']))
            args = SimpleNamespace(dataset=folder/'products.json', keywords=keywords,
                                   limit_per_category=None, variants_file=matrix, variants=None,
                                   resolutions=None, output=folder/'results', references=False, budget_usd=1.)
            settings = dict(dataset=str(folder), api=dict(temperature=0))
            prompt = dict(parts=[], generation_config={})
            with patch.object(run, 'load_dataset', return_value=rows), \
                 patch.object(run, 'code_fingerprint', return_value='frozen'), \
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


if __name__ == '__main__':
    unittest.main()
