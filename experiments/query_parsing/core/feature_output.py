"""Feature-keyed output for the two-stage Cerebras parser."""
from .catalog import build_cerebras_open_schema, validate_response


def _object(fields, *, require_all=True):
    return {"type": "object", "properties": fields, "required": list(fields) if require_all else [],
            "additionalProperties": False}


def _positive_operators(spec):
    return [op for op in spec["operators"] if op != "contains_none"]


def build_feature_schema(category, catalog):
    closed = {}
    for name, spec in catalog[category].items():
        values = {v: {"type": "string", "enum": ["requested", "excluded"]} for v in spec["values"]}
        fields = {"values": _object(values, require_all=False)}
        if spec["multi"]:
            fields["relation"] = {"type": "string", "enum": _positive_operators(spec)}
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
        field = closed.setdefault(name, {"values": {}})
        negative = clause["operator"] in ("not_in", "contains_none")
        for value in clause["values"]:
            field["values"][value] = "excluded" if negative else "requested"
        if features[name]["multi"]:
            if negative:
                field.setdefault("relation", _positive_operators(features[name])[0])
            else:
                field["relation"] = clause["operator"]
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
        keys = {"values", "relation"} if multi else {"values"}
        if not isinstance(field, dict) or set(field) != keys:
            raise ValueError(f"Invalid fields for {name}")
        values = field["values"]
        if not isinstance(values, dict) or any(
            key not in spec["values"] or status not in ("requested", "excluded")
            for key, status in values.items()
        ):
            raise ValueError(f"Invalid value or status for {name}")
        if multi and field["relation"] not in _positive_operators(spec):
            raise ValueError(f"Invalid positive relation for {name}")
        pos = [key for key, status in values.items() if status == "requested"]
        neg = [key for key, status in values.items() if status == "excluded"]
        if pos:
            filters.append({"feature": name, "operator": field["relation"] if multi else "in", "values": pos})
        if neg:
            filters.append({"feature": name, "operator": "contains_none" if multi else "not_in", "values": neg})
    return validate_response({"filters": filters + opened["filters"], "residual": opened["residual"]},
                             category, catalog)
