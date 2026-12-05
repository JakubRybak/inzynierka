import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "core")]
import conditions  # noqa: E402
import details  # noqa: E402
import facets  # noqa: E402
import parser_adapter  # noqa: E402
import shopper_queries  # noqa: E402
import suggest  # noqa: E402

# six dresses, all for women; four T-shirts
ITEMS = [("d1", "Dresses", "Black", "Midi", "Women", "Acne Studios"), ("d2", "Dresses", "Black", "Maxi", "Women", "Kenzo"),
         ("d3", "Dresses", "White", "Midi", "Women", "Acne Studios"), ("d4", "Dresses", "Black", "Mini", "Women", "Kenzo"),
         ("d5", "Dresses", "Blue", "Midi", "Women", "Kenzo"), ("d6", "Dresses", "Black", "Midi", "Women", "Kenzo"),
         ("t1", "T-shirts", "Black", None, "Men", "Acne Studios"), ("t2", "T-shirts", "White", None, "Men", "Acne Studios"),
         ("t3", "T-shirts", "Black", None, "Women", "Kenzo"), ("t4", "T-shirts", "Black", None, "Men", "Kenzo")]
SCHEMAS = {"Dresses": {"gender": dict(type="single_choice", values=["Women", "Men"]),
                       "colors": dict(type="multi_choice", values=["Black", "White", "Blue"]),
                       "length": dict(type="single_choice", values=["Mini", "Midi", "Maxi"])},
           "T-shirts": {"gender": dict(type="single_choice", values=["Women", "Men"]),
                        "colors": dict(type="multi_choice", values=["Black", "White", "Blue"])}}
QUERIES = ["black dress", "black dress", "white dress", "midi dress", "maxi dress for wedding", "black t-shirt",
           "mens t-shirt", "dress for a wedding", "wedding guest dress", "dress with lace", "lace dress"]
ROWS = [dict(phrase=p, kind="occasion", negated=False, english=p, concepts=["wedding_guest"], queries=q)
        for p, q in (("wedding guest", 3), ("for wedding", 4), ("wedding", 5))]
WEDDING = {"d1": 8, "d2": 9}
LACE = ["d1", "d3", "d5"]


def products():
    ps = []
    for pid, category, colour, length, gender, brand in ITEMS:
        features = dict(colors=[colour], gender=gender) | ({"length": length} if length else {})
        ps.append(conditions.prepare_product(dict(product_id=pid, category=category, section="x", brand=brand,
                                                  features=features, msrpUSD=100)))
    return ps


def suggester(with_details=False):
    ps = products()
    raw = np.array([[WEDDING.get(p["product_id"], 3)] for p in ps], float)
    detail_data = None
    if with_details:
        frame = pd.DataFrame([(pid, 0, "lace", "part") for pid in LACE], columns=["product_id", "rank", "name", "extent"])
        detail_data = details.Details(ps, frame, ["lace"], np.ones((1, 4), np.float32))
    return suggest.Suggester(ps, facets.load(ps, SCHEMAS), ROWS, None, detail_data,
                             [dict(id="wedding_guest", name="wedding guest", type="occasion")], raw,
                             {"Dresses": {"wedding_guest"}}, QUERIES), ps


def texts(out):
    return [x["text"] for x in out]


class Suggest(unittest.TestCase):
    def setUp(self):
        self.s, self.ps = suggester()

    def results(self, parse):
        tree, warnings = conditions.canonicalize(parser_adapter.to_condition(parse), conditions.Vocabulary(self.ps))
        self.assertEqual(warnings, [])
        return len(conditions.filter_products(tree, self.ps)["candidates"])

    def test_a_begun_word_becomes_a_category(self):
        first = self.s("dr")[0]
        self.assertEqual((first["text"], first["label"], first["count"]), ("dress", "category", 6))
        self.assertEqual(first["parse"], dict(category="Dresses", filters=[], residual=[]))
        self.assertEqual(texts(self.s("t-sh")), ["t-shirt"])

    def test_words_typed_before_the_category_filter_it(self):
        out = self.s("black dr")
        self.assertEqual((out[0]["text"], out[0]["count"]), ("black dress", 4))
        self.assertEqual(out[0]["parse"]["filters"], [dict(feature="colors", operator="equals_set", values=["Black"])])

    def test_after_a_space_only_what_narrows_the_results_with_enough_of_them(self):
        out = self.s("dress ")
        self.assertIn("black dress", texts(out))
        self.assertNotIn("women's dress", texts(out))  # every dress is for women
        self.assertNotIn("white dress", texts(out))  # one result, fewer than GENERAL_MIN
        self.assertTrue(all(x["count"] is None or x["count"] >= suggest.GENERAL_MIN for x in out))
        self.assertIn("men's t-shirt", texts(self.s("t-shirt ")))

    def test_a_feature_already_asked_for_is_not_suggested_again(self):
        self.assertFalse([x for x in self.s("black dress ") if x["label"] == "colour"])

    def test_counts_are_the_results_of_the_parse(self):
        checked = 0
        for typed in ("dr", "black dr", "dress ", "black dress ", "t-shirt ", "acn", "dress m", "men's t"):
            for x in self.s(typed):
                if x["count"] is not None:
                    self.assertEqual(x["count"], self.results(x["parse"]), (typed, x["text"]))
                    checked += 1
        self.assertGreater(checked, 8)

    def test_a_begun_word_is_finished_with_the_words_before_it(self):
        with mock.patch.object(suggest, "CONCEPT_MIN", 1):
            out = self.s("dress for w")
        self.assertEqual(out[0]["text"], "dress for wedding")
        self.assertEqual((out[0]["label"], out[0]["count"]), ("occasion", None))
        self.assertEqual(out[0]["parse"]["residual"], ["for wedding"])
        self.assertIn("midi dress", texts(self.s("dress m")))

    def test_a_filter_goes_before_the_occasion_before_the_product_word(self):
        with mock.patch.object(suggest, "CONCEPT_MIN", 1):
            out = self.s("wedding guest dress ")
        self.assertIn("black wedding guest dress", texts(out))
        self.assertEqual(next(x for x in out if x["text"] == "black wedding guest dress")["parse"]["residual"],
                         ["wedding guest"])

    def test_an_occasion_needs_enough_products_scoring_high(self):
        self.assertNotIn("wedding guest dress", texts(self.s("dress ")))  # 2 products, fewer than CONCEPT_MIN
        with mock.patch.object(suggest, "CONCEPT_MIN", 2):
            self.assertIn("wedding guest dress", texts(self.s("dress ")))

    def test_brands_after_three_letters(self):
        self.assertFalse([x for x in self.s("ac") if x["label"] == "brand"])
        out = {x["text"]: x["count"] for x in self.s("acn")}
        self.assertEqual(out, {"Acne Studios dress": 2, "Acne Studios t-shirt": 2})

    def test_words_not_understood_stay_but_leave_no_parse(self):
        out = self.s("cute xyz dress bl")
        self.assertEqual(texts(out), ["cute xyz black dress", "cute xyz blue dress"])
        self.assertTrue(all(x["parse"] is None and x["count"] is None for x in out))
        after = self.s("dress xyz ")  # the word stays, the suggestions add to the text around it
        self.assertIn("black dress xyz", texts(after))
        self.assertTrue(all("xyz" in x["text"] and x["parse"] is None for x in after))
        self.assertEqual(self.s("dress xyz"), [])  # a begun word nothing begins with

    def test_nothing_typed(self):
        self.assertEqual(self.s(""), [])
        self.assertEqual(self.s("   "), [])

    def test_a_detail_or_an_unknown_word_before_a_begun_category(self):
        s, _ = suggester(with_details=True)
        out = s("lace dr")
        self.assertEqual(texts(out), ["lace dress"])
        self.assertEqual((out[0]["parse"]["residual"], out[0]["count"]), (["lace"], None))  # lace only reorders
        out = s("glittery dr")
        self.assertEqual(texts(out), ["glittery dress"])
        self.assertIsNone(out[0]["parse"])

    def test_filters_before_details_and_no_word_left_hanging(self):
        s, _ = suggester(with_details=True)
        self.assertIn("black lace dress", texts(s("lace dress ")))
        with mock.patch.object(suggest, "CONCEPT_MIN", 1):
            self.assertTrue(all(t.startswith("dress for ") and "for with" not in t for t in texts(s("dress for w"))))

    def test_details_as_shoppers_write_them(self):
        s, _ = suggester(with_details=True)
        self.assertIn("lace dress", texts(s("dress ")))
        self.assertEqual(texts(s("dress with l")), ["dress with lace"])
        self.assertEqual(s("dress with l")[0]["parse"]["residual"], ["with lace"])


SHOPPER = [("black dress", 50), ("black dresses for women", 40), ("dress for wedding guest", 30), ("midi black dress", 20),
           ("white t shirt", 25), ("dress pants", 10)]


def shopper_index():
    return shopper_queries.QueryIndex([q for q, _ in SHOPPER], [n for _, n in SHOPPER], suggest.STOPWORDS)


class ShopperQueries(unittest.TestCase):
    def setUp(self):
        self.index = shopper_index()
        ps = products()
        self.s = suggest.Suggester(ps, facets.load(ps, SCHEMAS), ROWS, None, None,
                                   [dict(id="wedding_guest", name="wedding guest", type="occasion")],
                                   np.full((len(ps), 1), 3.0), {"Dresses": {"wedding_guest"}}, SHOPPER, self.index)

    def text(self, ids):
        return [self.index.text[i] for i in ids]

    def test_most_searched_completions_of_a_prefix(self):
        self.assertEqual(self.text(self.index.prefix("black d", 5)), ["black dress", "black dresses for women"])
        self.assertEqual(self.text(self.index.prefix("dress ", 5)), ["dress for wedding guest", "dress pants"])

    def test_words_in_any_order_and_plurals(self):
        self.assertEqual(self.text(self.index.anywhere(["dress"], "bl", 5)),
                         ["black dress", "black dresses for women", "midi black dress"])
        self.assertEqual(self.text(self.index.anywhere(["dresses", "black"], "", 5)),
                         ["black dress", "black dresses for women", "midi black dress"])
        self.assertEqual(self.text(self.index.anywhere([], "mid", 5)), ["midi black dress"])

    def test_shopper_queries_first_with_their_parse(self):
        out = self.s("black dr")
        self.assertEqual([x["text"] for x in out[:2]], ["black dress", "black dresses for women"])
        self.assertEqual(out[0]["label"], "popular")
        self.assertEqual(out[0]["parse"], dict(category="Dresses", residual=[], filters=[
            dict(feature="colors", operator="equals_set", values=["Black"])]))
        keys = [shopper_queries.merge_key(suggest.words(x["text"]), suggest.STOPWORDS) for x in out]
        self.assertEqual(len(keys), len(set(keys)))  # the catalog's "black dress" is not shown twice

    def test_typos_are_corrected_when_little_is_found(self):
        self.assertEqual(self.s.corrected("blakc dres"), "black dres")
        self.assertIn("black dress", [x["text"] for x in self.s("blakc dres")])
        self.assertIsNone(self.s.corrected("black dress "))  # nothing to correct
        self.assertEqual(suggest.osa("dress", "drses", 2), 1)
        self.assertEqual(suggest.osa("dress", "skirt", 2), 3)

    def test_plural_endings(self):
        stems = [shopper_queries.stem(w) for w in ("dress", "dresses", "pants", "boxes", "shoes", "jeans", "status")]
        self.assertEqual(stems, ["dress", "dress", "pant", "box", "shoe", "jean", "status"])


if __name__ == "__main__":
    unittest.main()
