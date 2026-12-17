"""Evaluate Flash-Lite using saved keyword predictions from the same run."""
import argparse
import copy
import hashlib
import json
from pathlib import Path

from .client import APIError, ExtractionClient
from .evaluation import evaluate, summarize
from .prompt_builder import build_prompt
from ..shared.common import BASE, DEFAULT_OUTPUT, ROOT, freeze_manifest, load_dataset, read_json
from ..shared.config_io import read_yaml
from ..shared.storage import write_json


def load_keyword_output(output, rows):
    folder = output / 'keywords'
    if not (folder / 'products.json').is_file():
        raise ValueError(f'Run evaluation.feature_extraction.keywords.run first with --output {output}')
    records = read_json(folder / 'products.json')
    if len(records) != len(rows):
        raise ValueError('Keyword sample size mismatch')
    for row, record in zip(rows, records):
        product = row['product']
        prediction = record['prediction']
        if (record['product_id'] != product['product_id'] or record['category'] != product['category']
                or any(prediction[k] != product[k] for k in ('product_id', 'category', 'section'))):
            raise ValueError('Keyword product identity or order mismatch')
    return records


def prepare(output, budget, rows, keywords):
    settings = read_yaml(BASE / 'config/extraction.yaml')
    if settings['variant'] != 'lite_low_medium' or settings['references']:
        raise ValueError('This evaluation is frozen to lite_low_medium without references')
    cfg = copy.deepcopy(settings['api'])
    if (cfg['model'], cfg['thinking_level'], cfg['media_resolution'], cfg['temperature']) != (
            'gemini-3.5-flash-lite', 'LOW', 'MEDIA_RESOLUTION_MEDIUM', 0):
        raise ValueError('Selected model configuration changed')
    cfg.update(budget_usd=budget, max_attempts=1)
    jobs, image_hashes = [], {}
    for row, record in zip(rows, keywords):
        original = record['prediction']
        if original['status'] == 'excluded' or set(original['features']) == set(row['annotation']['features']):
            continue
        images = [str((ROOT / settings['image_root'] / path).resolve()) for path in row['product']['images']]
        # build_prompt never receives annotation values.
        prompt = build_prompt(original, row['product'], images)
        prompt['generation_config'].update(temperature=cfg['temperature'],
            thinkingConfig={'thinkingLevel': cfg['thinking_level']}, mediaResolution=cfg['media_resolution'])
        for path in images:
            image_hashes[path] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        jobs.append((row, original, prompt))
    manifest = dict(product_ids=[r['product']['product_id'] for r in rows],
        configuration=cfg, references=False, image_hashes=image_hashes)
    # A previous run may use the same dataset and model with different prompts.
    for row, _, prompt in jobs:
        path = output / 'llm/prompts' / (row['product']['product_id'] + '.json')
        if path.exists() and json.loads(path.read_text())['prompt'] != prompt:
            raise ValueError(f'Saved prompt differs at {path}. Use --output with a new directory.')
    freeze_manifest(output, manifest)
    for row, _, prompt in jobs:
        write_json(output / 'llm/prompts' / (row['product']['product_id']+'.json'),
                   dict(prompt=prompt, context=dict(neighbors=[], references_enabled=False)))
    write_json(output / 'plan.json', dict(products=len(rows), llm_calls=len(jobs), references=False,
                                        variant='lite_low_medium', budget_usd=budget))
    return jobs, cfg


def execute(output, jobs, config):
    client = ExtractionClient(config, output/'llm/requests')
    results = []
    try:
        for row, original, prompt in jobs:
            pid = original['product_id']
            prior = sorted(client.folder.glob(f'{pid}_attempt_*.json'), key=lambda p:int(p.stem.rsplit('_',1)[-1]))
            saved = json.loads(prior[-1].read_text()) if prior else {}
            if saved.get('status') in ('invalid_response', 'transport_uncertain'):
                result = evaluate(row, original, None, saved, saved.get('error', saved['status']))
            else:
                try:
                    parsed, attempt = client.generate(pid, prompt, dict(neighbors=[], references_enabled=False))
                    result = evaluate(row, original, parsed, attempt)
                except APIError as error:
                    paths = sorted(client.folder.glob(f'{pid}_attempt_*.json'), key=lambda p:int(p.stem.rsplit('_',1)[-1]))
                    attempt = json.loads(paths[-1].read_text()) if paths else {}
                    if attempt.get('status') not in ('invalid_response', 'transport_uncertain'):
                        write_json(output/'llm/error.json', dict(product_id=pid, error=str(error)))
                        raise
                    result = evaluate(row, original, None, attempt, str(error))
            results.append(result)
            write_json(output/'llm/products.json', results)
            print(f'LLM: {len(results)}/{len(jobs)} {pid}', flush=True)
    finally:
        summary = summarize(results, len(jobs), client.spent())
        summary['complete'] = len(results) == len(jobs)
        write_json(output / 'llm/summary.json', summary)
        write_json(output / 'summary.json', dict(
            mode='online', variants={'lite_low_medium': summary},
            accounted_usd=summary['accounted_usd'], budget_usd=config['budget_usd'],
            complete=summary['complete']))


def parse_args(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT, help='Evaluation run directory')
    parser.add_argument('--budget-usd', type=float, default=2.)
    parser.add_argument('--execute', action='store_true', help='Allow paid LLM calls for the prepared products')
    args = parser.parse_args()
    if not 0 < args.budget_usd < float('inf'):
        parser.error('Budget must be positive and finite')
    return args


def run(args, jobs, config):
    if args.execute:
        execute(args.output, jobs, config)
    else:
        print(f'Prepared {len(jobs)} LLM prompts. No API requests made.')


def main():
    args = parse_args(__doc__)
    rows = load_dataset()
    keywords = load_keyword_output(args.output, rows)
    jobs, config = prepare(args.output, args.budget_usd, rows, keywords)
    run(args, jobs, config)


if __name__ == '__main__':
    main()
