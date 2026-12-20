"""Validate fixed datasets and their separation from prompts."""
import csv
import json
import math
import unittest
from unittest.mock import patch

from experiments.feature_extraction.schema import allowed_values, load_schemas
from experiments.query_parsing.benchmark.dataset import DATASETS, assert_no_data_leakage, complexity, load_dataset_rows


class QuerySchemaTests(unittest.TestCase):
    def test_raw_csv_filters_match_product_schemas(self):
        schemas, _ = load_schemas()
        by_category = {category: schema for (_, category), schema in schemas.items()}
        self.assertEqual(len(by_category), len(schemas), "Category names must be unique")
        paths = sorted(DATASETS.rglob("*.csv"))
        self.assertTrue(paths, f"No CSV files found in {DATASETS}")

        for path in paths:
            with self.subTest(file=str(path.relative_to(DATASETS))):
                with path.open(encoding="utf-8", newline="") as handle:
                    reader = csv.DictReader(handle)
                    self.assertIn("expected_output", reader.fieldnames or [])
                    has_rows = False
                    for row in reader:
                        has_rows = True
                        with self.subTest(line=reader.line_num, query=row.get("query")):
                            expected = json.loads(row["expected_output"])
                            category = expected["category"]
                            filters = expected["filters"]
                            self.assertIsInstance(filters, list)
                            if category is None:
                                self.assertEqual(filters, [])
                                continue
                            self.assertIn(category, by_category)
                            for clause in filters:
                                with self.subTest(feature=clause.get("feature")):
                                    self.assert_filter_values(clause, by_category[category])
                    self.assertTrue(has_rows, "CSV has no query rows")

    def assert_filter_values(self, clause, schema):
        feature = clause["feature"]
        if feature == "price":
            value = clause.get("value")
            self.assertIn(type(value), (int, float))
            self.assertTrue(math.isfinite(value) and value >= 0, f"Invalid price: {value!r}")
            return

        values = clause.get("values")
        self.assertIsInstance(values, list)
        self.assertTrue(values and all(isinstance(value, str) and value.strip() for value in values))
        if feature == "brand":
            return

        self.assertIn(feature, schema)
        unknown = set(values) - (allowed_values(schema[feature]) - {"Other", "Not Applicable", "Unknown"})
        self.assertFalse(unknown, f"Unsupported values for {feature}: {sorted(unknown)!r}")


class DatasetTests(unittest.TestCase):
    def test_prompt_overlap_matches_normalized_phrases_at_word_boundaries(self):
        with patch("experiments.query_parsing.benchmark.dataset._prompt_texts",
                   return_value=["For a green sweatshirt, extract the color."]):
            with self.assertRaisesRegex(ValueError, "Test queries found in prompts"):
                assert_no_data_leakage([{"query": "GREEN-sweatshirt!"}], {})
            assert_no_data_leakage([{"query": "shirt"}], {})


    def test_complete_datasets_in_file_order(self):
        rows = load_dataset_rows()
        self.assertEqual(len(rows), 92)
        for level, subset in (("simple", rows[:46]), ("complex", rows[46:])):
            self.assertEqual(load_dataset_rows("en_" + level), subset)
            self.assertEqual(sum(r["source"] == "amazon_esci" for r in subset), 23)
            self.assertTrue(all(r["complexity"] == level for r in subset))

    def test_complexity_boundaries(self):
        expected = {"filters": [{"values": ["Black"]}], "residual": ["for summer"]}
        self.assertEqual(complexity("black dress for summer", expected), "simple")
        self.assertEqual(complexity("black dress for the summer", expected), "complex")
        expected["filters"][0]["values"].append("White")
        self.assertEqual(complexity("black or white dress", expected), "complex")
        expected["filters"] = [{"value": 50}]
        self.assertEqual(complexity("summer dress under $50", expected), "simple")
        expected["residual"].append("elegant")
        self.assertEqual(complexity("elegant summer dress", expected), "complex")
