"""Material matcher copied for the eligibility check only."""
from .text import normalize, phrase

def matches(product, rule, keywords=None, columns=None):
    """Return distinct values plus exact match spans for auditing decisions."""
    evidence = {}
    keywords = rule['keywords'] if keywords is None else keywords
    for column in rule['columns'] if columns is None else columns:
        text = normalize(product.get(column, ''))
        candidates = []
        for value, phrases in keywords.items():
            # Mask excluded phrases only for this value, preserving independent matches.
            value_text = text
            for excluded in rule.get('exclude_phrases', {}).get(value, []):
                value_text = phrase(excluded).sub(lambda m: ' ' * len(m[0]), value_text)
            for keyword in phrases:
                for match in phrase(keyword).finditer(value_text):
                    candidates.append((match.start(), match.end(), value, keyword))
        for start, end, value, keyword in candidates:
            item = {'column': column, 'keyword': keyword, 'matched': text[start:end]}
            if item not in evidence.setdefault(value, []):
                evidence[value].append(item)
    return evidence
