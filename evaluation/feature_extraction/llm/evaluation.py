"""Score only missing features; preserve keyword assignments unchanged."""
from collections import Counter
from copy import deepcopy
from .validation import validate_response
from ..shared.common import checks, metrics


def evaluate(row, original, response, attempt, error=None):
    expected = row['annotation']['features']
    missing = [key for key in expected if key not in original['features']]
    valid = False
    merged = None
    if error is None:
        try:
            merged = validate_response(response, original)
            valid = True
        except (ValueError, KeyError, TypeError) as exc:
            error = str(exc)
    predicted = response.get('features') if isinstance(response, dict) else None
    # Invalid or product-level rejection responses do not earn feature credit.
    scored = predicted if valid and merged is not None else {}
    result = dict(product_id=original['product_id'], category=original['category'],
                  requested_features=missing, response_valid=valid,
                  product_status=response.get('product_status') if isinstance(response, dict) else None,
                  validation_error=error, response=response,
                  checks=checks(expected, scored, missing),
                  completed_product=merged,
                  usage=attempt.get('usage', {}), timing=attempt.get('timing'),
                  cost=attempt.get('cost'), estimated_usd=attempt.get('estimated_usd'),
                  accounted_usd=attempt.get('accounted_usd', 0), seconds=attempt.get('seconds'),
                  attempt_status=attempt.get('status'))
    if valid and merged is None:
        # Keep rule assignments for inspection, separate from the scored LLM output.
        result.update(status='rejected_by_llm', product_reason=response['product_reason'],
                      completed_product=deepcopy(original['features']),
                      feature_metadata=deepcopy(original.get('feature_metadata', {})))
    result['all_requested_correct'] = bool(missing) and all(c['correct'] for c in result['checks'])
    return result


def summarize(results, selected_count, accounted_usd):
    def sum_reported(section, key):
        values = [(row.get(section) or {}).get(key) for row in results]
        return sum(values) if values and None not in values else None

    statuses = Counter(r['product_status'] for r in results)
    return dict(selected_products=selected_count, responses=len(results),
                valid_responses=sum(r['response_valid'] for r in results),
                validity_rate=sum(r['response_valid'] for r in results)/len(results) if results else None,
                products_all_requested_correct=sum(r['all_requested_correct'] for r in results),
                product_statuses=dict(statuses), metrics=metrics(results),
                cost={key: sum_reported('cost', key) for key in
                      ('input_usd', 'output_usd', 'total_usd', 'total_without_cache_discount_usd')},
                usage={key: sum_reported('usage', key)
                       for key in ('input_tokens', 'output_tokens', 'reasoning_tokens', 'cached_tokens',
                                   'input_text_tokens', 'input_image_tokens', 'total_tokens')},
                accounted_usd=accounted_usd,
                seconds=sum(r['seconds'] or 0 for r in results))
