import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

TESTS = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS.parent)]
import concepts


class Build(unittest.TestCase):
    def test_scored_categories_and_stored_names(self):
        index = pd.DataFrame(dict(product_id=["d1", "d2", "t1", "t2", "j1"],
                                  category=["Dresses", "Dresses", "T-shirts", "T-shirts", "Jeans"]))
        scores = pd.DataFrame([dict(product_id=p, concept_id=c, score=5) for p in ["d1", "d2", "t1"]
                               for c in ["gym", "office"]])
        names = pd.DataFrame([dict(id="gym", name="gym", embedding=[1.0, 0.0])])
        calls = []
        out, rows, categories, partial = concepts.build(
            index, [dict(id="gym", name="gym", type="occasion"), dict(id="office", name="office", type="occasion")],
            scores, names, lambda name: calls.append(name) or [0.0, 2.0])
        self.assertEqual((categories, partial), ({"Dresses": ["gym", "office"]}, {}))
        self.assertEqual(calls, ["office"])
        self.assertEqual(rows["embedding"].tolist(), [[1.0, 0.0], [0.0, 1.0]])
        self.assertTrue(np.isnan(out["concept__gym"].iloc[3]))

    def test_a_concept_is_usable_where_every_product_has_it(self):
        index = pd.DataFrame(dict(product_id=["d1", "d2"], category=["Dresses", "Dresses"]))
        scores = pd.DataFrame([dict(product_id=p, concept_id="gym", score=5) for p in ["d1", "d2"]]
                              + [dict(product_id="d1", concept_id="office", score=5)])
        names = pd.DataFrame([dict(id=c, name=c, embedding=[1.0, 0.0]) for c in ("gym", "office")])
        _, _, scored, partial = concepts.build(index, [dict(id="gym", name="gym", type="occasion"),
                                                       dict(id="office", name="office", type="occasion")],
                                               scores, names, None)
        self.assertEqual((scored, partial), ({"Dresses": ["gym"]}, {"Dresses": [1, 2]}))


if __name__ == "__main__":
    unittest.main()
