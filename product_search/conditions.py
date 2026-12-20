"""Condition tree of the filters, converted from the parser output and to SQL.

    {"op": "and" | "or", "args": [...]}   {"op": "not", "arg": ...}
    {"feature": "colors", "values": ["Black", "White"], "match": "any" | "all" | "exact"}
"""
from collections import defaultdict
import math

PRICE_SQL = {"lt": "<", "lte": "<=", "gt": ">", "gte": ">=", "eq": "="}
PRICE_SYMBOLS = {"lt": "<", "lte": "≤", "gt": ">", "gte": "≥", "eq": "="}
OPERATORS = {"and", "or", "not"}
MATCH_MODES = {"any", "all", "exact"}
COLUMNS = {"category": ("category", "section"), "brand": ("brand",)}  # in products, the rest in product_features


def product_price(p):
    """Positive finite catalog price; zero and invalid source values mean unknown."""
    raw = p.get("msrpUSD")
    if isinstance(raw, bool):
        return None
    try:
        value = float(raw)
    except (ValueError, TypeError, OverflowError):
        return None
    return value if math.isfinite(value) and value > 0 else None


class ConditionError(ValueError):
    pass


def validate(c, path="condition"):
    if c is None:
        return None
    if not isinstance(c, dict):
        raise ConditionError(f"{path}: expected an object, got {type(c).__name__}")
    if "feature" in c:
        if c["feature"] == "price":
            v = c.get("value")
            if (set(c) != {"feature", "operator", "value"}
                    or c.get("operator") not in PRICE_SQL
                    or type(v) not in (int, float) or not math.isfinite(v) or v < 0):
                raise ConditionError(f"{path}: price requires a numeric nonnegative value and lt/lte/gt/gte/eq")
            return c
        if set(c) - {"feature", "values", "match"}:
            raise ConditionError(f"{path}: unknown keys {sorted(set(c) - {'feature', 'values', 'match'})}")
        v = c.get("values")
        if not isinstance(c["feature"], str) or not c["feature"].strip():
            raise ConditionError(f"{path}: feature must be a non-empty string")
        if not isinstance(v, list) or not v or not all(isinstance(x, str) and x.strip() for x in v):
            raise ConditionError(f"{path}: values must be a non-empty list of strings")
        if c.get("match", "any") not in MATCH_MODES:
            raise ConditionError(f"{path}: match must be one of {sorted(MATCH_MODES)}")
        return c
    op = c.get("op")
    if op not in OPERATORS:
        raise ConditionError(f"{path}: unknown operator {op!r}")
    if op == "not":
        if set(c) != {"op", "arg"}:
            raise ConditionError(f"{path}: not requires arg")
        validate(c["arg"], f"{path}.arg")
    else:
        if set(c) != {"op", "args"} or not isinstance(c["args"], list) or not c["args"]:
            raise ConditionError(f"{path}: {op} requires a non-empty args list")
        for i, a in enumerate(c["args"]):
            validate(a, f"{path}.args[{i}]")
    return c


def describe(c, top=True):
    if c is None:
        return "no conditions"
    if "feature" in c:
        if c["feature"] == "price":
            return f"price {PRICE_SYMBOLS[c['operator']]} {c['value']:g}"
        v, mode = c["values"], c.get("match", "any")
        if mode == "exact":
            return f"{c['feature']} = only {{{', '.join(v)}}}"
        if len(v) == 1:
            return f"{c['feature']} = {v[0]}"
        return f"{c['feature']} {'⊇' if mode == 'all' else '∈'} {{{', '.join(v)}}}"
    if c["op"] == "not":
        return f"NOT {describe(c['arg'], False)}"
    text = f" {c['op'].upper()} ".join(describe(a, False) for a in c["args"])
    return text if top or len(c["args"]) == 1 else f"({text})"


class Vocabulary:
    """Features and values present in the catalog database."""

    def __init__(self, db):
        self.values = defaultdict(dict)          # feature -> {casefolded: canonical}
        for feature, value in db.execute("""
                select distinct feature, value from product_features
                union select 'brand', brand from products
                union select 'category', category from products
                union select 'category', section from products"""):
            self.values[feature][value.casefold()] = value

    def canonical(self, feature, value):
        return self.values.get(feature, {}).get(str(value).casefold())


def canonicalize(c, vocabulary):
    """Writes feature values as the index spells them. A feature or value missing from the index stays in the tree and
    matches no product, so a filter is never loosened; a warning names it. Returns (tree, warnings)."""
    warnings = []

    def walk(c):
        if c is None:
            return None
        if "feature" in c:
            f = c["feature"]
            if f == "price":
                return validate(c)
            if f not in vocabulary.values:
                warnings.append(f"not in the index: feature {f} ({describe(c)})")
                return c
            vals = []
            for v in c["values"]:
                k = vocabulary.canonical(f, v)
                if k is None:
                    warnings.append(f"not in the index: {f} = {v}")
                if (k or v) not in vals:
                    vals.append(k or v)
            return {"feature": f, "values": vals} | ({"match": c["match"]} if "match" in c else {})
        if c["op"] == "not":
            return {"op": "not", "arg": walk(c["arg"])}
        return {"op": c["op"], "args": [walk(a) for a in c["args"]]}

    return walk(c), warnings


def to_sql(c):
    """-> (where clause over the tables of database.py, its parameters)."""
    if c is None:
        return "1", []
    if "op" in c:
        parts = [to_sql(a) for a in (c["args"] if c["op"] != "not" else [c["arg"]])]
        params = [x for _, ps in parts for x in ps]
        if c["op"] == "not":
            return f"not {parts[0][0]}", params
        return "(" + f" {c['op']} ".join(where for where, _ in parts) + ")", params
    if c["feature"] == "price":
        return f"(price is not null and price {PRICE_SQL[c['operator']]} ?)", [c["value"]]
    values = list({v.casefold(): v for v in c["values"]}.values())
    marks, n, mode = ", ".join("?" * len(values)), len(values), c.get("match", "any")
    if c["feature"] in COLUMNS:
        if mode != "any" and n > 1:
            return "0", []
        columns = COLUMNS[c["feature"]]
        return "(" + " or ".join(f"{column} in ({marks})" for column in columns) + ")", values * len(columns)
    where, params = f"feature = ? and value in ({marks})", [c["feature"], *values]
    if mode == "all":
        where += f" group by product_id having count(*) = {n}"
    elif mode == "exact":
        where = f"feature = ? group by product_id having count(*) = {n} and sum(value in ({marks})) = {n}"
    return f"product_id in (select product_id from product_features where {where})", params
