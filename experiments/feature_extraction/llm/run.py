"""Prepare or execute online extraction from saved keyword predictions."""
import argparse
from pathlib import Path

from ..keywords import run as keywords
from ..shared.common import BASE, add_dataset_args, load_dataset, read_json, run_lock, save_once
from ..shared.data import load_inputs
from ..shared.settings import load_settings
from ..shared.storage import write_json
from .client import ExtractionClient
from .prompt_builder import build_prompt
from .results import product_result
from .references import ReferenceBank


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


def reference_bank(settings, rows):
    ids, source, images, seeds = load_inputs(settings, rows)
    return ReferenceBank(seeds, source, images, settings['embeddings'], ids)


def resume_identity(manifest):
    """Only operational limits may change when resuming an existing run."""
    operational = {'budget_usd', 'timeout_seconds', 'max_attempts', 'retry_delay_seconds'}
    configs = {name: {k: v for k, v in cfg.items() if k not in operational}
               for name, cfg in manifest['configurations'].items()}
    return {**manifest, 'configurations': configs}


def prepare(args, rows, records):
    settings = load_settings()
    if args.budget_usd is not None:
        settings['api']['budget_usd'] = args.budget_usd
    if not 0 < settings['api']['budget_usd'] < float('inf'):
        raise ValueError('Budget must be positive and finite')
    matrix = read_json(args.variants_file)
    configs = list(configurations(matrix, args.variants, args.resolutions, settings))
    if not configs or len({name for name, _ in configs}) != len(configs):
        raise ValueError('Expected distinct model configurations')
    pairs = [(row['product'], record['prediction']) for row, record in zip(rows, records)]
    bank = reference_bank(settings, rows) if args.references else None
    if args.limit_per_category:
        counts = {}
        subset = []
        for product, prediction in sorted(pairs, key=lambda pair: (pair[0]['category'], pair[0]['product_id'])):
            category = product['category']
            if counts.get(category, 0) < args.limit_per_category:
                subset.append((product, prediction))
                counts[category] = counts.get(category, 0) + 1
        pairs = subset
    targets = [(product, pred) for product, pred in pairs if pred['status'] == 'pending']
    plan = []
    for name, config in configs:
        jobs = []
        for product, original in targets:
            images = [str(Path(settings['dataset']) / path) for path in product['images']]
            examples, neighbors = bank.examples(original) if bank else ([], [])
            prompt = build_prompt(original, product, images, examples, use_references=args.references)
            context = {'neighbors': neighbors, 'references_enabled': args.references}
            prompt['generation_config'].update(
                thinkingConfig={'thinkingLevel': config['thinking_level']},
                mediaResolution=config['media_resolution'])
            if 'temperature' in config:
                prompt['generation_config']['temperature'] = config['temperature']
            for part in prompt['parts']:
                if 'local_image_path' in part and not Path(part['local_image_path']).is_file():
                    raise FileNotFoundError(part['local_image_path'])
            jobs.append((original, prompt, context))
        plan.append((name, config, jobs))

    folder = args.output / 'llm'
    manifest = dict(product_ids=[prod['product_id'] for prod, _ in pairs],
                    configurations=dict(configs), references=args.references)
    manifest_path = folder / 'manifest.json'
    previous = read_json(manifest_path) if manifest_path.exists() else None
    if previous is not None and resume_identity(previous) != resume_identity(manifest):
        raise ValueError(f'Saved configuration or selection differs at {manifest_path}. Use --output with a new directory.')
    for name, _, jobs in plan:
        for original, prompt, context in jobs:
            path = folder / name / 'prompts' / (original['product_id'] + '.json')
            save_once(path, dict(prompt=prompt, context=context), 'prompt')
    if previous != manifest:
        write_json(manifest_path, manifest)
    return plan


def spent(folder):
    return sum(read_json(p)['accounted_usd'] for p in folder.glob('*/requests/*_attempt_*.json'))


def execute(output, plan):
    root = output / 'llm'
    for name, config, jobs in plan:
        folder = root / name
        # The configured budget covers every variant in this run.
        client = ExtractionClient(config.copy(), folder / 'requests')
        client.config['budget_usd'] -= spent(root) - client.spent()
        results = []
        for original, prompt, context in jobs:
            pid = original['product_id']
            parsed, attempt = client.generate(pid, prompt, context)
            results.append(product_result(original, parsed, attempt))
            print(f'{name}: {len(results)}/{len(jobs)} {pid} {attempt["status"]}', flush=True)
        # Each paid attempt is already checkpointed by the client.
        write_json(folder / 'products.json', results)


def parse_args(description):
    parser = argparse.ArgumentParser(description=description)
    add_dataset_args(parser)
    parser.add_argument('--variants-file', type=Path, default=BASE / 'config/variants.json')
    parser.add_argument('--variants', nargs='+', help='Run selected model variants')
    parser.add_argument('--resolutions', nargs='+', choices=['LOW', 'MEDIUM'])
    parser.add_argument('--references', action='store_true', help='Use two nearest seed references')
    parser.add_argument('--limit-per-category', type=int, choices=range(1, 11))
    parser.add_argument('--budget-usd', type=float, help='Override the total budget from extraction.yaml')
    parser.add_argument('--execute', action='store_true', help='Allow paid API calls')
    return parser.parse_args()


def run(args, *, extract_keywords=False):
    with run_lock(args.output):
        rows = load_dataset(args.dataset)
        if extract_keywords:
            records = keywords.save(args.output, rows)
        else:
            records = keywords.load_keyword_output(args.output, rows)
        plan = prepare(args, rows, records)
        if args.execute:
            execute(args.output, plan)
        else:
            print(f'Prepared {sum(len(jobs) for _, _, jobs in plan)} calls. No API calls made.')


def main():
    run(parse_args(__doc__))


if __name__ == '__main__':
    main()
