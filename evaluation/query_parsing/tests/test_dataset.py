"""Check the frozen evaluation queries independently of saved predictions."""
import unittest
from unittest.mock import patch

from evaluation.query_parsing.benchmark.dataset import assert_no_data_leakage, load_dataset_rows
from evaluation.query_parsing.core.catalog import load_query_catalog, validate_response
from evaluation.query_parsing.run import BASE


class DatasetTests(unittest.TestCase):
    def test_prompt_overlap_matches_normalized_phrases_at_word_boundaries(self):
        with patch("evaluation.query_parsing.benchmark.dataset._prompt_texts",
                   return_value=["For a green sweatshirt, extract the color."]):
            with self.assertRaisesRegex(ValueError, "Test queries found in prompts"):
                assert_no_data_leakage([{"query": "GREEN-sweatshirt!"}], {})
            assert_no_data_leakage([{"query": "shirt"}], {})


    @classmethod
    def setUpClass(cls):
        cls.rows = load_dataset_rows(BASE / "benchmark" / "test_100_seed42.csv")

    def test_frozen_sample_size(self):
        self.assertEqual(len(self.rows), 100)

    def test_dataset_loader(self):
        self.assertTrue(self.rows)
        self.assertTrue(all(row["query_id"] and row["query"].strip() for row in self.rows))
        self.assertEqual(len({row["query_id"] for row in self.rows}), len(self.rows))

    def test_expected_filter_features_and_values_exist_in_schema(self):
        catalog = load_query_catalog()
        for row in self.rows:
            with self.subTest(query=row["query"]):
                expected = row["expected"].copy()
                category = expected.pop("category")
                if category is None:
                    self.assertEqual(expected, {"filters": [], "residual": []})
                else:
                    self.assertIn(category, catalog)
                    validate_response(expected, category, catalog)
