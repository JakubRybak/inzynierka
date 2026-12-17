"""Plan or execute Gemini comparisons on frozen keyword output."""
import argparse
import hashlib
import fcntl
import uuid
from pathlib import Path

from ..shared.settings import load_settings
from ..shared.storage import write_json
from ..shared.data import load_inputs
from .batch import BatchClient
from .client import APIError, ExtractionClient
from .prompt_builder import build_prompt
from .references import ReferenceBank
from ..shared.common import BASE, DATASET, read_json, load_dataset, freeze_manifest
from .evaluation import evaluate, summarize


def configurations(matrix, names, resolutions, settings):
    definitions = matrix['variants']
    known = {v['name'] for v in definitions}
    if names and set(names) - known:
        raise ValueError(f'Unknown variant: {set(names) - known}')
    for variant in definitions:
        if names and variant['name'] not in names:
            continue
        for resolution in resolutions or matrix['media_resolutions']:
            if resolution not in {'LOW', 'MEDIUM'}:
                raise ValueError('Resolution must be LOW or MEDIUM')
            config = settings['api'].copy()
            config.update({k: v for k, v in variant.items() if k != 'name'})
            config['media_resolution'] = 'MEDIA_RESOLUTION_' + resolution
            yield variant['name'] + '_' + resolution.lower(), config


def load_keyword_output(folder, rows):
    records = read_json(folder / 'products.json')
    ids = [r['product_id'] for r in records]
    expected_ids = {r['product']['product_id'] for r in rows}
    if len(ids) != len(set(ids)) or set(ids) != expected_ids:
        raise ValueError('Keyword output must contain the same 220 unique products')
    result = {r['product_id']: r['prediction'] for r in records}
    for row in rows:
        product = row['product']; pred = result[product['product_id']]
        if (pred['product_id'], pred['category'], pred['section']) != (product['product_id'], product['category'], product['section']):
            raise ValueError('Keyword identity mismatch')
    return result


def reference_bank(settings, rows):
    ids, source, images, seeds = load_inputs(settings, rows)
    return ReferenceBank(seeds, source, images, settings['embeddings'], ids)


def spent(folder):
    return sum(read_json(p)['accounted_usd']
               for pattern in ('*/requests/*_attempt_*.json', '*/batch/*/job.json')
               for p in folder.glob(pattern))


def prepare(args):
    rows = load_dataset(args.dataset)
    keywords = load_keyword_output(args.keywords, rows)
    if args.limit_per_category:
        counts = {}
        subset = []
        for row in sorted(rows, key=lambda r: (r['product']['category'], r['product']['product_id'])):
            category = row['product']['category']
            if counts.get(category, 0) < args.limit_per_category:
                subset.append(row)
                counts[category] = counts.get(category, 0) + 1
    else:
        subset = rows
    settings = load_settings()
    if args.budget_usd is None:
        args.budget_usd = settings['api']['budget_usd']
    if not 0 < args.budget_usd < float('inf'):
        raise ValueError('Budget must be positive and finite')
    matrix = read_json(args.variants_file)
    configs = list(configurations(matrix, args.variants, args.resolutions, settings))
    args.output.mkdir(parents=True, exist_ok=True)
    bank = reference_bank(settings, rows) if args.references else None
    plan, image_hashes = [], {}
    for name, config in configs:
        jobs = []
        for row in subset:
            product = row['product']; pid = product['product_id']; original = keywords[pid]
            if original['status'] == 'excluded' or set(original['features']) == set(row['annotation']['features']):
                continue
            images = [str((Path(settings['dataset']) / path).resolve()) for path in product['images']]
            examples, neighbors = bank.examples(original) if bank else ([], [])
            prompt = build_prompt(original, product, images, examples, use_references=args.references)
            prompt['generation_config'].update(
                thinkingConfig={'thinkingLevel': config['thinking_level']},
                mediaResolution=config['media_resolution'])
            if 'temperature' in config:
                prompt['generation_config']['temperature'] = config['temperature']
            for part in prompt['parts']:
                if 'local_image_path' in part:
                    path = part['local_image_path']
                    if path not in image_hashes:
                        image_hashes[path] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
            jobs.append((row, original, prompt, {'neighbors': neighbors, 'references_enabled': args.references}))
        plan.append((name, config, jobs))
    manifest = dict(mode=args.mode, references=args.references,
                    product_ids=[r['product']['product_id'] for r in subset],
                    llm_product_ids=[original['product_id'] for _, original, _, _ in plan[0][2]] if plan else [],
                    budget_usd=args.budget_usd, matrix=matrix,
                    configurations=[{'name': n, 'config': c} for n, c, _ in plan],
                    image_hashes=image_hashes)
    if args.mode == 'batch':
        batch = dict(settings['batch'], batch_price_multiplier=matrix['batch_price_multiplier'])
        batch['bucket'] = args.bucket or batch['bucket']
        if not batch['bucket'] or '/' in batch['bucket']:
            raise ValueError('Specify --bucket or batch.bucket without gs://')
        if not batch['prefix'].strip('/') or not 0 < batch['batch_price_multiplier'] <= 1:
            raise ValueError('Invalid batch prefix or price multiplier')
        if type(batch['products_per_job']) is not int or batch['products_per_job'] < 1 or batch['poll_seconds'] <= 0:
            raise ValueError('Batch size and polling interval must be positive')
        existing = args.output / 'manifest.json'
        previous = read_json(existing) if existing.exists() else {}
        manifest['run_id'] = previous.get('run_id') or uuid.uuid4().hex
        manifest['batch'] = batch
    freeze_manifest(args.output, manifest)
    for name, _, jobs in plan:
        for row, _, prompt, context in jobs:
            write_json(args.output / name / 'prompts' / (row['product']['product_id'] + '.json'),
                       dict(prompt=prompt, context=context))
    write_json(args.output / 'plan.json', dict(mode=args.mode, configurations=len(plan), products=len(subset),
               keyword_excluded_products=sum(keywords[r['product']['product_id']]['status'] == 'excluded' for r in subset),
               calls=sum(len(jobs) for _, _, jobs in plan), references=args.references,
               budget_usd=args.budget_usd))
    return plan


def online_results(args, config, jobs, folder):
    client = ExtractionClient(config, folder / 'requests')
    for row, original, prompt, context in jobs:
        # Sequential execution makes the persistent cross-variant budget atomic.
        config['budget_usd'] = args.budget_usd - spent(args.output) + client.spent()
        pid = original['product_id']
        try:
            parsed, attempt = client.generate(pid, prompt, context)
            result = evaluate(row, original, parsed, attempt)
        except APIError as exc:
            paths = sorted(client.folder.glob(f'{pid}_attempt_*.json'),
                           key=lambda p: int(p.stem.rsplit('_', 1)[-1]))
            attempt = read_json(paths[-1]) if paths else {}
            # Persist and score malformed completed responses; never silently retry them.
            if attempt.get('status') != 'invalid_response':
                write_json(folder / 'error.json', dict(product_id=pid, error=str(exc)))
                raise
            result = evaluate(row, original, None, attempt, str(exc))
        yield result


def batch_results(args, config, jobs, folder):
    manifest = read_json(args.output / 'manifest.json')
    batch = manifest['batch']
    client = BatchClient(config, batch, folder / 'batch', manifest['run_id'])
    size = batch['products_per_job']
    for start in range(0, len(jobs), size):
        chunk = jobs[start:start + size]
        directory = client.folder / f'{start // size + 1:04d}'
        prompts = [(original['product_id'], prompt, ctx) for _, original, prompt, ctx in chunk]
        inputs = client.prepare(directory, prompts)
        cache = directory / 'responses.json'
        if cache.exists():
            responses = read_json(cache)
        else:
            state = client.start(directory, inputs, args.budget_usd - spent(args.output))
            job = client.wait(directory, state)
            responses = {pid: (parsed, metadata, error)
                         for pid, parsed, metadata, error in client.collect(directory, inputs, state, job)}
            if len(responses) != len(chunk):
                raise APIError(f'Incomplete batch output in {directory}. No automatic resubmission.')
            write_json(cache, responses)
        for row, original, _, _ in chunk:
            parsed, attempt, error = responses[original['product_id']]
            yield evaluate(row, original, parsed, attempt, error or None)


def variant_spent(folder, mode):
    pattern = 'batch/*/job.json' if mode == 'batch' else 'requests/*_attempt_*.json'
    return sum(read_json(path)['accounted_usd'] for path in folder.glob(pattern))


def execute(args, plan):
    comparison = {}
    try:
        for name, config, jobs in plan:
            folder = args.output / name
            results = []
            try:
                if args.mode == 'batch':
                    stream = batch_results(args, config, jobs, folder)
                else:
                    stream = online_results(args, config, jobs, folder)
                for result in stream:
                    results.append(result)
                    write_json(folder / 'products.json', results)
                    print(f"{name}: {len(results)}/{len(jobs)} {result['product_id']}", flush=True)
            finally:
                summary = summarize(results, len(jobs), variant_spent(folder, args.mode))
                if args.mode == 'batch':
                    summary['seconds'] = None  # Batch jobs have no per-request latency.
                summary['complete'] = len(results) == len(jobs)
                write_json(folder / 'summary.json', summary)
                comparison[name] = summary
    finally:
        write_json(args.output / 'summary.json', dict(mode=args.mode, variants=comparison,
                   accounted_usd=spent(args.output), budget_usd=args.budget_usd,
                   complete=len(comparison) == len(plan) and all(r['complete'] for r in comparison.values())))


def parse_args(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--dataset', type=Path, default=DATASET)
    parser.add_argument('--keywords', type=Path, default=BASE / 'results/keywords')
    parser.add_argument('--variants-file', type=Path, default=BASE / 'config/variants.json')
    parser.add_argument('--variants', nargs='+', help='E.g. lite_medium or flash_low; default all four')
    parser.add_argument('--resolutions', nargs='+', choices=['LOW', 'MEDIUM'])
    parser.add_argument('--output', type=Path, required=True, help='Separate directory for each comparison under experiments/feature_extraction/results/llm/')
    parser.add_argument('--references', action='store_true', help='Use two fixed nearest seed references')
    parser.add_argument('--limit-per-category', type=int, choices=range(1, 11))
    parser.add_argument('--budget-usd', type=float, help='Override the total generation budget from extraction.yaml')
    parser.add_argument('--mode', choices=['online', 'batch'], default='online')
    parser.add_argument('--bucket', help='Private Cloud Storage bucket name for batch jobs')
    parser.add_argument('--execute', action='store_true', help='Allow paid API calls; otherwise only write prompts')
    args = parser.parse_args()
    if args.bucket and args.mode != 'batch':
        parser.error('--bucket requires --mode batch')
    return args


def run(args):
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / '.run.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        plan = prepare(args)
        if args.execute:
            execute(args, plan)
        else:
            print(f'Prepared {sum(len(jobs) for _, _, jobs in plan)} calls. No API calls made.')


def main():
    run(parse_args(__doc__))


if __name__ == '__main__':
    main()
