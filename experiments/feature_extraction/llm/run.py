"""Plan or execute Gemini comparisons on frozen keyword output."""
import argparse
import copy
import hashlib
from pathlib import Path

from ..shared.settings import load_settings
from ..shared.storage import read_jsonl, write_json
from ..shared.data import load_inputs
from .client import APIError, ExtractionClient
from .prompt_builder import build_prompt
from .references import ReferenceBank
from ..shared.common import BASE, DATASET, read_json, load_dataset, fingerprint, code_fingerprint, freeze_manifest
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
            config = copy.deepcopy(settings['api'])
            config.update({k: v for k, v in variant.items() if k != 'name'})
            config.update(media_resolution='MEDIA_RESOLUTION_' + resolution, max_attempts=1)
            if config['model'] == 'gemini-3.8-flash':
                config.pop('temperature', None)
            yield variant['name'] + '_' + resolution.lower(), config


def load_keyword_output(folder, rows):
    manifest = read_json(folder / 'manifest.json')
    if manifest['dataset_sha256'] != fingerprint(rows):
        raise ValueError('Keyword output uses a different dataset or annotations')
    if manifest['code_sha256'] != code_fingerprint():
        raise ValueError('Code or definitions changed since keyword extraction; regenerate keyword output')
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
    return result, fingerprint(records)


def reference_bank(settings, rows, folder):
    # Fixed independent seed bank; test predictions are never added to it.
    ids = {r['product']['product_id'] for r in rows}
    seeds = read_jsonl(settings['references'])
    if ids & {r['product_id'] for r in seeds}:
        raise ValueError('Test/reference overlap')
    selection = folder / 'selection.csv'
    selection.write_text('product_id\n' + '\n'.join(sorted(ids)) + '\n')
    config = dict(settings, selection=str(selection), categories=sorted({r['product']['category'] for r in rows}))
    _, source, images, seeds, _, _ = load_inputs(config)
    return ReferenceBank(seeds, source, images, settings['embeddings'], ids)


def spent(folder):
    return sum(read_json(p)['accounted_usd']
               for p in folder.glob('*/requests/*_attempt_*.json'))


def prepare(args):
    rows = load_dataset(args.dataset)
    keywords, keyword_hash = load_keyword_output(args.keywords, rows)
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
    settings['sample'] = str(args.dataset.resolve())
    matrix = read_json(args.variants_file)
    configs = list(configurations(matrix, args.variants, args.resolutions, settings))
    args.output.mkdir(parents=True, exist_ok=True)
    bank = reference_bank(settings, rows, args.output) if args.references else None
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
    manifest = dict(dataset_sha256=fingerprint(rows), keywords_sha256=keyword_hash,
                    code_sha256=code_fingerprint(), references=args.references,
                    product_ids=[r['product']['product_id'] for r in subset],
                    llm_product_ids=[original['product_id'] for _, original, _, _ in plan[0][2]] if plan else [],
                    budget_usd=args.budget_usd, matrix=matrix,
                    configurations=[{'name': n, 'config': c} for n, c, _ in plan],
                    image_hashes=image_hashes,
                    prompts_sha256=fingerprint([[n, [p for _, _, p, _ in jobs]] for n, _, jobs in plan]))
    freeze_manifest(args.output, manifest)
    for name, _, jobs in plan:
        for row, _, prompt, context in jobs:
            write_json(args.output / name / 'prompts' / (row['product']['product_id'] + '.json'),
                       dict(prompt=prompt, context=context))
    write_json(args.output / 'plan.json', dict(configurations=len(plan), products=len(subset),
               keyword_excluded_products=sum(keywords[r['product']['product_id']]['status'] == 'excluded' for r in subset),
               calls=sum(len(jobs) for _, _, jobs in plan), references=args.references,
               budget_usd=args.budget_usd))
    return plan


def execute(args, plan):
    comparison = {}
    try:
        for name, config, jobs in plan:
            folder = args.output / name
            client = ExtractionClient(config, folder / 'requests')
            results = []
            try:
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
                    results.append(result)
                    write_json(folder / 'products.json', results)
                    print(f'{name}: {len(results)}/{len(jobs)} {pid}', flush=True)
            finally:
                summary = summarize(results, len(jobs), client.spent())
                summary['complete'] = len(results) == len(jobs)
                write_json(folder / 'summary.json', summary)
                comparison[name] = summary
    finally:
        write_json(args.output / 'summary.json', dict(variants=comparison,
                   accounted_usd=spent(args.output), budget_usd=args.budget_usd,
                   complete=len(comparison) == len(plan) and all(r['complete'] for r in comparison.values())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=DATASET)
    parser.add_argument('--keywords', type=Path, default=BASE / 'keywords/results/baseline')
    parser.add_argument('--variants-file', type=Path, default=BASE / 'config/variants.json')
    parser.add_argument('--variants', nargs='+', help='E.g. lite_medium or flash_low; default all four')
    parser.add_argument('--resolutions', nargs='+', choices=['LOW', 'MEDIUM'])
    parser.add_argument('--output', type=Path, required=True, help='Separate directory for each comparison')
    parser.add_argument('--references', action='store_true', help='Use two fixed nearest seed references')
    parser.add_argument('--limit-per-category', type=int, choices=range(1, 11))
    parser.add_argument('--budget-usd', type=float, default=10.0, help='Total persistent generation budget')
    parser.add_argument('--execute', action='store_true', help='Allow paid API calls; otherwise only write prompts')
    args = parser.parse_args()
    if not 0 < args.budget_usd < float('inf'):
        parser.error('Budget must be positive and finite')
    plan = prepare(args)
    if args.execute:
        execute(args, plan)
    else:
        print(f'Prepared {sum(len(jobs) for _, _, jobs in plan)} calls. No API calls made.')


if __name__ == '__main__':
    main()
