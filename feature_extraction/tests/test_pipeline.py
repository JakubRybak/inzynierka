"""A saved keyword-only dataset must still enter missing-feature preparation."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from feature_extraction.keywords.engine import load_config
from feature_extraction.schema import load_schemas
from feature_extraction.pipeline import run
from feature_extraction.shared.settings import BASE


class PipelineTests(unittest.TestCase):
    def test_pending_keyword_records_are_not_treated_as_completed_llm_records(self):
        schemas, _ = load_schemas()
        configs, _ = load_config(BASE / 'keywords/definitions', schemas)
        product = dict(product_id='target', name='Black tee', description='', brand='Brand',
                       section='Tops', category='T-shirts', gender='Men', composition='100% cotton')
        inputs = (['target'], {'target': product}, {'target': []}, configs, schemas)
        with tempfile.TemporaryDirectory() as directory:
            settings = {'results': directory, 'embeddings': str(Path(directory) / 'embeddings'),
                        'api': {'thinking_level': 'MEDIUM', 'media_resolution': 'MEDIA_RESOLUTION_MEDIUM',
                                'budget_usd': 1}}
            with patch('feature_extraction.pipeline.load_inputs', return_value=inputs):
                run(settings, 'test', mode='online', stage='keywords')
                summary = run(settings, 'test', mode='online', stage='llm')
                self.assertEqual(summary['planned_calls_this_invocation'], 1)
                self.assertFalse(summary['complete'])
                self.assertEqual(summary['accounted_usd'], 0)
                config = Path(directory) / 'runs/test/config.json'
                self.assertNotIn('fingerprint', json.loads(config.read_text()))
                settings['api']['budget_usd'] = 5
                product['description'] = 'Cotton T-shirt'
                resumed = run(settings, 'test', mode='online', stage='llm')
                self.assertEqual(resumed['planned_calls_this_invocation'], 1)
                products = Path(directory) / 'runs/test/products.parquet'
                self.assertFalse(products.exists())
                keywords = products.with_name('keywords.parquet')
                self.assertFalse(keywords.exists())
                previous = config.read_bytes()
                with self.assertRaisesRegex(ValueError, 'separate keyword run name'):
                    run(settings, 'test', mode='online', stage='keywords')
                self.assertEqual(config.read_bytes(), previous)
                self.assertFalse(products.exists())


if __name__ == '__main__':
    unittest.main()
