"""Validate and merge one response without scoring it against annotations."""
from .prompt_builder import requested_features
from .validation import validate_response


def product_result(original, response, attempt):
    error = attempt.get('error')
    merged = None
    if attempt['status'] == 'completed':
        try:
            if not isinstance(response, dict):
                raise ValueError('Expected a JSON object')
            merged = validate_response(response, original)
        except (ValueError, KeyError, TypeError) as exc:
            error = str(exc)
    valid = attempt['status'] == 'completed' and error is None
    result = dict(product_id=original['product_id'], category=original['category'],
                  requested_features=list(requested_features(original)),
                  response_valid=valid, validation_error=error, response=response,
                  product_status=response.get('product_status') if isinstance(response, dict) else None,
                  completed_product=merged, attempt_status=attempt['status'],
                  usage=attempt.get('usage', {}), timing=attempt.get('timing'),
                  cost=attempt.get('cost'), estimated_usd=attempt.get('estimated_usd'),
                  accounted_usd=attempt.get('accounted_usd', 0), seconds=attempt.get('seconds'))
    if valid and merged is None:
        result.update(status='rejected_by_llm', product_reason=response['product_reason'],
                      completed_product=original['features'], feature_metadata=original['feature_metadata'])
    return result
