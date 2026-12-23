"""Extract features with isolated, resumable online and batch runs."""
import fcntl
import json
from collections import Counter
from pathlib import Path

from .shared.data import load_inputs
from .keywords.engine import extract_product
from .shared.validation import validate
from .llm.batch import BatchClient
from .llm.client import APIError, ExtractionClient
from .llm.prompt_builder import build_prompt
from .llm.validation import merge_result
from .shared.settings import validate_batch_settings
from .shared.storage import read_records, write_json, write_records


def uniform(record, origin):
    columns = ['product_id', 'brand', 'section', 'category', 'features', 'feature_metadata', 'status', 'exclusion_reasons']
    return {**{key: record[key] for key in columns}, 'product_status': record.get('product_status', 'ok'),
            'product_reason': record.get('product_reason', ''),
            'outside_schema_reasons': record.get('outside_schema_reasons', {}),
            'llm_metadata': record.get('llm_metadata', {}), 'annotation_origin': origin}


def run(settings, run_name, stage='all', execute=False, limit=None, mode='batch'):
    if mode not in {'online', 'batch'}:
        raise ValueError(f'Unknown extraction mode: {mode}')
    if mode == 'batch' and stage != 'keywords':
        validate_batch_settings(settings)
    if not run_name.replace('_', '').replace('-', '').isalnum():
        raise ValueError('Run name must contain letters, digits, underscores or hyphens')
    folder = Path(settings['results']) / 'runs' / run_name
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / '.run.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        catalog = load_inputs(settings, limit)
        return extract(settings, folder, stage, execute, mode, catalog)


def extract(settings, folder, stage, execute, mode, catalog):
    ids, source, images, configs, schemas = catalog
    keywords = {pid: extract_product(source[pid], configs[(source[pid]['section'], source[pid]['category'])],
                                     schemas[(source[pid]['section'], source[pid]['category'])])
                for pid in ids}
    validate(list(keywords.values()), schemas)
    snapshot = folder / 'config.json'
    saved_snapshot = json.loads(snapshot.read_text()) if snapshot.exists() else None
    if saved_snapshot:
        if saved_snapshot['product_ids'] != ids:
            raise ValueError('Product selection changed; choose a new run name')
        if saved_snapshot['stage'] != 'keywords' and saved_snapshot['mode'] != mode:
            raise ValueError('Execution mode changed; choose a new run name')
        # Prepared batch requests contain absolute Cloud Storage URIs.
        if saved_snapshot['stage'] != 'keywords' and mode == 'batch':
            previous = saved_snapshot['settings']['batch']
            if any(previous[key] != settings['batch'][key] for key in ('bucket', 'prefix', 'products_per_job')):
                raise ValueError('Batch storage configuration changed; choose a new run name')
    if mode == 'batch' and settings.get('batch', {}).get('retry_missing') and not saved_snapshot:
        raise ValueError('--retry-missing requires an existing batch run')
    records = {r['product_id']: r for r in read_records(folder / 'products.parquet')
               if r.get('annotation_origin') != 'keywords' or r['status'] != 'pending'}
    if stage == 'keywords' and (
            (saved_snapshot and saved_snapshot.get('stage', 'keywords') != 'keywords')
            or (folder / 'requests').exists()
            or any(r.get('annotation_origin') != 'keywords' for r in records.values())):
        raise ValueError('This run already contains LLM preparation or results; use a separate keyword run name')
    write_json(snapshot, {'settings': settings, 'product_ids': ids,
                          'mode': mode, 'stage': stage})
    if stage == 'keywords':
        results = [uniform(keywords[pid], 'keywords') for pid in ids]
        write_records(folder / 'products.parquet', results)
        summary = {'stage': stage, 'products': len(results), 'statuses': dict(Counter(r['status'] for r in results))}
        write_json(folder / 'summary.json', summary)
        return summary
    if mode == 'batch':
        return extract_batches(settings, folder, ids, source, images, keywords, records, execute)
    client = ExtractionClient(settings['api'], folder / 'requests') if execute else None
    planned = 0
    try:
        for pid in ids:
            if pid in records:
                continue
            original = keywords[pid]
            if original['status'] in {'excluded', 'ready'}:
                records[pid] = uniform(original, 'keywords')
                continue
            prompt = prepare_request(original, source, images, settings['api'])
            write_json(folder / 'requests' / f'{pid}_prompt.json', prompt)
            planned += 1
            if not execute:
                continue
            parsed, metadata = client.generate(pid, prompt, {})
            record = apply_response(original, parsed, metadata)
            records[pid] = record
            write_records(folder / 'products.parquet', [records[p] for p in ids if p in records])
            print(f'{len(records)}/{len(ids)} {pid} {record["status"]}', flush=True)
    finally:
        write_records(folder / 'products.parquet', [records[p] for p in ids if p in records])
        summary = {'stage': stage, 'execute': execute, 'selected': len(ids), 'saved': len(records),
                   'planned_calls_this_invocation': planned, 'complete': execute and len(records) == len(ids),
                   'statuses': dict(Counter(r['status'] for r in records.values())),
                   'accounted_usd': client.spent() if client else 0}
        write_json(folder / 'summary.json', summary)
    return summary


def prepare_request(record, source, images, api):
    pid = record['product_id']
    prompt = build_prompt(record, source[pid], [r['path'] for r in images[pid]])
    prompt['generation_config'].update(thinkingConfig={'thinkingLevel': api['thinking_level']},
                                       mediaResolution=api['media_resolution'])
    if 'temperature' in api:
        prompt['generation_config']['temperature'] = api['temperature']
    return prompt


def apply_response(original, parsed, metadata, error=''):
    if not error:
        try:
            record = merge_result(original, parsed, metadata)
            fields = ('call_id', 'model',
                      'generation_config', 'usage', 'timing', 'cost', 'estimated_usd', 'accounted_usd', 'status', 'batch_job')
            record['llm_metadata'] = {key: metadata[key] for key in fields if key in metadata}
            return record
        except (ValueError, KeyError, TypeError) as exc:
            error = str(exc)
    record = uniform(original, 'llm')
    record.update(status='needs_review', product_status='processing_error', product_reason=error,
                  llm_metadata={key: metadata[key] for key in ('call_id', 'model', 'batch_job', 'usage', 'timing', 'cost', 'estimated_usd', 'accounted_usd', 'status')
                                if key in metadata})
    return record


def pending_batch(client, number, chunk, records):
    """Only a saved terminal job with reconciled counts permits a new paid retry."""
    base = f'{number:06d}'
    folder = client.folder / base
    attempt = 0
    while (folder / 'job.json').exists():
        state = json.loads((folder / 'job.json').read_text())
        if not state.get('confirmed_unprocessed'):
            break
        remaining = [pid for pid in chunk if pid not in records]
        # Recover a missing local checkpoint from the original output first.
        if not set(remaining).issubset(state['missing_product_ids']):
            break
        attempt += 1
        retry = client.folder / f'{base}-retry-{attempt:03d}'
        if not client.config.get('retry_missing') and not (retry / 'job.json').exists():
            break
        folder, chunk = retry, state['missing_product_ids']
    return folder, chunk


def category_chunks(ids, keywords, size):
    """Keep category and product order stable even when some results are already saved."""
    groups = {}
    for pid in ids:
        item = keywords[pid]
        if item['status'] == 'pending':
            groups.setdefault(item['category'], []).append(pid)
    for products in groups.values():
        for offset in range(0, len(products), size):
            yield products[offset:offset + size]


def extract_batches(settings, folder, ids, source, images, keywords, records, execute):
    """Keep job membership stable across retries, including partial responses."""
    client = BatchClient(settings['api'], settings['batch'], folder / 'batch')
    for pid in ids:
        if pid not in records and keywords[pid]['status'] in {'excluded', 'ready'}:
            records[pid] = uniform(keywords[pid], 'keywords')
    chunks = list(category_chunks(ids, keywords, settings['batch']['products_per_job']))
    planned = sum(pid not in records for chunk in chunks for pid in chunk)
    forecast = reservation = 0
    queue = []
    active_batch = None
    completed = 0
    try:
        for number, chunk in enumerate(chunks, 1):
            if all(pid in records for pid in chunk):
                completed += 1
                continue
            batch_folder, chunk = pending_batch(client, number, chunk, records)
            if settings['batch'].get('retry_missing') and not (batch_folder / 'job.json').exists():
                if '-retry-' not in batch_folder.name:
                    # An untouched chunk is not a retry.
                    continue
                if any(pid in records for pid in chunk):
                    raise APIError('Retry selection includes saved products. Refusing duplicate submission.')
            manifest_path = batch_folder / 'manifest.json'
            if manifest_path.exists():
                manifest = json.loads(manifest_path.read_text())
                if [e['product_id'] for e in manifest['entries'].values()] != chunk:
                    raise ValueError(f'Batch membership changed: {batch_folder}')
            else:
                prompts = ((pid, prepare_request(keywords[pid], source, images, settings['api']), {})
                           for pid in chunk)
                manifest = client.prepare(batch_folder, prompts)
            if not (batch_folder / 'job.json').exists():
                forecast += client.forecast(manifest)
                reservation += manifest['reservation_usd']
            if execute:
                queue.append((batch_folder, chunk))

        # Keep only paths and IDs in memory while jobs run concurrently on Vertex AI.
        if queue and reservation:
            client.check_budget(forecast, reservation)
        submitted = []
        for batch_folder, chunk in queue:
            active_batch = batch_folder.name
            manifest = json.loads((batch_folder / 'manifest.json').read_text())
            state = client.start(batch_folder, manifest)
            submitted.append((batch_folder, chunk, state))

        for batch_folder, chunk, state in submitted:
            active_batch = batch_folder.name
            manifest = json.loads((batch_folder / 'manifest.json').read_text())
            job = client.wait(batch_folder, state)
            for pid, parsed, metadata, error in client.collect(batch_folder, manifest, state, job):
                if pid not in records:
                    records[pid] = apply_response(keywords[pid], parsed, metadata, error)
                    planned -= 1
            missing = sum(pid not in records for pid in chunk)
            if missing:
                path = batch_folder / 'job.json'
                confirmed = path.exists() and json.loads(path.read_text()).get('confirmed_unprocessed')
                action = ('Resume with --retry-missing to submit only confirmed missing products.'
                          if confirmed else 'Resume to collect the same job. No new submission is safe yet.')
                raise APIError(f'Batch returned no result for {missing} products. Available results were saved. {action}')
            active_batch = None
            completed += 1
    finally:
        write_records(folder / 'products.parquet', (records[pid] for pid in ids if pid in records))
        summary = {'mode': 'batch', 'execute': execute, 'selected': len(ids), 'saved': len(records),
                   'complete': len(records) == len(ids), 'batches_completed': completed,
                   'active_batch': active_batch, 'planned_calls': planned, 'reservation_usd': reservation,
                   'forecast_usd': forecast,
                   'statuses': dict(Counter(r['status'] for r in records.values())),
                   'accounted_usd': client.spent()}
        write_json(folder / 'summary.json', summary)
    return summary
