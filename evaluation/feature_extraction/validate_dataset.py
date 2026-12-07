"""Offline structural validation of independently assigned draft annotations."""
import collections
import hashlib
import json
import math
from pathlib import Path

from .schema import load_schemas
from .eligibility import check

BASE = Path(__file__).resolve().parent


def validate():
    rows = json.loads((BASE / 'dataset/products.json').read_text())
    manifest = json.loads((BASE / 'dataset/selection_manifest.json').read_text())
    schemas, _ = load_schemas()
    ids = [row['product']['product_id'] for row in rows]
    if len(ids) != 220 or len(set(ids)) != 220 or ids != manifest['selected_product_ids']:
        raise ValueError('Selection identity mismatch')
    if set(ids) & (set(manifest['excluded_experiment_ids']) | set(manifest['excluded_reference_ids'])):
        raise ValueError('Test/exclusion overlap')
    counts = collections.Counter(row['product']['category'] for row in rows)
    if len(counts) != 22 or set(counts.values()) != {10}:
        raise ValueError('Expected ten products per category')
    outside = []
    for row in rows:
        product, annotation = row['product'], row['annotation']
        if manifest.get('replacements') and not check(product)['eligible_for_llm']:
            raise ValueError(f'Product fails pre-LLM eligibility: {product["product_id"]}')
        if annotation['product_id'] != product['product_id'] or annotation['category'] != product['category']:
            raise ValueError('Annotation identity mismatch')
        if annotation['keyword_predictions_used'] is not False:
            raise ValueError('Annotation must be independent of keyword predictions')
        rules = schemas[(product['section'], product['category'])]
        if set(annotation['features']) != set(rules):
            raise ValueError('Missing or extra features')
        for name, value in annotation['features'].items():
            rule = rules[name]
            if value == 'outside_schema':
                if not annotation['notes'].get(name):
                    raise ValueError('Unrepresented value needs an explanation')
                outside.append({'product_id': product['product_id'], 'feature': name})
                continue
            if rule['type'] == 'composition':
                if isinstance(value, str) and value in rule.get('special_values', []):
                    continue
                if not isinstance(value, dict) or not value or not set(value) <= set(rule['values']):
                    raise ValueError(f'Invalid composition: {product["product_id"]}/{name}')
                if any(type(n) not in (int, float) or not math.isfinite(n) or n < 0 for n in value.values()):
                    raise ValueError('Invalid percentage')
                if not math.isclose(sum(value.values()), rule['total'], abs_tol=rule['tolerance'], rel_tol=0):
                    raise ValueError('Composition total mismatch')
            elif rule['type'] == 'multi_choice':
                if not isinstance(value, list) or not value or len(set(value)) != len(value) or not set(value) <= set(rule['values']):
                    raise ValueError('Invalid multi-choice value')
                if len(value) > rule['max_items'] or (set(value) & set(rule.get('exclusive_values', [])) and len(value) != 1):
                    raise ValueError('Multi-choice constraints violated')
            elif value not in rule['values']:
                raise ValueError(f'Invalid label: {product["product_id"]}/{name}')
            dependency = rule.get('value_dependency')
            if dependency:
                applies = annotation['features'][dependency['feature']] in dependency['in']
                if (value == dependency['value']) != applies:
                    raise ValueError('Cross-feature dependency violated')
    return {'products': len(rows), 'categories': dict(sorted(counts.items())),
            'annotated_features': sum(len(r['annotation']['features']) for r in rows),
            'outside_schema': outside,
            'annotation_status': 'draft_assistant_review_not_human_verified',
            'products_sha256': hashlib.sha256((BASE / 'dataset/products.json').read_bytes()).hexdigest()}


if __name__ == '__main__':
    print(json.dumps(validate(), indent=2))
