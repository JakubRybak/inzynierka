import unittest

from experiments.query_parsing.core.catalog import build_cerebras_full_schema, load_query_catalog, validate_response
from experiments.query_parsing.core import build_vertex_full_schema, build_cerebras_open_schema


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_query_catalog()

    def test_schemas_and_validation(self) -> None:
        for cat in self.catalog:
            c_schema = build_cerebras_full_schema(cat, self.catalog)
            self.assertEqual(c_schema["type"], "object")

        valid_full = validate_response(
            {
                "filters": [
                    {"feature": "colors", "operator": "contains_only_one_of", "values": ["Black"]},
                    {"feature": "brand", "operator": "in", "values": ["Nike"]},
                    {"feature": "price", "operator": "around", "value": 99.5},
                ],
                "residual": ["for running"],
            },
            "T-shirts",
            self.catalog,
        )
        self.assertEqual(valid_full["filters"][0]["operator"], "contains_exactly")


    def test_inclusions_and_exclusions_for_one_feature(self):
        for feature, positive, negative, included, excluded in (
            ("fit", "in", "not_in", ["Slim", "Regular"], ["Oversized"]),
            ("colors", "contains_exactly", "contains_none", ["White"], ["Red"]),
        ):
            with self.subTest(feature=feature):
                clauses = [
                    {"feature": feature, "operator": positive, "values": included},
                    {"feature": feature, "operator": negative, "values": excluded},
                ]
                result = validate_response({"filters": clauses, "residual": []}, "T-shirts", self.catalog)
                self.assertEqual(result["filters"], clauses)

    def test_operator_groups_and_singleton_normalization(self):
        single = {"in", "not_in"}
        multi = {"contains_any", "contains_all", "contains_none"}
        colors = {"contains_exactly", "contains_only_one_of", "contains_none"}
        for category, features in self.catalog.items():
            for feature, spec in features.items():
                if feature in ("main_composition", "lining_composition"):
                    allowed = multi | colors
                elif feature == "colors":
                    allowed = colors
                elif feature == "closure_type" and category in ("Cardigans", "Hoodies & Zipups"):
                    allowed = single
                elif feature in ("closure_type", "dress_type", "skirt_type", "distressing"):
                    allowed = multi
                else:
                    allowed = single
                self.assertEqual(set(spec["operators"]), allowed)
                for op in single | multi | colors:
                    with self.subTest(category=category, feature=feature, operator=op):
                        clause = dict(feature=feature, operator=op, values=[spec["values"][0]])
                        payload = dict(filters=[clause], residual=[])
                        if op not in allowed:
                            with self.assertRaises(ValueError):
                                validate_response(payload, category, self.catalog)
                            continue
                        cleaned = validate_response(payload, category, self.catalog)
                        expected = {"contains_all": "contains_any", "contains_only_one_of": "contains_exactly"}
                        self.assertEqual(cleaned["filters"][0]["operator"], expected.get(op, op))

    def test_invalid_filters_are_rejected(self):
        for feature, operator, value in (
            ("shoe_size", "in", "42"),
            ("colors", "contains_exactly", "Ultraviolet"),
            ("colors", "approximately", "Black"),
        ):
            with self.subTest(feature=feature, operator=operator), self.assertRaises(ValueError):
                clause = {"feature": feature, "operator": operator, "values": [value]}
                validate_response({"filters": [clause], "residual": []}, "T-shirts", self.catalog)

    def test_vertex_and_open_schemas(self):
        for category in self.catalog:
            self.assertEqual(build_vertex_full_schema(category, self.catalog)["type"], "OBJECT")
        schema = build_cerebras_open_schema()
        self.assertEqual(len(schema["properties"]["filters"]["items"]["anyOf"]), 2)
