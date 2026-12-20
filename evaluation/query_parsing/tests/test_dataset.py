"""Validate fixed datasets and their separation from prompts."""
import csv
import json
import math
import unittest
from unittest.mock import patch

from evaluation.feature_extraction.schema import allowed_values, load_schemas
from evaluation.query_parsing.benchmark.dataset import DATASETS, NAMES, assert_no_data_leakage, complexity, load_dataset_rows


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
        with patch("evaluation.query_parsing.benchmark.dataset._prompt_texts",
                   return_value=["For a green sweatshirt, extract the color."]):
            with self.assertRaisesRegex(ValueError, "Test queries found in prompts"):
                assert_no_data_leakage([{"query": "GREEN-sweatshirt!"}], {})
            assert_no_data_leakage([{"query": "shirt"}], {})


    def test_complete_datasets_in_file_order(self):
        rows = load_dataset_rows()
        self.assertEqual(len(rows), 184)
        for i, name in enumerate(NAMES):
            language, level = name.split("_")
            subset = load_dataset_rows(name)
            self.assertEqual(subset, rows[46*i:46*(i+1)])
            amazon = "amazon_esci" if language == "en" else "amazon_esci_translated"
            self.assertEqual(sum(r["source"] == amazon for r in subset), 23)
            self.assertEqual(sum(r["source"] == "synthetic" for r in subset), 23)
            self.assertTrue(all(r["language"] == language and r["complexity"] == level for r in subset))

    def test_translation_pairs_preserve_categories_and_filters(self):
        for level in ("simple", "complex"):
            for en, pl in zip(load_dataset_rows("en_" + level), load_dataset_rows("pl_" + level)):
                for key in ("category", "filters"):
                    self.assertEqual(en["expected"][key], pl["expected"][key])
                self.assertEqual(en["source"] == "synthetic", pl["source"] == "synthetic")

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
