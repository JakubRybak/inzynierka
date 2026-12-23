"""Exercise the batch lifecycle without contacting Google Cloud."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from feature_extraction.llm.batch import BatchClient
from feature_extraction.llm.client import APIError
from feature_extraction.pipeline import extract_batches
from feature_extraction.shared.storage import digest, read_jsonl, read_records


API = {'model': 'test', 'max_input_tokens': 1000, 'max_output_tokens': 100,
       'input_usd_per_million': .30, 'output_usd_per_million': 2.50}
CONFIG = {'bucket': 'test-bucket', 'prefix': 'fashiongen', 'poll_seconds': 1,
          'budget_usd': 1, 'products_per_job': 64, 'batch_price_multiplier': .5}
JOB_NAME = 'projects/test/locations/global/batchPredictionJobs/123'
JOB = {'name': JOB_NAME, 'state': 'JOB_STATE_SUCCEEDED',
       'outputInfo': {'gcsOutputDirectory': 'gs://test-bucket/batch-output'}}


def record(pid):
    return dict(product_id=pid, brand='Brand', category='T-shirts', section='Tops',
                features={}, feature_metadata={}, status='pending', exclusion_reasons=[])


def prompt(pid):
    return {'system_instruction': 'Classify', 'parts': [{'text': pid}],
            'generation_config': {'responseSchema': {'type': 'OBJECT'}}}


def response(data):
    return Mock(ok=True, json=Mock(return_value=data))


class BatchTests(unittest.TestCase):
    def test_image_upload_uses_public_uploader_for_single_and_multiple_images(self):
        for count in (1, 2):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as directory:
                client = BatchClient(API, CONFIG, Path(directory))
                images = {}
                expected = []
                for index in range(count):
                    path = Path(directory) / f'{index}.png'
                    content = f'image-{index}'.encode()
                    path.write_bytes(content)
                    images[str(index)] = dict(path=str(path), sha256=digest(content), mime='image/png')
                    expected.append((str(index), content, 'image/png'))
                client.upload = Mock()
                with patch('feature_extraction.llm.batch.VertexSession',
                           side_effect=AssertionError('Uploader controls transport')):
                    client._upload_images(images)
                self.assertCountEqual([call.args for call in client.upload.call_args_list], expected)

    def test_budget_blocks_upload_and_submission(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / '000001'
            client = BatchClient(API, {**CONFIG, 'budget_usd': .00001}, folder.parent)
            manifest = client.prepare(folder, [('1', prompt('1'), {})])
            client.request = Mock()
            with self.assertRaisesRegex(APIError, 'budget guard'):
                client.start(folder, manifest)
            client.request.assert_not_called()

    def test_forecast_does_not_override_reservation_without_opt_in(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / '000001'
            cfg = dict(CONFIG, budget_usd=.0001, estimated_usd_per_product=.00005)
            client = BatchClient(API, cfg, folder.parent)
            manifest = client.prepare(folder, [('1', prompt('1'), {})])
            client.upload = Mock()
            client.request = Mock(return_value=response(JOB))
            client.transport = Mock(base='https://example.test')
            with self.assertRaisesRegex(APIError, 'allow-estimated-budget'):
                client.start(folder, manifest)
            cfg.update(allow_estimated_budget=True, budget_usd=.00004)
            with self.assertRaisesRegex(APIError, 'forecast'):
                client.start(folder, manifest)
            client.upload.assert_not_called()
            cfg['budget_usd'] = .0001
            self.assertEqual(client.start(folder, manifest)['name'], JOB_NAME)
            client.request.assert_called_once()

    def test_definitive_submission_rejection_releases_reservation(self):
        for status in (400, 403, 429):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as directory:
                folder = Path(directory) / '000001'
                client = BatchClient(API, CONFIG, folder.parent)
                client.transport = Mock(base='https://aiplatform.googleapis.com/v1/projects/test/locations/global')
                client.upload = Mock()
                client.request = Mock(side_effect=[Mock(ok=False, status_code=status, text='Rejected'),
                                                   response(JOB)])
                manifest = client.prepare(folder, [('1', prompt('1'), {})])
                with self.assertRaisesRegex(APIError, 'run the same command again'):
                    client.start(folder, manifest)
                self.assertEqual(client.spent(), 0)
                self.assertEqual(client.start(folder, manifest)['name'], JOB_NAME)
                self.assertEqual([call.args[0] for call in client.request.call_args_list], ['POST', 'POST'])

    def test_recovers_lost_submission_without_sending_again(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / '000001'
            client = BatchClient(API, CONFIG, folder.parent)
            client.transport = Mock(base='https://aiplatform.googleapis.com/v1/projects/test/locations/global')
            client.upload = Mock()
            client.request = Mock(side_effect=TimeoutError())
            manifest = client.prepare(folder, [('1', prompt('1'), {})])
            with self.assertRaises(TimeoutError):
                client.start(folder, manifest)
            state = client.start(folder, manifest)
            client.request.assert_called_once()
            client.pages = Mock(return_value=[{**state['spec'], 'name': JOB_NAME}])
            client.request = Mock(return_value=response(JOB))
            self.assertEqual(client.wait(folder, state), JOB)
            self.assertEqual(client.request.call_args.args[0], 'GET')
            self.assertEqual(json.loads((folder / 'job.json').read_text())['name'], JOB_NAME)

    def test_collection_matches_out_of_order_rows_and_records_row_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / '000001'
            client = BatchClient(API, CONFIG, folder.parent)
            manifest = client.prepare(folder, [('1', prompt('1'), {}), ('2', prompt('2'), {})])
            first, second = read_jsonl(folder / 'input.jsonl')
            second['request']['contents'][0]['parts'][0]['fileData'] = None
            first['status'] = 'Invalid input'
            second['response'] = {
                'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': '{"ok": true}'}]}}],
                'usageMetadata': {'promptTokenCount': 50, 'candidatesTokenCount': 5, 'thoughtsTokenCount': 3},
            }
            cloud_file = Mock(iter_lines=Mock(return_value=[json.dumps(row) for row in (second, first)]))
            client.pages = Mock(return_value=[{'name': 'batch-output/predictions.jsonl'}])
            client.download = patch_download = Mock()
            patch_download.return_value.__enter__ = Mock(return_value=cloud_file)
            patch_download.return_value.__exit__ = Mock(return_value=False)
            rows = list(client.collect(folder, manifest, {'name': JOB_NAME}, JOB))
            self.assertEqual([(pid, parsed, error) for pid, parsed, _, error in rows],
                             [('1', None, 'Invalid input'), ('2', {'ok': True}, '')])
            self.assertAlmostEqual(client.spent(), client.per_request + .0000175)

    def test_missing_output_from_successful_job_remains_reserved(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / '000001'
            client = BatchClient(API, CONFIG, folder.parent)
            manifest = client.prepare(folder, [('1', prompt('1'), {}), ('2', prompt('2'), {})])
            first = read_jsonl(folder / 'input.jsonl')[0]
            first['status'] = 'Invalid input'
            stream = Mock(iter_lines=Mock(return_value=[json.dumps(first)]))
            stream.__enter__ = Mock(return_value=stream)
            stream.__exit__ = Mock(return_value=False)
            client.pages = Mock(return_value=[{'name': 'predictions.jsonl'}])
            client.download = Mock(return_value=stream)
            rows = list(client.collect(folder, manifest, {'name': JOB_NAME}, JOB))
            state = json.loads((folder / 'job.json').read_text())
            self.assertEqual([row[0] for row in rows], ['1'])
            self.assertEqual(state['missing_product_ids'], ['2'])
            self.assertAlmostEqual(client.spent(), manifest['reservation_usd'])
            cancelled = {**JOB, 'state': 'JOB_STATE_CANCELLED'}
            list(client.collect(folder, manifest, {'name': JOB_NAME}, cancelled))
            state = json.loads((folder / 'job.json').read_text())
            self.assertIsNone(state['processed_count'])
            self.assertFalse(state['confirmed_unprocessed'])
            self.assertAlmostEqual(client.spent(), manifest['reservation_usd'])

    def test_cancelled_job_with_confirmed_zero_processed_releases_reservation(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / '000001'
            client = BatchClient(API, CONFIG, folder.parent)
            manifest = client.prepare(folder, [('1', prompt('1'), {}), ('2', prompt('2'), {})])
            cancelled = {'state': 'JOB_STATE_CANCELLED',
                         'completionStats': {'successfulCount': '0', 'failedCount': '0'}}
            self.assertEqual(list(client.collect(folder, manifest, {'name': JOB_NAME}, cancelled)), [])
            state = json.loads((folder / 'job.json').read_text())
            self.assertEqual(state['processed_count'], 0)
            self.assertEqual(state['missing_product_ids'], ['1', '2'])
            self.assertEqual(client.spent(), 0)

    def test_single_batch_contains_all_products_and_is_not_resubmitted(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            records = {}
            keywords = {str(i): record(str(i)) for i in range(51)}

            def prepare(item, *args):
                return prompt(item['product_id'])

            def collect(batch_folder, manifest, state, job):
                for entry in manifest['entries'].values():
                    yield entry['product_id'], {}, entry, ''

            arguments = ({'api': API, 'batch': CONFIG}, folder, list(keywords), {}, {}, keywords,
                         records, True)
            with patch('feature_extraction.pipeline.prepare_request', side_effect=prepare), \
                 patch('feature_extraction.pipeline.apply_response',
                       side_effect=lambda original, parsed, metadata, error: {
                           **original, 'status': 'ready', 'llm_metadata': metadata}), \
                 patch.object(BatchClient, 'start', return_value={'name': JOB_NAME}) as start, \
                 patch.object(BatchClient, 'wait', return_value=JOB), \
                 patch.object(BatchClient, 'collect', side_effect=collect):
                summary = extract_batches(*arguments)
                self.assertTrue(summary['complete'])
                self.assertEqual(summary['batches_completed'], 1)
                self.assertEqual(start.call_count, 1)
                self.assertEqual(len(read_jsonl(folder / 'batch/000001/input.jsonl')), 51)
                self.assertFalse((folder / 'batch/000002').exists())
                extract_batches(*arguments)
                self.assertEqual(start.call_count, 1)


    def test_category_chunks_are_submitted_before_wait_and_merge_in_catalog_order(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            categories = ['T-shirts', 'Shirts', 'T-shirts', 'Shirts', 'T-shirts']
            items = {str(i): dict(record(str(i)), category=cat) for i, cat in enumerate(categories)}
            settings = {'api': API, 'batch': dict(CONFIG, products_per_job=2)}
            submitted = []

            def start(path, manifest):
                submitted.append([e['product_id'] for e in manifest['entries'].values()])
                return {'name': path.name}

            def collect(path, manifest, state, job):
                for entry in manifest['entries'].values():
                    yield entry['product_id'], {}, entry, ''

            def wait(path, state):
                self.assertEqual(submitted, [['0', '2'], ['4'], ['1', '3']])
                return JOB

            args = (settings, folder, list(items), {}, {}, items)
            with patch('feature_extraction.pipeline.prepare_request',
                       side_effect=lambda item, *_: prompt(item['product_id'])), \
                 patch('feature_extraction.pipeline.apply_response',
                       side_effect=lambda item, *_: {**item, 'status': 'ready'}), \
                 patch.object(BatchClient, 'start', side_effect=start), \
                 patch.object(BatchClient, 'wait', side_effect=wait), \
                 patch.object(BatchClient, 'collect', side_effect=collect):
                plan = extract_batches(*args, {}, False)
                self.assertEqual(submitted, [])
                self.assertEqual(plan['planned_calls'], 5)
                settings['batch']['budget_usd'] = plan['reservation_usd'] * .75
                with self.assertRaisesRegex(APIError, 'budget guard'):
                    extract_batches(*args, {}, True)
                self.assertEqual(submitted, [])
                settings['batch']['budget_usd'] = 1
                result = extract_batches(*args, {}, True)
            self.assertEqual(result['batches_completed'], 3)
            self.assertEqual([r['product_id'] for r in read_records(folder / 'products.parquet')], list(items))

    def test_estimated_budget_is_shared_by_inflight_jobs(self):
        with tempfile.TemporaryDirectory() as directory:
            cfg = dict(CONFIG, budget_usd=.00011, estimated_usd_per_product=.00005,
                       allow_estimated_budget=True)
            client = BatchClient(API, cfg, Path(directory))
            client.upload = Mock()
            client.request = Mock(return_value=response(JOB))
            client.transport = Mock(base='https://example.test')
            for pid in ('1', '2'):
                folder = client.folder / pid
                manifest = client.prepare(folder, [(pid, prompt(pid), {})])
                client.start(folder, manifest)
                client.start(folder, manifest)
            self.assertAlmostEqual(client.spent(), .0001)
            folder = client.folder / '3'
            manifest = client.prepare(folder, [('3', prompt('3'), {})])
            with self.assertRaisesRegex(APIError, 'budget guard'):
                client.start(folder, manifest)
            self.assertEqual(client.request.call_count, 2)

    def test_resume_keeps_job_boundaries_after_interruption(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            keywords = {str(i): record(str(i)) for i in range(5)}
            settings = {'api': API, 'batch': {**CONFIG, 'products_per_job': 2}}
            args = (settings, folder, list(keywords), {}, {}, keywords)
            def collect(directory, manifest, state, job):
                for entry in manifest['entries'].values():
                    yield entry['product_id'], {}, entry, ''
            with patch('feature_extraction.pipeline.prepare_request',
                       side_effect=lambda item, *_: prompt(item['product_id'])), \
                 patch('feature_extraction.pipeline.apply_response',
                       side_effect=lambda item, *_: {**item, 'status': 'ready'}), \
                 patch.object(BatchClient, 'start', return_value={}) as start, \
                 patch.object(BatchClient, 'wait', side_effect=[JOB, APIError('stop'), JOB, JOB]), \
                 patch.object(BatchClient, 'collect', side_effect=collect):
                plan = extract_batches(*args, {}, False)
                self.assertEqual(plan['planned_calls'], 5)
                start.assert_not_called()
                with self.assertRaisesRegex(APIError, 'stop'):
                    extract_batches(*args, {}, True)
                saved = {r['product_id']: r for r in read_records(folder / 'products.parquet')}
                self.assertEqual(list(saved), ['0', '1'])
                result = extract_batches(*args, saved, True)
                self.assertEqual(result['batches_completed'], 3)
                self.assertEqual(result['planned_calls'], 0)
                self.assertEqual([call.args[0].name for call in start.call_args_list],
                                 ['000001', '000002', '000003', '000002', '000003'])

    def test_retry_does_not_submit_unstarted_chunks(self):
        with tempfile.TemporaryDirectory() as directory:
            settings = {'api': API, 'batch': dict(CONFIG, retry_missing=True)}
            with patch.object(BatchClient, 'start') as start:
                result = extract_batches(settings, Path(directory), ['1'], {}, {}, {'1': record('1')}, {}, True)
                start.assert_not_called()
                self.assertFalse(result['complete'])

    def test_partial_job_preserves_rows_without_creating_another_batch(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            keywords = {pid: record(pid) for pid in ('a', 'b', 'c')}
            submissions = []

            def start(client, batch_folder, manifest):
                state_path = batch_folder / 'job.json'
                if state_path.exists():
                    self.fail(f'Submitted an existing job again: {batch_folder.name}')
                submissions.append([entry['product_id'] for entry in manifest['entries'].values()])
                return {'name': f'{JOB_NAME}-{batch_folder.name}'}

            def wait(client, batch_folder, state):
                status = 'JOB_STATE_CANCELLED' if batch_folder.name == '000001' else JOB['state']
                job = {**JOB, 'state': status, 'name': state['name']}
                if status == 'JOB_STATE_CANCELLED':
                    job['completionStats'] = {'successfulCount': '1', 'failedCount': '0'}
                return job

            def download(client, bucket, name):
                batch_folder = client.folder / ('000001' if len(submissions) == 1 else '000001-retry-001')
                rows = read_jsonl(batch_folder / 'input.jsonl')
                if len(submissions) == 1:
                    rows = rows[:1]
                for row in rows:
                    row['response'] = {
                        'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': '{}'}]}}],
                        'usageMetadata': {'promptTokenCount': 50, 'candidatesTokenCount': 5},
                    }
                stream = Mock(iter_lines=Mock(return_value=[json.dumps(row) for row in rows]))
                stream.__enter__ = Mock(return_value=stream)
                stream.__exit__ = Mock(return_value=False)
                return stream

            def run_part(records, retry=False):
                return extract_batches({'api': API, 'batch': dict(CONFIG, retry_missing=retry)}, folder, list(keywords), {}, {},
                                       keywords, records, True)

            with patch('feature_extraction.pipeline.prepare_request',
                       side_effect=lambda item, *_: prompt(item['product_id'])), \
                 patch('feature_extraction.pipeline.apply_response',
                       side_effect=lambda original, parsed, metadata, error: {
                           **original, 'status': 'ready', 'llm_metadata': metadata}), \
                 patch.object(BatchClient, 'start', autospec=True, side_effect=start), \
                 patch.object(BatchClient, 'wait', autospec=True, side_effect=wait), \
                 patch.object(BatchClient, 'download', autospec=True, side_effect=download), \
                 patch.object(BatchClient, 'pages', return_value=[{'name': 'predictions.jsonl'}]):
                with self.assertRaisesRegex(APIError, 'no result for 2 products'):
                    run_part({})
                partial = json.loads((folder / 'summary.json').read_text())
                self.assertFalse(partial['complete'])
                self.assertEqual(partial['planned_calls'], 2)
                saved = {item['product_id']: item for item in read_records(folder / 'products.parquet')}
                self.assertEqual(set(saved), {'a'})
                with patch.object(BatchClient, 'start', return_value={'name': JOB_NAME}), \
                     self.assertRaisesRegex(APIError, 'no result for 2 products'):
                    run_part(saved)
                self.assertEqual(submissions, [['a', 'b', 'c']])
                self.assertFalse((folder / 'batch/000002').exists())

                result = run_part(saved, retry=True)
                self.assertEqual(submissions, [['a', 'b', 'c'], ['b', 'c']])
                self.assertTrue(result['complete'])
                self.assertEqual(len(read_records(folder / 'products.parquet')), 3)
                run_part(saved, retry=True)
                self.assertEqual(len(submissions), 2)

    def test_batch_request_refreshes_on_401_and_parallel_upload_retries_transient_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / '000001'
            img1 = Path(directory) / 'img1.png'
            img2 = Path(directory) / 'img2.png'
            img1.write_bytes(b'image-one')
            img2.write_bytes(b'image-two')
            client = BatchClient({**API, 'project': 'test', 'location': 'global', 'timeout_seconds': 10},
                                 CONFIG, folder.parent)

            refreshes = 0
            post_calls = 0

            class FakeHTTPResp:
                def __init__(self, status=200, data=None, content=b''):
                    self.status_code = status
                    self.ok = status == 200
                    self._data = data or {}
                    self.content = content
                    self.text = json.dumps(self._data)

                def json(self):
                    return self._data

                def raise_for_status(self):
                    if self.status_code >= 400:
                        raise RuntimeError(f'HTTP {self.status_code}')

            class FakeVertexSession:
                def __init__(self, api_cfg):
                    self.base = 'https://aiplatform.googleapis.com/v1/projects/test/locations/global'
                    self.session = self

                def refresh(self):
                    nonlocal refreshes
                    refreshes += 1

                def request(self, method, url, timeout=None, **kwargs):
                    nonlocal post_calls
                    post_calls += 1
                    if post_calls == 1:
                        return FakeHTTPResp(401)
                    if post_calls == 2:
                        return FakeHTTPResp(503)
                    return FakeHTTPResp(200, JOB)

            p1 = {**prompt('1'), 'parts': [{'text': '1'}, {'local_image_path': str(img1)}]}
            p2 = {**prompt('2'), 'parts': [{'text': '2'}, {'local_image_path': str(img2)}]}
            manifest = client.prepare(folder, [('1', p1, {}), ('2', p2, {})])
            with patch('feature_extraction.llm.batch.VertexSession', FakeVertexSession), \
                 patch('feature_extraction.llm.batch.time.sleep'):
                state = client.start(folder, manifest)
            self.assertEqual(state['name'], JOB_NAME)
            self.assertGreaterEqual(refreshes, 1)
            self.assertEqual(len(client.uploaded), 3)
