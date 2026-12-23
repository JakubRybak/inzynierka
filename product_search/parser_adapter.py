"""Query parsers and the adapter from their output to the condition tree.

    llm               the parser of query_parsing/ (the default, paid calls)
    module:function   any function returning the same format
"""
import importlib
import re
import sys
from pathlib import Path

import conditions

HERE = Path(__file__).resolve().parent
AROUND = 0.2          # price "around": the rules leave the tolerance open; the ranking evaluation uses the same
PRICE = {"min": "gte", "max": "lte"}  # both inclusive
ONE_OF = {"colors", "main_composition", "lining_composition"}  # the features of contains_only_one_of

# parser operator -> (leaf match mode, negated)
OPERATORS = {
    "in": ("any", False),
    "contains_any": ("any", False),
    "not_in": ("any", True),
    "contains_none": ("any", True),
    "contains_all": ("all", False),
    "contains_exactly": ("exact", False),
}


class OutOfCatalog(Exception):
    pass


def expand_price(filters):
    """Price "around" X becomes X ± AROUND as two clauses; other clauses are unchanged."""
    out = []
    for f in filters:
        if isinstance(f, dict) and f.get("feature") == "price" and f.get("operator") == "around":
            v = f.get("value")
            if type(v) in (int, float):
                out += [dict(feature="price", operator="min", value=round(v * (1 - AROUND), 2)),
                        dict(feature="price", operator="max", value=round(v * (1 + AROUND), 2))]
                continue
        out.append(f)
    return out


def to_condition(raw):
    if not isinstance(raw, dict) or "category" not in raw:
        raise conditions.ConditionError("parser output has no category field")
    if raw["category"] is None:
        raise OutOfCatalog("The parser returned no category: the query is outside the categories it supports, "
                           "outside the catalog or too general.")
    filters = raw.get("filters") or []
    if not isinstance(filters, list):
        raise conditions.ConditionError("filters must be a list")
    args = [{"feature": "category", "values": [raw["category"]]}]
    for i, f in enumerate(expand_price(filters)):
        if isinstance(f, dict) and f.get("feature") == "price":
            args.append(conditions.validate(dict(f, operator=PRICE.get(f.get("operator"), f.get("operator"))),
                                            f"filters[{i}]"))
            continue
        if isinstance(f, dict) and f.get("operator") == "contains_only_one_of":
            values = f.get("values")
            if f.get("feature") not in ONE_OF or not isinstance(values, list) or not values:
                raise conditions.ConditionError(f"filters[{i}]: contains_only_one_of requires a non-empty list of "
                                                "colors or materials")
            args.append({"op": "or", "args": [
                {"feature": f["feature"], "values": [value], "match": "exact"} for value in values
            ]})
            continue
        if not isinstance(f, dict) or f.get("operator") not in OPERATORS:
            raise conditions.ConditionError(f"filters[{i}]: unknown operator {f.get('operator') if isinstance(f, dict) else f!r}")
        mode, negated = OPERATORS[f["operator"]]
        leaf = {"feature": f.get("feature"), "values": f.get("values")}
        if mode == "exact" or (mode == "all" and len(f.get("values") or []) > 1):
            leaf["match"] = mode
        args.append({"op": "not", "arg": leaf} if negated else leaf)
    return conditions.validate({"op": "and", "args": args})


def residual_list(residual):
    """Parser residual as a list of distinct phrases; a string becomes one phrase."""
    items = [residual] if isinstance(residual, str) else list(residual or [])
    return list(dict.fromkeys(s for s in (str(x).strip()[:300] for x in items) if s))


def parser_info(raw):
    """Category, residual, step latencies and cost of a parse."""
    if not isinstance(raw, dict):
        return {}
    meta = raw.get("metadata") or {}
    return dict(category=raw.get("category"), residual=residual_list(raw.get("residual")),
                step1_s=raw.get("step1_latency_seconds"), step2_s=raw.get("step2_latency_seconds"),
                cost_usd=meta.get("estimated_cost_usd"), model=meta.get("model"), source=raw.get("_source"))


class Parser:
    def __init__(self, name, function):
        self.name, self.function = name, function

    def __call__(self, q):
        return self.function(q)


def load_parser(spec):
    if spec == "llm":
        spec = "llm_parser:parse"
    module, _, function = spec.partition(":")
    if not module or not function:
        raise SystemExit(f"--parser: expected llm or module:function, got {spec!r}")
    for p in (HERE.parent, HERE, Path.cwd()):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    mod = importlib.import_module(module)
    return Parser(getattr(mod, "NAME", None) or spec, getattr(mod, function))


def normalize_text(s):
    s = str(s).casefold().replace("'", "").replace("’", "")
    return re.sub(r"\s+", " ", re.sub(r"[^0-9a-z]+", " ", s)).strip()
