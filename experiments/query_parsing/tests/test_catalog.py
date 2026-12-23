import unittest

from experiments.feature_extraction.schema import load_schemas
from experiments.query_parsing.core.catalog import CATEGORY_CRITERIA, EXCLUDED_FILTER_VALUES, load_query_catalog
from experiments.query_parsing.core.few_shots import PER_CATEGORY_FEW_SHOTS
from experiments.query_parsing.core.prompts_loader import (
    CATEGORIES_PROMPTS_DIR, PROMPTS_DIR, load_category_prompt_configs,
)


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_query_catalog()

    def test_all_22_categories_covered_in_catalog_and_criteria(self) -> None:
        self.assertEqual(len(self.catalog), 22)
        self.assertEqual(len(list(CATEGORIES_PROMPTS_DIR.glob("*.yaml"))), 22)
        self.assertTrue((PROMPTS_DIR / "category_classification.yaml").exists())
        self.assertTrue((PROMPTS_DIR / "feature_instructions.yaml").exists())
        self.assertTrue((PROMPTS_DIR / "full_extraction.yaml").exists())
        self.assertEqual(set(self.catalog.keys()), set(CATEGORY_CRITERIA.keys()))
        self.assertEqual(set(self.catalog.keys()), set(PER_CATEGORY_FEW_SHOTS.keys()))
        self.assertEqual(set(self.catalog.keys()), set(load_category_prompt_configs().keys()))
        for cat, features in self.catalog.items():
            for feat, spec in features.items():
                self.assertTrue(spec["values"], f"Empty values for {cat}.{feat}")
                self.assertFalse(set(spec["values"]) & EXCLUDED_FILTER_VALUES)

    def test_experimental_prompt_files_exist(self):
        for name in ("closed_features", "open_extraction", "single_extraction"):
            self.assertTrue((PROMPTS_DIR / f"{name}.yaml").is_file())


    def test_catalog_uses_shared_definitions_without_product_instructions(self):
        for category, features in self.catalog.items():
            for feature, spec in features.items():
                with self.subTest(category=category, feature=feature):
                    self.assertNotRegex(
                        spec["definition"],
                        r"\b(Other|Unknown|Not Applicable|outside_schema|residual)\b"
                        r"|Return one value|Return a nonempty|visible views|slender model|in a photo",
                    )
        self.assertIn("specify Athletic", self.catalog["Shorts"]["shorts_type"]["definition"])

    def test_filter_values_follow_source_schema_order(self):
        schemas, _ = load_schemas()
        for (_, category), features in schemas.items():
            for feature, spec in features.items():
                with self.subTest(category=category, feature=feature):
                    expected = [v for v in spec["values"] if v not in EXCLUDED_FILTER_VALUES]
                    entry = self.catalog[category][feature]
                    self.assertEqual(entry["values"], expected)
                    self.assertEqual(list(entry["value_descriptions"]), expected)
