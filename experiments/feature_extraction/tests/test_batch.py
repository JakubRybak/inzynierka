"""Offline checks for Vertex batch requests, accounting and local replay."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from experiments.feature_extraction.llm import run
from experiments.feature_extraction.llm.batch import BatchClient
from experiments.feature_extraction.shared.storage import read_jsonl, write_json


class BatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = dict(model='test', max_input_tokens=20000, max_output_tokens=32768,
                           input_usd_per_million=0.30, output_usd_per_million=2.50)
        self.batch = dict(bucket='test-bucket', prefix='test', products_per_job=64,
                          batch_price_multiplier=0.5, poll_seconds=1)
        self.folder = self.root / 'variant'
        self.client = BatchClient(self.config, self.batch, self.folder / 'batch', 'test')
        self.image = self.root / 'test.png'
        self.image.write_bytes(b'example')
        write_json(self.root / 'manifest.json', dict(batch=self.batch, run_id='test'))

    def test_budget_and_submission_recovery(self):
        folder = self.client.folder / '0001'
        manifest = self.client.prepare(folder, [('1', self.prompt('1'), {})])
        self.assertAlmostEqual(manifest['reservation_usd'], 0.04396)
        with self.assertRaises(run.APIError):
            self.client.start(folder, manifest, 0.01)
        self.client.transport = MagicMock(base='https://example.test/v1/projects/test/locations/global')
        with patch.object(self.client, 'upload'), patch.object(self.client, 'request', side_effect=TimeoutError) as post:
            with self.assertRaises(TimeoutError):
                self.client.start(folder, manifest, 10)
            saved = self.client.start(folder, manifest, 10)
            self.assertNotIn('name', saved)
            post.assert_called_once()
        self.assertAlmostEqual(run.spent(self.root), manifest['reservation_usd'])

    def prompt(self, pid):
        return dict(parts=[{'text': pid}, {'local_image_path': str(self.image)}],
                    system_instruction='Extract', generation_config={})

    def test_reordered_results_and_resume(self):
        jobs = [({'annotation': {'features': {'fit': 'Slim'}}},
                 dict(product_id=pid, category='T-shirts', features={}), self.prompt(pid), {})
                for pid in ('1', '2')]
        args = SimpleNamespace(output=self.root, budget_usd=10, mode='batch')
        folder = self.client.folder / '0001'

        def submit(directory, manifest, remaining):
            rows = read_jsonl(directory / 'input.jsonl')
            outputs = []
            for item in reversed(rows):
                parts = item['request']['contents'][0]['parts']
                self.assertIn('fileData', parts[1])
                data = dict(usageMetadata=dict(promptTokenCount=100, candidatesTokenCount=20,
                                               thoughtsTokenCount=10),
                            candidates=[dict(finishReason='STOP', content=dict(parts=[dict(text='bad JSON')]))])
                outputs.append(json.dumps(dict(request=item['request'], response=data)))
            download.return_value.__enter__.return_value.iter_lines.return_value = outputs
            return dict(name='jobs/test', accounted_usd=manifest['reservation_usd'])

        job = dict(state='JOB_STATE_SUCCEEDED', outputInfo=dict(gcsOutputDirectory='gs://test-bucket/out'))
        with patch.object(BatchClient, 'start', side_effect=submit) as start, \
             patch.object(BatchClient, 'wait', return_value=job), \
             patch.object(BatchClient, 'pages', return_value=[dict(name='predictions.jsonl')]), \
             patch.object(BatchClient, 'download') as download:
            for _ in range(2):
                run.execute(args, [('variant', self.config, jobs)])
            start.assert_called_once()
        self.assertTrue((folder / 'responses.json').exists())
        results = run.read_json(self.folder / 'products.json')
        self.assertEqual([r['product_id'] for r in results], ['1', '2'])
        self.assertTrue(all(not r['response_valid'] for r in results))
        self.assertAlmostEqual(run.spent(self.root), 2 * (100 * 0.15 + 30 * 1.25) / 1e6)
        self.assertTrue(run.read_json(self.root / 'summary.json')['complete'])
