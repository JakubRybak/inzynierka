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
                    {"feature": "colors", "operator": "equals_any_set", "values": ["Black"]},
                    {"feature": "brand", "operator": "in", "values": ["Nike"]},
                    {"feature": "price", "operator": "around", "value": 99.5},
                ],
                "residual": ["for running"],
            },
            "T-shirts",
            self.catalog,
        )
        self.assertEqual(valid_full["filters"][0]["operator"], "equals_set")


    def test_inclusions_and_exclusions_for_one_feature(self):
        for feature, positive, negative, included, excluded in (
            ("fit", "in", "not_in", ["Slim", "Regular"], ["Oversized"]),
            ("colors", "equals_set", "contains_none", ["White"], ["Red"]),
        ):
            with self.subTest(feature=feature):
                clauses = [
                    {"feature": feature, "operator": positive, "values": included},
                    {"feature": feature, "operator": negative, "values": excluded},
                ]
                result = validate_response({"filters": clauses, "residual": []}, "T-shirts", self.catalog)
                self.assertEqual(result["filters"], clauses)

    def test_invalid_filters_are_rejected(self):
        for feature, operator, value in (
            ("shoe_size", "in", "42"),
            ("colors", "equals_set", "Ultraviolet"),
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
