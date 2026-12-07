"""Frozen keywords -> Flash-Lite LOW/MEDIUM, without references."""
import argparse
import copy
import hashlib
import json
from pathlib import Path

from .keywords.engine import load_config, extract_product
from .llm.client import APIError, ExtractionClient
from .llm.evaluation import evaluate
from .llm.prompt_builder import build_prompt
from .metrics import summarize
from .schema import load_schemas
from .shared.common import BASE, ROOT, load_dataset, fingerprint, code_fingerprint, checks, freeze_manifest
from .shared.storage import write_json
from .validate_dataset import validate


def keyword_results(rows):
    schemas, _ = load_schemas()
    rules, _ = load_config(BASE / 'keywords/definitions', schemas)
    results = []
    for row in rows:
        product = row['product']; key = product['section'], product['category']
        predicted = extract_product(product, rules[key], schemas[key])
        results.append(dict(product_id=product['product_id'], category=product['category'],
            prediction=predicted, checks=checks(row['annotation']['features'], predicted['features'],
                                               schemas[key], predicted['feature_metadata'])))
    return results


def prepare(output, budget):
    validate()
    rows = load_dataset()
    settings = json.loads((BASE / 'config/extraction.json').read_text())
    if settings['variant'] != 'lite_low_medium' or settings['references']:
        raise ValueError('This evaluation is frozen to lite_low_medium without references')
    cfg = copy.deepcopy(settings['api'])
    if (cfg['model'], cfg['thinking_level'], cfg['media_resolution'], cfg['temperature']) != (
            'gemini-3.5-flash-lite', 'LOW', 'MEDIA_RESOLUTION_MEDIUM', 0):
        raise ValueError('Selected model configuration changed')
    cfg.update(budget_usd=budget, max_attempts=1)
    keywords = keyword_results(rows)
    jobs, image_hashes = [], {}
    for row, record in zip(rows, keywords):
        original = record['prediction']
        if original['status'] == 'excluded' or set(original['features']) == set(row['annotation']['features']):
            continue
        images = [str((ROOT / settings['image_root'] / path).resolve()) for path in row['product']['images']]
        # build_prompt never receives annotation values.
        prompt = build_prompt(original, row['product'], images, [], use_references=False)
        prompt['generation_config'].update(temperature=cfg['temperature'],
            thinkingConfig={'thinkingLevel': cfg['thinking_level']}, mediaResolution=cfg['media_resolution'])
        for path in images:
            image_hashes[path] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        jobs.append((row, original, prompt))
    manifest = dict(dataset_sha256=fingerprint(rows), code_sha256=code_fingerprint(),
        keywords_sha256=fingerprint(keywords), product_ids=[r['product']['product_id'] for r in rows],
        configuration=cfg, references=False, image_hashes=image_hashes,
        prompts_sha256=fingerprint([p for _, _, p in jobs]))
    freeze_manifest(output, manifest)
    write_json(output / 'keywords/products.json', keywords)
    summary = summarize(keywords)
    summary.update(products=len(rows), excluded=sum(r['prediction']['status']=='excluded' for r in keywords),
        selection_conditioned_on_main_composition=True, annotation_status='draft_assistant_review_not_human_verified')
    write_json(output / 'keywords/summary.json', summary)
    for row, _, prompt in jobs:
        write_json(output / 'llm/prompts' / (row['product']['product_id']+'.json'),
                   dict(prompt=prompt, context=dict(neighbors=[], references_enabled=False)))
    write_json(output / 'plan.json', dict(products=len(rows), llm_calls=len(jobs), references=False,
                                        variant='lite_low_medium', budget_usd=budget))
    return rows, keywords, jobs, cfg


def final_results(rows, keywords, llm_results):
    completed = {r['product_id']: r for r in llm_results}
    results = []
    for row, record in zip(rows, keywords):
        original = record['prediction']; result = completed.get(record['product_id'])
        predicted = copy.deepcopy(original['features'])
        if original['status']=='excluded':
            status = 'excluded'; predicted = {}
        elif result is None:
            status = 'ready' if set(predicted)==set(row['annotation']['features']) else 'pending'
        elif result['response_valid'] and result['completed_product'] is not None:
            status = 'needs_review' if 'outside_schema' in result['completed_product'].values() else 'ready'
            predicted = {k:v for k,v in result['completed_product'].items() if v != 'outside_schema'}
            if any(predicted.get(k) != v for k,v in original['features'].items()):
                raise ValueError('LLM overwrote a rule assignment')
        elif result['response_valid']:
            status = 'rejected_by_llm'; predicted = {}
        else:
            status = 'needs_review'  # Keep rule assignments; no credit for invalid LLM features.
        results.append(dict(product_id=record['product_id'], category=record['category'], status=status,
            features=predicted, checks=checks(row['annotation']['features'], predicted, row['annotation']['features'])))
    return results


def report(output, rows, keywords, llm_results, complete, expected_calls):
    attempts = [json.loads(p.read_text()) for p in (output/'llm/requests').glob('*_attempt_*.json')]
    known = sum(a.get('estimated_usd', 0) or 0 for a in attempts)
    uncertain = sum(a['accounted_usd'] for a in attempts if a.get('estimated_usd') is None)
    llm_summary = summarize(llm_results)
    llm_summary.update(expected_calls=expected_calls, processed_products=len(llm_results),
        received_responses=sum(r['response'] is not None for r in llm_results),
        valid_responses=sum(r['response_valid'] for r in llm_results), complete=complete,
        known_cost_usd=known, uncertain_reservation_usd=uncertain, accounted_usd=known+uncertain,
        usage={k:sum(a.get('usage',{}).get(k,0) for a in attempts)
               for k in ('promptTokenCount','candidatesTokenCount','thoughtsTokenCount')})
    final = final_results(rows, keywords, llm_results)
    combined = summarize(final)
    combined.update(complete=complete, products=len(rows), ready_products=sum(r['status']=='ready' for r in final),
        all_features_correct=sum(all(c['correct'] for c in r['checks']) for r in final))
    write_json(output/'llm/products.json', llm_results)
    write_json(output/'llm/summary.json', llm_summary)
    write_json(output/'combined/products.json', final)
    write_json(output/'combined/summary.json', combined)
    keyword_summary = json.loads((output/'keywords/summary.json').read_text())
    write_json(output/'summary.json', dict(complete=complete,
        keywords=keyword_summary, llm=llm_summary, combined=combined))
    lines = ['# Feature extraction evaluation', '',
        f'Execution processed all scheduled LLM products: {complete}. '
        f'Received: {llm_summary["received_responses"]}/{expected_calls}; '
        f'valid: {llm_summary["valid_responses"]}/{expected_calls}.', '',
        '| Stage | Feature accuracy (all) | Accuracy when assigned | Coverage | Macro-F1 | Weighted F1 | Label micro-F1 |',
        '|---|---:|---:|---:|---:|---:|---:|']
    def pct(value):
        return 'n/a' if value is None else f'{100*value:.2f}%'
    for name, summary in [('Keywords', keyword_summary), ('LLM: missing features', llm_summary), ('Combined', combined)]:
        overall = summary['metrics'].get('all', {})
        values = [overall.get(key) for key in ('accuracy_all','accuracy_assigned','coverage')]
        values += [summary['f1'].get(key) for key in ('macro_f1','weighted_f1','label_micro_f1')]
        lines.append('| ' + name + ' | ' + ' | '.join(pct(v) for v in values) + ' |')
    lines += ['', f'Known generation cost: ${known:.6f}; uncertain reservations: ${uncertain:.6f}.', '',
        'Rule assignments are preserved after invalid LLM output; only missing features receive zero credit. '
        'A valid product-level rejection yields no final features. Unprocessed calls remain pending. '
        'Complete means all scheduled products processed, not that every API response was received.', '',
        'F1 definitions are embedded in summary.json. Percentage-composition checks use exact-match accuracy, '
        'not label F1. Draft annotations have not been independently human-verified. '
        'The sample was conditioned on successful main-composition parsing.']
    (output/'REPORT.md').write_text('\n'.join(lines)+'\n')


def execute(output, rows, keywords, jobs, config):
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
        report(output, rows, keywords, results, len(results)==len(jobs), len(jobs))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE/'results/lite_low_medium')
    parser.add_argument('--budget-usd', type=float, default=2.)
    parser.add_argument('--execute', action='store_true', help='Allow paid LLM calls after rule extraction')
    args = parser.parse_args()
    if not 0 < args.budget_usd < float('inf'):
        parser.error('Budget must be positive and finite')
    rows, keywords, jobs, config = prepare(args.output, args.budget_usd)
    if args.execute:
        execute(args.output, rows, keywords, jobs, config)
    else:
        print(f'Prepared keywords and {len(jobs)} LLM prompts. No API requests made.')


if __name__ == '__main__':
    main()
