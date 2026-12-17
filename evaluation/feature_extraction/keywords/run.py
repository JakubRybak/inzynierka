"""Evaluate keyword extraction on the fixed sample without calling an API."""
import argparse
from pathlib import Path

from .engine import load_config, extract_product
from ..schema import load_schemas
from ..shared.common import BASE, DEFAULT_OUTPUT, checks, load_dataset, metrics, read_json
from ..shared.storage import write_json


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


def save(output, keywords):
    path = output / 'keywords/products.json'
    if (output / 'manifest.json').exists() and path.exists() and read_json(path) != keywords:
        raise ValueError('Saved keyword predictions differ. Use --output with a new directory.')
    summary = dict(products=len(keywords), metrics=metrics(keywords),
                   excluded=sum(r['prediction']['status'] == 'excluded' for r in keywords))
    write_json(path, keywords)
    write_json(output / 'keywords/summary.json', summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT, help='Evaluation run directory')
    args = parser.parse_args()
    keywords = keyword_results(load_dataset())
    save(args.output, keywords)
    print(f'Saved {len(keywords)} products to {args.output / "keywords"}')


if __name__ == '__main__':
    main()
