"""Export comparable completed runs to one CSV; no inference."""
import argparse
import csv
import warnings
from pathlib import Path
from ..shared.common import read_json, fingerprint, equal
from .evaluation import summarize


def target_prompt(saved, references):
    """Remove only the explicit reference-example block, retaining target evidence."""
    prompt = saved['prompt']
    parts = prompt['parts']
    if references:
        intro = ('The following two reference products illustrate the requested labels. '
                 'They are not the target. Their labels are examples, not predictions for the target.')
        if len(parts) < 3 or parts[1] != {'text': intro}:
            raise ValueError('Unrecognized reference prompt layout')
        targets = [i for i, part in enumerate(parts)
                   if part.get('text', '').startswith('TARGET PRODUCT\n')]
        if len(targets) != 1 or targets[0] <= 1:
            raise ValueError('Expected exactly one target product')
        block = parts[2:targets[0]]
        labels = [p.get('text', '') for p in block if p.get('text', '').startswith(('REFERENCE 1\n', 'REFERENCE 2\n'))]
        if len(labels) != 2 or not labels[0].startswith('REFERENCE 1\n') or not labels[1].startswith('REFERENCE 2\n'):
            raise ValueError('Expected two reference examples')
        parts = parts[:1] + parts[targets[0]:]
    return {**prompt, 'parts': parts}


def verify_run(folder, manifest, summary):
    """Check saved evaluation against today's metric implementation, without inference."""
    identities = {}
    configs = {item['name']: item['config'] for item in manifest['configurations']}
    for variant, values in summary['variants'].items():
        rows = read_json(folder / variant / 'products.json')
        ids = [row['product_id'] for row in rows]
        if len(ids) != len(set(ids)) or set(ids) != set(manifest.get('llm_product_ids', manifest['product_ids'])):
            raise ValueError(f'Product coverage mismatch: {folder}/{variant}')
        for row in rows:
            for check in row['checks']:
                correct = (check['assigned'] and equal(check['expected'], check['predicted']))
                if bool(correct) != check['correct']:
                    raise ValueError(f'Feature scoring mismatch: {folder}/{variant}')
        recalculated = summarize(rows, len(ids), values['accounted_usd'])
        for key in ('metrics', 'valid_responses', 'validity_rate', 'products_all_requested_correct', 'usage'):
            if recalculated[key] != values[key]:
                raise ValueError(f'Evaluation mismatch ({key}): {folder}/{variant}')
        prompts = {}
        for pid in sorted(ids):
            prompt = target_prompt(read_json(folder / variant / 'prompts' / (pid + '.json')),
                                   manifest['references'])
            # Compare image contents, allowing relocation of the same files.
            prompt = {**prompt, 'parts': [
                {'image_sha256': manifest['image_hashes'][p['local_image_path']]}
                if 'local_image_path' in p else p for p in prompt['parts']]}
            prompts[pid] = prompt
        identities[variant] = (configs[variant], fingerprint(prompts))
    return identities


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', nargs='+', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    records, expected = [], None
    code_hash = None
    variant_identities = {}
    for folder in args.runs:
        manifest, summary = read_json(folder / 'manifest.json'), read_json(folder / 'summary.json')
        identity = (manifest['dataset_sha256'], manifest['keywords_sha256'],
                    sorted(manifest['product_ids']))
        if expected is not None and identity != expected:
            raise ValueError('Runs must share dataset, keyword output and product IDs')
        expected = identity
        if not summary['complete']:
            raise ValueError(f'Incomplete run: {folder}')
        if code_hash is not None and code_hash != manifest['code_sha256']:
            warnings.warn('Run code hashes differ; checking saved metrics, configurations and target prompts.',
                          stacklevel=2)
        code_hash = manifest['code_sha256']
        identities = verify_run(folder, manifest, summary)
        for variant, identity in identities.items():
            if variant in variant_identities and variant_identities[variant] != identity:
                raise ValueError(f'Configuration or target prompt mismatch for {variant}')
            variant_identities[variant] = identity
        for variant, values in summary['variants'].items():
            overall = values['metrics'].get('all', {})
            categories = [v['accuracy_all'] for k, v in values['metrics'].items() if k.startswith('category:')]
            records.append(dict(run=str(folder), variant=variant, references=manifest['references'],
                responses=values['responses'], validity_rate=values['validity_rate'],
                feature_accuracy=overall.get('accuracy_all'),
                accuracy_assigned=overall.get('accuracy_assigned'), coverage=overall.get('coverage'),
                macro_category_accuracy=sum(categories)/len(categories) if categories else None,
                products_all_requested_correct=values['products_all_requested_correct'],
                cost_usd=values['accounted_usd'], seconds=values['seconds'], **values['usage']))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


if __name__ == '__main__':
    main()
