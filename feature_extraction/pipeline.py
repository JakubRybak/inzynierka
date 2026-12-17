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
    settings = {k: v for k, v in settings.items() if k not in {'embeddings', 'embedding_api'}}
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
            if any(previous[key] != settings['batch'][key] for key in ('bucket', 'prefix')):
                raise ValueError('Batch storage configuration changed; choose a new run name')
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
                      'generation_config', 'usage', 'estimated_usd', 'accounted_usd', 'status', 'batch_job')
            record['llm_metadata'] = {key: metadata[key] for key in fields if key in metadata}
            return record
        except (ValueError, KeyError, TypeError) as exc:
            error = str(exc)
    record = uniform(original, 'llm')
    record.update(status='needs_review', product_status='processing_error', product_reason=error,
                  llm_metadata={key: metadata[key] for key in ('call_id', 'model', 'batch_job', 'estimated_usd', 'accounted_usd', 'status')
                                if key in metadata})
    return record


def extract_batches(settings, folder, ids, source, images, keywords, records, execute):
    """Keep job membership stable across retries, including partial responses."""
    client = BatchClient(settings['api'], settings['batch'], folder / 'batch')
    for pid in ids:
        if pid not in records and keywords[pid]['status'] in {'excluded', 'ready'}:
            records[pid] = uniform(keywords[pid], 'keywords')
    candidates = [pid for pid in ids if keywords[pid]['status'] == 'pending']
    size = settings['batch']['products_per_job']
    planned = sum(pid not in records for pid in candidates)
    reservation = 0
    active_batch = None
    completed = 0
    try:
        for offset in range(0, len(candidates), size):
            chunk = candidates[offset:offset + size]
            if all(pid in records for pid in chunk):
                completed += 1
                continue
            batch_folder = client.folder / f'{offset // size + 1:06d}'
            manifest_path = batch_folder / 'manifest.json'
            if manifest_path.exists():
                manifest = json.loads(manifest_path.read_text())
                if [e['product_id'] for e in manifest['entries'].values()] != chunk:
                    raise ValueError(f'Batch membership changed: {batch_folder}')
            else:
                prompts = ((pid, prepare_request(keywords[pid], source, images, settings['api']), {})
                           for pid in chunk)
                manifest = client.prepare(batch_folder, prompts)
            if not execute:
                reservation += manifest['reservation_usd']
                continue
            active_batch = batch_folder.name
            reservation = manifest['reservation_usd']
            state = client.start(batch_folder, manifest)
            job = client.wait(batch_folder, state)
            for pid, parsed, metadata, error in client.collect(batch_folder, manifest, state, job):
                if pid not in records:
                    records[pid] = apply_response(keywords[pid], parsed, metadata, error)
                    planned -= 1
            missing = sum(pid not in records for pid in chunk)
            if missing:
                raise APIError(f'Batch returned no result for {missing} products. '
                               'Available results were saved. Resume to collect the same job; '
                               'no additional batch will be submitted')
            active_batch = None
            reservation = 0
            completed += 1
    finally:
        write_records(folder / 'products.parquet', (records[pid] for pid in ids if pid in records))
        summary = {'mode': 'batch', 'execute': execute, 'selected': len(ids), 'saved': len(records),
                   'complete': len(records) == len(ids), 'batches_completed': completed,
                   'active_batch': active_batch, 'planned_calls': planned, 'reservation_usd': reservation,
                   'statuses': dict(Counter(r['status'] for r in records.values())),
                   'accounted_usd': client.spent()}
        write_json(folder / 'summary.json', summary)
    return summary
