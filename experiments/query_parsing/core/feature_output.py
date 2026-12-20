"""Feature-keyed output for the two-stage Cerebras parser."""
from .catalog import build_cerebras_open_schema, validate_response


def _object(fields, *, require_all=True):
    return {"type": "object", "properties": fields, "required": list(fields) if require_all else [],
            "additionalProperties": False}


def build_feature_schema(category, catalog):
    closed = {}
    for name, spec in catalog[category].items():
        values = {"type": "array", "items": {"type": "string", "enum": spec["values"]}}
        fields = {"requested": values, "excluded": values}
        if spec["multi"]:
            positive = [op for op in spec["operators"] if op != "contains_none"]
            fields["relation"] = {"anyOf": [{"type": "string", "enum": positive}, {"type": "null"}]}
        closed[name] = _object(fields)
    return _object({"closed_features": _object(closed, require_all=False), **build_cerebras_open_schema()["properties"]})


def feature_example(output, features):
    closed = {}
    open_filters = []
    for clause in output["filters"]:
        name = clause["feature"]
        if name in ("brand", "price"):
            open_filters.append(clause)
            continue
        multi = features[name]["multi"]
        if name not in closed:
            closed[name] = {"requested": [], "excluded": []}
            if multi:
                closed[name]["relation"] = None
        negative = clause["operator"] in ("not_in", "contains_none")
        closed[name]["excluded" if negative else "requested"].extend(clause["values"])
        if multi and not negative:
            closed[name]["relation"] = clause["operator"]
    return {"closed_features": closed, "filters": open_filters, "residual": output["residual"]}


def normalize_features(raw, category, catalog):
    if not isinstance(raw, dict) or set(raw) != {"closed_features", "filters", "residual"}:
        raise ValueError("Expected closed_features, filters and residual")
    opened = validate_response({"filters": raw["filters"], "residual": raw["residual"]},
                               category, catalog, open_only=True)
    closed = raw["closed_features"]
    features = catalog[category]
    if not isinstance(closed, dict) or not closed.keys() <= features.keys():
        raise ValueError("Unsupported closed feature for category")
    filters = []
    for name, spec in features.items():
        if name not in closed:
            continue
        field = closed[name]
        multi = spec["multi"]
        keys = {"requested", "excluded", "relation"} if multi else {"requested", "excluded"}
        if not isinstance(field, dict) or set(field) != keys:
            raise ValueError(f"Invalid fields for {name}")
        pos, neg = field["requested"], field["excluded"]
        if not isinstance(pos, list) or not isinstance(neg, list):
            raise ValueError(f"Expected lists for {name}")
        if not pos and not neg:
            continue
        values = pos + neg
        if not all(isinstance(v, str) for v in values) or len(set(values)) != len(values):
            raise ValueError(f"Duplicate or conflicting values for {name}")
        if multi:
            relation = field["relation"]
            if (pos and (relation not in spec["operators"] or relation == "contains_none")) or (
                    not pos and relation is not None):
                raise ValueError(f"Invalid positive relation for {name}")
        if pos:
            filters.append({"feature": name, "operator": relation if multi else "in", "values": pos})
        if neg:
            filters.append({"feature": name, "operator": "contains_none" if multi else "not_in", "values": neg})
    return validate_response({"filters": filters + opened["filters"], "residual": opened["residual"]},
                             category, catalog)
