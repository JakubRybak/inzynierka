"""Run deterministic extraction against the shared frozen dataset. No API calls."""
import argparse
from pathlib import Path

from ..schema import load_schemas
from ..keywords.engine import load_config, extract_product
from ..shared.storage import write_json
from ..shared.common import BASE, DATASET, load_dataset, fingerprint, code_fingerprint, freeze_manifest, checks, metrics


def run(dataset, output):
    rows = load_dataset(dataset)
    schemas, _ = load_schemas()
    rules, _ = load_config(BASE / 'keywords/definitions', schemas)
    manifest = dict(dataset_sha256=fingerprint(rows), code_sha256=code_fingerprint(),
                    product_ids=[r['product']['product_id'] for r in rows], stage='keywords')
    freeze_manifest(output, manifest)
    results = []
    for row in rows:
        product = row['product']
        key = product['section'], product['category']
        prediction = extract_product(product, rules[key], schemas[key])
        results.append(dict(product_id=product['product_id'], category=product['category'],
                            prediction=prediction,
                            checks=checks(row['annotation']['features'], prediction['features'],
                                          schemas[key], prediction['feature_metadata'])))
    write_json(output / 'products.json', results)
    summary = dict(products=len(results), excluded=sum(r['prediction']['status'] == 'excluded' for r in results),
                   metrics=metrics(results), annotations_user_verified=all(r['annotation']['user_verified'] for r in rows),
                   selected_for_keyword_agreement=True)
    write_json(output / 'summary.json', summary)
    print(f'Saved {len(results)} products to {output}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=DATASET)
    parser.add_argument('--output', type=Path, default=BASE / 'keywords/results/baseline')
    args = parser.parse_args()
    run(args.dataset, args.output)


if __name__ == '__main__':
    main()
