"""Check only pre-LLM exclusion conditions; never emit predicted feature labels."""
import json
from pathlib import Path

from .eligibility_tools.composition import composition
from .eligibility_tools.matching import matches

RULES = json.loads((Path(__file__).parent / 'eligibility_tools/main_composition_rules.json').read_text())


def check(product):
    cfg = RULES[product['category']]
    _, status, _ = composition(product, cfg['rule'], matches, cfg['definition'])
    reasons = []
    if status != 'assigned':
        reasons.append({'feature': 'main_composition', 'reason': status})
    if product.get('gender') not in ('Men', 'Women'):
        reasons.append({'feature': 'gender', 'reason': 'undefined'})
    if not product.get('brand', '').strip():
        reasons.append({'feature': 'brand', 'reason': 'empty'})
    return {'product_id': product['product_id'], 'eligible_for_llm': not reasons,
            'main_composition_status': status, 'exclusion_reasons': reasons}
