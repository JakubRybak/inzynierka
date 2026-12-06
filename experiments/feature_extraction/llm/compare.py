"""Export comparable completed runs to one CSV; no inference."""
import argparse
import csv
from pathlib import Path
from ..shared.common import read_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('runs', nargs='+', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    records, expected = [], None
    for folder in args.runs:
        manifest, summary = read_json(folder / 'manifest.json'), read_json(folder / 'summary.json')
        identity = (manifest['dataset_sha256'], manifest['keywords_sha256'],
                    manifest['code_sha256'], sorted(manifest['product_ids']))
        if expected is not None and identity != expected:
            raise ValueError('Runs must share dataset, code, keyword output and product IDs')
        expected = identity
        if not summary['complete']:
            raise ValueError(f'Incomplete run: {folder}')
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
