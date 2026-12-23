"""Extract and save deterministic features without calling an API."""
import argparse

from .engine import extract_product, load_config
from ..schema import load_schemas
from ..shared.common import BASE, add_dataset_args, load_dataset, read_json, run_lock, save_once


def keyword_results(rows):
    schemas, _ = load_schemas()
    rules, _ = load_config(BASE / 'keywords/definitions', schemas)
    records = []
    for row in rows:
        product = row['product']
        key = product['section'], product['category']
        prediction = extract_product(product, rules[key], schemas[key])
        records.append(dict(product_id=product['product_id'], category=product['category'],
                            prediction=prediction))
    return records


def save(output, rows):
    records = keyword_results(rows)
    save_once(output / 'keywords/products.json', records, 'keyword predictions')
    return records


def load_keyword_output(output, rows):
    path = output / 'keywords/products.json'
    if not path.is_file():
        raise ValueError(f'Run keywords.run first with --output {output}')
    records = read_json(path)
    if len(records) != len(rows):
        raise ValueError('Keyword sample size mismatch')
    for row, record in zip(rows, records):
        product = row['product']
        prediction = record['prediction']
        if (record['product_id'] != product['product_id'] or record['category'] != product['category']
                or any(prediction[k] != product[k] for k in ('product_id', 'category', 'section'))):
            raise ValueError('Keyword product identity or order mismatch')
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_dataset_args(parser)
    args = parser.parse_args()
    with run_lock(args.output):
        records = save(args.output, load_dataset(args.dataset))
    print(f'Saved {len(records)} products to {args.output / "keywords/products.json"}')


if __name__ == '__main__':
    main()
