"""Production I/O and pipeline integration with temporary data and a fake HTTP service."""
import copy
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import pyarrow as pa
import pyarrow.parquet as pq

from feature_extraction.shared.data import load_inputs
from feature_extraction.embeddings.build import inputs_for
from feature_extraction.pipeline import apply_response, run
from feature_extraction.shared.storage import JSON_COLUMNS, read_jsonl, read_records, write_records


GOLD = {
    'gender': 'Men', 'colors': ['Black'], 'main_composition': {'Cotton': 100},
    'pattern': 'Solid', 'sleeve_length': 'Short Sleeve', 'fit': 'Regular',
    'length': 'Regular', 'neckline': 'Crewneck',
}


class HTTPResponse:
    status_code = 200
    ok = True
    text = ''

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


class FakeVertex:
    """Exercise the real request client, response decoder and durable attempt files."""
    def __init__(self, invalid=False):
        self.invalid = invalid
        self.requests = []

    def post(self, model, method, body, timeout):
        self.requests.append((method, copy.deepcopy(body)))
        if method == 'countTokens':
            return HTTPResponse({'totalTokens': 100})
        fields = body['generationConfig']['responseSchema']['properties']['features']['properties']
        response = {
            'product_status': 'ok', 'product_reason': '',
            'features': {key: copy.deepcopy(GOLD[key]) for key in fields},
            'outside_schema_reasons': {'colors': 'Unrequested explanation'} if self.invalid else {},
        }
        return HTTPResponse({
            'usageMetadata': {'promptTokenCount': 100, 'candidatesTokenCount': 20},
            'candidates': [{'finishReason': 'STOP',
                            'content': {'parts': [{'text': json.dumps(response)}]}}],
        })


class FeatureIOIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.dataset = self.root / 'catalog'
        self.dataset.mkdir()
        self.settings = {
            'dataset': str(self.dataset), 'categories': ['T-shirts'],
            'selection': str(self.root / 'selection.csv'),
            'embeddings': str(self.root / 'embeddings'), 'results': str(self.root / 'results'),
            'api': {
                'model': 'fake-offline', 'thinking_level': 'LOW', 'media_resolution': 'MEDIA_RESOLUTION_MEDIUM',
                'temperature': 0, 'max_output_tokens': 2048, 'max_input_tokens': 20000,
                'budget_usd': 1., 'input_usd_per_million': .30, 'output_usd_per_million': 2.50,
                'max_attempts': 1, 'timeout_seconds': 1, 'retry_delay_seconds': 0,
            },
        }
        self.folder = self.root / 'results/runs/integration'
        self.write_catalog()

    def write_csv(self, path, rows, fields):
        with path.open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def write_catalog(self, *, selection=('target',), excluded=False):
        products = [dict(product_id=pid, section='Tops', category='T-shirts', gender='Men',
                         brand='Marka Łódź', name=f'Black tee {pid}',
                         description='Short sleeve cotton jersey t-shirt. Crewneck collar. Regular fit.',
                         composition='unrecognizable composition' if excluded and pid == 'excluded' else '100% cotton.')
                    for pid in ('target', 'second', 'excluded', 'unselected')]
        images = []
        for pid in ('target', 'second', 'excluded', 'unselected'):
            for pose in (1, 3):
                image_path = f'{pid}_{pose}.png'
                Image.new('RGB', (2, 2), (10, 20, 30)).save(self.dataset / image_path)
                images.append(dict(product_id=pid, image_id=f'{pid}-{pose}', pose=f'id_gridfs_{pose}',
                                   image_path=image_path))
        self.write_csv(self.dataset / 'products.csv', products, list(products[0]))
        self.write_csv(self.dataset / 'images.csv', images, list(images[0]))
        self.write_csv(Path(self.settings['selection']), [{'product_id': p} for p in selection], ['product_id'])

    def offline_run(self, vertex):
        with patch('feature_extraction.llm.client.VertexSession', return_value=vertex):
            return run(self.settings, 'integration', execute=True, mode='online')

    def test_keywords_to_default_batch_and_resume(self):
        self.write_catalog(selection=('target', 'second', 'excluded'), excluded=True)
        run(self.settings, 'integration', stage='keywords')
        self.assertFalse((self.folder / 'keywords.parquet').exists())
        self.settings['batch'] = dict(bucket='test', prefix='test', budget_usd=1, poll_seconds=1,
                                      products_per_job=64, batch_price_multiplier=.5)
        summary = run(self.settings, 'integration')
        self.assertEqual(summary['planned_calls'], 2)
        self.assertFalse((self.folder / 'keywords.parquet').exists())
        rows = read_jsonl(self.folder / 'batch/000001/input.jsonl')
        self.assertEqual(len(rows), 2)
        for row in rows:
            parts = row['request']['contents'][0]['parts']
            self.assertEqual(sum('fileData' in part for part in parts), 2)
            self.assertEqual(sum(part.get('text', '').startswith('TARGET PRODUCT') for part in parts), 1)
        self.settings['batch']['budget_usd'] = 2
        self.assertEqual(run(self.settings, 'integration'), summary)
        self.settings['batch']['bucket'] = 'different'
        with self.assertRaisesRegex(ValueError, 'configuration changed'):
            run(self.settings, 'integration')

    def test_embedding_paths_are_relative_to_catalog(self):
        inputs = inputs_for(load_inputs(self.settings))
        self.assertEqual({item['image_path'] for item in inputs}, {'target_1.png'})

    def test_loader_joins_real_csv_products_and_images_in_selection_order(self):
        self.write_catalog(selection=('second', 'target'))
        ids, source, images, configs, schemas = load_inputs(self.settings)
        self.assertEqual(ids, ['second', 'target'])
        self.assertEqual(set(source), {'second', 'target'})
        self.assertEqual(source['target']['brand'], 'Marka Łódź')
        self.assertIn(('Tops', 'T-shirts'), configs)
        self.assertIn(('Tops', 'T-shirts'), schemas)
        for pid in ids:
            self.assertEqual([r['image_id'] for r in images[pid]], [f'{pid}-1', f'{pid}-3'])
            self.assertTrue(all(Path(r['path']).is_file() for r in images[pid]))
            self.assertTrue(all(r['product_id'] == pid for r in images[pid]))

    def test_loader_rejects_missing_or_duplicate_selection_ids(self):
        for selection, message in [(('missing',), 'missing'), (('target', 'target'), 'duplicate')]:
            with self.subTest(selection=selection):
                self.write_catalog(selection=selection)
                with self.assertRaisesRegex(ValueError, message):
                    load_inputs(self.settings)

    def test_full_pipeline_uses_only_missing_features_and_writes_merged_outputs(self):
        run(self.settings, 'integration', stage='keywords', mode='online')
        original = read_records(self.folder / 'products.parquet')[0]
        vertex = FakeVertex()
        summary = self.offline_run(vertex)
        self.assertTrue(summary['complete'])
        records = read_records(self.folder / 'products.parquet')
        self.assertEqual(len(records), 1)
        final = records[0]
        self.assertEqual(final['status'], 'ready')
        self.assertEqual(final['features'], GOLD)
        requested = next(body['generationConfig']['responseSchema']['properties']['features']['properties']
                         for method, body in vertex.requests if method == 'generateContent')
        self.assertEqual(set(requested), set(GOLD) - set(original['features']))
        self.assertNotIn('main_composition', requested)
        self.assertEqual(final['features']['main_composition'], original['features']['main_composition'])
        self.assertEqual(final['feature_metadata']['main_composition']['source'], 'parser')
        self.assertEqual(final['feature_metadata']['colors']['source'], 'llm')
        self.assertTrue((self.folder / 'products.parquet').is_file())
        self.assertFalse(list(self.folder.glob('*.jsonl')))
        self.assertFalse((self.folder / 'keywords.parquet').exists())
        attempt = json.loads((self.folder / 'requests/target_attempt_1.json').read_text())
        self.assertEqual(attempt['status'], 'completed')
        self.assertEqual(attempt['images'][0]['path'], str((self.dataset / 'target_1.png').resolve()))

    def test_excluded_product_is_saved_but_never_sent_to_model(self):
        self.write_catalog(selection=('excluded', 'target'), excluded=True)
        vertex = FakeVertex()
        summary = self.offline_run(vertex)
        self.assertTrue(summary['complete'])
        records = {r['product_id']: r for r in read_records(self.folder / 'products.parquet')}
        self.assertEqual(records['excluded']['status'], 'excluded')
        self.assertTrue(any(r['feature'] == 'main_composition' for r in records['excluded']['exclusion_reasons']))
        self.assertEqual(records['target']['status'], 'ready')
        self.assertEqual(sum(method == 'generateContent' for method, _ in vertex.requests), 1)
        self.assertFalse((self.folder / 'requests/excluded_prompt.json').exists())
        self.assertEqual(sorted(p.name for p in (self.folder / 'requests').glob('*_attempt_*.json')),
                         ['target_attempt_1.json'])

    def test_invalid_llm_response_is_recorded_without_overwriting_rule_features(self):
        run(self.settings, 'integration', stage='keywords', mode='online')
        original = read_records(self.folder / 'products.parquet')[0]
        self.offline_run(FakeVertex(invalid=True))
        final = read_records(self.folder / 'products.parquet')[0]
        self.assertEqual(final['status'], 'needs_review')
        self.assertEqual(final['product_status'], 'processing_error')
        self.assertIn('Reasons must match', final['product_reason'])
        self.assertEqual(final['features'], original['features'])
        self.assertNotIn('colors', final['features'])
        saved = json.loads((self.folder / 'requests/target_attempt_1.json').read_text())
        self.assertIn('colors', saved['parsed_output']['outside_schema_reasons'])
        self.assertEqual(saved['status'], 'completed')  # Successful HTTP/JSON, failed business validation.

    def test_parquet_roundtrip_preserves_nested_values_and_metadata(self):
        records = [
            dict(product_id='001', brand='Marka Łódź', section='Tops', category='T-shirts',
                 features={'colors': ['Black', 'White'], 'main_composition': {'Cotton': 97.5, 'Elastane': 2.5}},
                 feature_metadata={'colors': {'source': 'llm', 'evidence': {'call_id': 'r/001/1'}}},
                 status='ready', exclusion_reasons=[], outside_schema_reasons={},
                 llm_metadata={'usage': {'promptTokenCount': 100}, 'note': 'a,b\n"quoted"'})
        ]
        write_records(self.root / 'export/products.parquet', iter(records))
        self.assertEqual(read_records(self.root / 'export/products.parquet'), records)
        parquet = pq.read_table(self.root / 'export/products.parquet').to_pylist()
        for record in parquet:
            for name in JSON_COLUMNS & record.keys():
                record[name] = json.loads(record[name])
        self.assertEqual(parquet, records)
        self.assertFalse(list((self.root / 'export').glob('*.tmp')))

    def test_pipeline_resume_reuses_paid_response_after_interruption(self):
        self.write_catalog(selection=('target', 'second'))
        vertex = FakeVertex()
        def interrupt_after_second_response(original, parsed, metadata):
            if original['product_id'] == 'second':
                raise KeyboardInterrupt('simulated interruption after paid response')
            return apply_response(original, parsed, metadata)
        with patch('feature_extraction.pipeline.apply_response', side_effect=interrupt_after_second_response):
            with self.assertRaises(KeyboardInterrupt):
                self.offline_run(vertex)
        first = read_records(self.folder / 'products.parquet')
        self.assertEqual([r['product_id'] for r in first], ['target'])
        self.assertEqual(sum(method == 'generateContent' for method, _ in vertex.requests), 2)
        previous_attempt = (self.folder / 'requests/target_attempt_1.json').read_bytes()
        summary = self.offline_run(vertex)
        self.assertTrue(summary['complete'])
        self.assertEqual([r['product_id'] for r in read_records(self.folder / 'products.parquet')], ['target', 'second'])
        self.assertEqual(sum(method == 'generateContent' for method, _ in vertex.requests), 2)
        self.assertEqual((self.folder / 'requests/target_attempt_1.json').read_bytes(), previous_attempt)
        self.assertEqual(len(list((self.folder / 'requests').glob('*_attempt_*.json'))), 2)

    def test_corrupt_checkpoint_fails_without_overwriting_outputs_or_new_api_calls(self):
        vertex = FakeVertex()
        self.offline_run(vertex)
        products = self.folder / 'products.parquet'
        corrupted = b'{"product_id": "target", BROKEN\n'
        products.write_bytes(corrupted)
        snapshot_before = (self.folder / 'config.json').read_bytes()
        summary_before = (self.folder / 'summary.json').read_bytes()
        requests_before = copy.deepcopy(vertex.requests)
        with self.assertRaises(pa.ArrowInvalid):
            self.offline_run(vertex)
        self.assertEqual(products.read_bytes(), corrupted)
        self.assertEqual((self.folder / 'config.json').read_bytes(), snapshot_before)
        self.assertEqual((self.folder / 'summary.json').read_bytes(), summary_before)
        self.assertEqual(vertex.requests, requests_before)


if __name__ == '__main__':
    unittest.main()
