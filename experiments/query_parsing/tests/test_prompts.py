import unittest

from experiments.query_parsing.core.catalog import load_query_catalog, validate_response
from experiments.query_parsing.core.few_shots import PER_CATEGORY_FEW_SHOTS
from experiments.query_parsing.clients.llm import build_full_system_prompt
from experiments.query_parsing.clients import build_open_system_prompt, closed_features_payload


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

    def test_split_prompt_examples_are_isolated_by_category(self):
        for category, shots in PER_CATEGORY_FEW_SHOTS.items():
            prompt = build_open_system_prompt(category, self.catalog)
            payload, _ = closed_features_payload("test query", category, self.catalog)
            for shot in shots:
                self.assertIn(shot["query"], prompt)
            for other, examples in PER_CATEGORY_FEW_SHOTS.items():
                if other != category:
                    for example in examples:
                        self.assertNotIn(example["query"], prompt)
                        self.assertNotIn(example["query"], str(payload))
