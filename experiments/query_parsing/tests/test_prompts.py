import unittest

from experiments.query_parsing.core.catalog import load_query_catalog, validate_response
from experiments.query_parsing.core.few_shots import PER_CATEGORY_FEW_SHOTS
from experiments.query_parsing.clients.llm import build_full_system_prompt
from experiments.query_parsing.clients import build_open_system_prompt, closed_features_payload


class PromptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_query_catalog()

    def test_category_specific_rules(self):
        for category, features in self.catalog.items():
            with self.subTest(category=category):
                prompt = build_full_system_prompt(category, self.catalog)
                multi = any(s["group"] == "multi_choice" for s in features.values())
                self.assertEqual("ORDINARY MULTI-CHOICE FEATURES" in prompt, multi)
                self.assertEqual("unsupported exclusivity" in prompt, multi)
                self.assertEqual("full lining requirement" in prompt, "lining_composition" not in features)
                self.assertNotIn("Category:", prompt)
                colors = prompt.split("\nCOLORS\n")[1].split("MATERIAL COMPOSITION")[0]
                self.assertNotIn("contains_any", colors)
                self.assertNotIn("contains_all", colors)
                for operator in ("min", "max", "around"):
                    data = dict(filters=[dict(feature="price", operator=operator, value=50)], residual=[])
                    self.assertEqual(validate_response(data, category, self.catalog), data)

    def test_color_details_and_material_examples(self):
        shots = {shot["query"]: shot["output"] for shot in PER_CATEGORY_FEW_SHOTS["T-shirts"]}
        self.assertEqual(shots["T-shirt with black elements"],
                         {"filters": [], "residual": ["with black elements"]})
        self.assertEqual(shots["white T-shirt with red trim"], {
            "filters": [dict(feature="colors", operator="contains_exactly", values=["White"])],
            "residual": ["with red trim"],
        })
        for query, operator in (
            ("cotton or viscose T-shirt", "contains_only_one_of"),
            ("cotton T-shirt with elastane", "contains_all"),
            ("T-shirt containing 70% cotton and 30% polyester", "contains_exactly"),
            ("T-shirt containing 30% cotton and 20% polyester", "contains_all"),
        ):
            self.assertEqual(shots[query]["filters"][0]["operator"], operator)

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

    def test_jev_rules_are_scoped_to_questions(self):
        for category in self.catalog:
            payload, mapping = closed_features_payload("test query", category, self.catalog)
            rules = payload["state"]["rules"]
            for term in ("color", "lining", "material", "leather", "insulation", "tapered"):
                self.assertNotIn(term, rules.lower())
            questions = payload["questions"]
            for key, (feature, value) in mapping.items():
                instructions = questions[key]["instructions"].split("\nExamples")[0]
                self.assertEqual("negated shade" in instructions, feature == "colors")
                self.assertEqual("PU leather do not count" in instructions,
                                 feature in ("main_composition", "lining_composition") and value == "Leather")
                if feature == "leg_shape":
                    self.assertIn("elasticized waistband", instructions)
                    if category == "Sweatpants & Lounge Pants":
                        self.assertIn("joggers", instructions)

    def test_split_prompt_examples_are_isolated_by_category(self):
        for category, shots in PER_CATEGORY_FEW_SHOTS.items():
            prompt = build_open_system_prompt(category, self.catalog)
            payload, _ = closed_features_payload("test query", category, self.catalog)
            features = self.catalog[category]
            self.assertNotIn("Category:", prompt)
            self.assertEqual("unsupported exclusivity" in prompt,
                             any(s["group"] == "multi_choice" for s in features.values()))
            self.assertEqual("full lining requirement" in prompt, "lining_composition" not in features)
            self.assertEqual("Evaluate the lining separately" in str(payload), "lining_composition" in features)
            for shot in shots:
                self.assertIn(shot["query"], prompt)
            for other, examples in PER_CATEGORY_FEW_SHOTS.items():
                if other != category:
                    for example in examples:
                        self.assertNotIn(example["query"], prompt)
                        self.assertNotIn(example["query"], str(payload))
