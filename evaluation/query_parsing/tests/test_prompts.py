import unittest

from evaluation.query_parsing.core.catalog import load_query_catalog, validate_response
from evaluation.query_parsing.core.few_shots import PER_CATEGORY_FEW_SHOTS
from evaluation.query_parsing.clients.llm import build_full_system_prompt


class PromptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_query_catalog()

    def test_per_category_few_shots_schema_validity_and_category_isolation(self) -> None:
        for cat, shots in PER_CATEGORY_FEW_SHOTS.items():
            self.assertGreaterEqual(len(shots), 5, f"Category {cat} should have at least 5 few-shots")
            for shot in shots:
                validated = validate_response(shot["output"], cat, self.catalog)
                self.assertEqual(len(validated["filters"]), len(shot["output"]["filters"]))

            full_prompt = build_full_system_prompt(cat, self.catalog)

            for shot in shots:
                self.assertIn(shot["query"], full_prompt)
            for other_cat, other_shots in PER_CATEGORY_FEW_SHOTS.items():
                if other_cat == cat:
                    continue
                for other_shot in other_shots:
                    self.assertNotIn(other_shot["query"], full_prompt)
