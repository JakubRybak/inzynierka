"""Validate model output and enforce cross-feature constraints."""
from ..shared.validation import validate_features, validate_value
from .prompt_builder import SCHEMAS, requested_features, choices

def validate_response(response, record):
    """Business validation beyond server schema; does not mutate keyword values."""
    rules = requested_features(record)
    category = record['category']
    reason_field = any('Other' not in choices(category, f, rule) for f, rule in rules.items())
    expected = {'product_status', 'product_reason', 'features'}
    if reason_field or response.get('outside_schema_reasons') == {}:
        expected.add('outside_schema_reasons')
    if set(response) != expected:
        raise ValueError('Unexpected response keys')
    status = response['product_status']; reason = response['product_reason']
    features = response['features']; reasons = response.get('outside_schema_reasons', {})
    if not isinstance(reason, str) or not isinstance(reasons, dict):
        raise ValueError('Invalid reason types')
    if status in ('out_of_category', 'unusable_product'):
        if not reason.strip() or features is not None or reasons:
            raise ValueError('Invalid product problem response')
        return None
    if isinstance(features, dict):
        # Batch responses can repeat fields already assigned by rules.
        features = {k: v for k, v in features.items() if k not in record['features']}
    if status != 'ok' or reason != '' or not isinstance(features, dict) or set(features) != set(rules):
        raise ValueError('Expected exactly the missing features for an ok product')
    outside = set()
    for feature, value in features.items():
        values = choices(category, feature, rules[feature])
        if value == 'outside_schema':
            if 'Other' in values:
                raise ValueError('outside_schema forbidden when Other exists')
            outside.add(feature)
            continue
        validate_value(value, rules[feature])
    if set(reasons) != outside or any(not isinstance(v, str) or not v.strip() for v in reasons.values()):
        raise ValueError('Reasons must match outside_schema features exactly')
    merged = {**record['features'], **features}
    schema = SCHEMAS[(record['section'], category)]
    validate_features({k: v for k, v in merged.items() if v != 'outside_schema'}, schema,
                      complete=not outside)
    return merged
