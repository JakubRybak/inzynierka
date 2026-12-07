import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "core"),
                str(Path(__file__).resolve().parents[2] / "ranking")]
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
        self.assertIn("dress in black", texts(out))
        self.assertNotIn("dress for women", texts(out))  # every dress is for women
        self.assertNotIn("dress in white", texts(out))  # one result, fewer than GENERAL_MIN
        self.assertTrue(all(x["count"] is None or x["count"] >= suggest.GENERAL_MIN for x in out))
        self.assertIn("t-shirt for men", texts(self.s("t-shirt ")))

    def test_every_suggestion_starts_with_the_typed_text(self):
        for typed in ("dr", "black dr", "dress ", "black dress ", "dress m", "t-shirt ", "acn", "lace dress "):
            for x in self.s(typed):
                self.assertTrue(suggest.extends(suggest.words(x["text"]), suggest.words(typed), typed.endswith(" ")),
                                (typed, x["text"]))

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
        self.assertIn("dress midi", texts(self.s("dress m")))  # finished where it is typed

    def test_after_a_space_the_addition_reads_well_after_the_product_word(self):
        with mock.patch.object(suggest, "CONCEPT_MIN", 1):
            out = self.s("wedding guest dress ")
        self.assertIn("wedding guest dress in black", texts(out))
        self.assertEqual(next(x for x in out if x["text"] == "wedding guest dress in black")["parse"]["residual"],
                         ["wedding guest"])

    def test_an_occasion_needs_enough_products_scoring_high(self):
        self.assertNotIn("dress for wedding", texts(self.s("dress ")))  # 2 products, fewer than CONCEPT_MIN
        with mock.patch.object(suggest, "CONCEPT_MIN", 2):
            self.assertIn("dress for wedding", texts(self.s("dress ")))

    def test_brands_after_three_letters(self):
        self.assertFalse([x for x in self.s("ac") if x["label"] == "brand"])
        out = {x["text"]: x["count"] for x in self.s("acn")}
        self.assertEqual(out, {"Acne Studios dress": 2, "Acne Studios t-shirt": 2})

    def test_words_not_understood_stay_but_leave_no_parse(self):
        out = self.s("cute xyz dress bl")
        self.assertEqual(texts(out), ["cute xyz dress black", "cute xyz dress blue"])
        self.assertTrue(all(x["parse"] is None and x["count"] is None for x in out))
        after = self.s("dress xyz ")  # the word stays, the suggestions add to the text around it
        self.assertIn("dress xyz in black", texts(after))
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
        self.assertIn("lace dress in black", texts(s("lace dress ")))
        with mock.patch.object(suggest, "CONCEPT_MIN", 1):
            self.assertTrue(all(t.startswith("dress for ") and "for with" not in t for t in texts(s("dress for w"))))

    def test_after_a_negation_word_the_details_left_out(self):
        s, _ = suggester(with_details=True)
        for typed in ("dress without ", "dress witho", "dress without la"):
            out = s(typed)
            self.assertEqual(texts(out)[0], "dress without lace", typed)
            self.assertEqual(out[0]["parse"], dict(category="Dresses", filters=[], residual=["without lace"]))
            self.assertTrue(all(t.startswith("dress without ") for t in texts(out)), typed)
        out = s("dress with no ")
        self.assertEqual((out[0]["text"], out[0]["parse"]["residual"]), ("dress with no lace", ["with no lace"]))

    def test_a_negated_detail_is_read_and_not_suggested_again(self):
        s, _ = suggester(with_details=True)
        reading = s.read(suggest.words("dress without lace"))
        self.assertEqual((reading["unknown"], reading["soft"], reading["negated"]), (0, ["without lace"], {0}))
        self.assertFalse([t for t in texts(s("dress without lace ")) if "lace" in t.split()[3:]])

    def test_details_as_shoppers_write_them(self):
        s, _ = suggester(with_details=True)
        self.assertIn("dress with lace", texts(s("dress ")))
        self.assertEqual(texts(s("dress with l")), ["dress with lace"])
        self.assertEqual(s("dress with l")[0]["parse"]["residual"], ["with lace"])


SHOPPER = [("black dress", 50), ("black dresses for women", 40), ("dress for wedding guest", 30), ("midi black dress", 20),
           ("white t shirt", 25), ("dress pants", 10), ("coat for winter", 40), ("hoodie for winter", 30),
           ("polka dot skirt", 40), ("dresses for men", 60), ("t shirt white women", 35)]
# searches with each word over every clothing search: "blakc" is a typo of "black", "swift" a word of its own
WORD_COUNTS = {"black": 100000, "blakc": 5, "dress": 80000, "swift": 900, "shift": 1000}


def shopper_index():
    return shopper_queries.QueryIndex([q for q, _ in SHOPPER], [n for _, n in SHOPPER], suggest.STOPWORDS)


class ShopperQueries(unittest.TestCase):
    def setUp(self):
        self.index = shopper_index()
        ps = products()
        self.s = suggest.Suggester(ps, facets.load(ps, SCHEMAS), ROWS, None, None,
                                   [dict(id="wedding_guest", name="wedding guest", type="occasion")],
                                   np.full((len(ps), 1), 3.0), {"Dresses": {"wedding_guest"}}, SHOPPER, self.index,
                                   WORD_COUNTS)

    def text(self, ids):
        return [self.index.text[i] for i in ids]

    def test_most_searched_completions_of_a_prefix(self):
        self.assertEqual(self.text(self.index.prefix("black d", 5)), ["black dress", "black dresses for women"])
        self.assertEqual(self.text(self.index.prefix("dress ", 5)), ["dress for wedding guest", "dress pants"])

    def test_shopper_queries_first_with_their_parse(self):
        out = self.s("black dr")
        self.assertEqual([x["text"] for x in out[:2]], ["black dress", "black dresses for women"])
        self.assertEqual(out[0]["label"], "popular")
        self.assertEqual(out[0]["parse"], dict(category="Dresses", residual=[], filters=[
            dict(feature="colors", operator="equals_set", values=["Black"])]))
        keys = [shopper_queries.merge_key(suggest.words(x["text"]), suggest.STOPWORDS) for x in out]
        self.assertEqual(len(keys), len(set(keys)))  # the catalog's "black dress" is not shown twice

    def test_the_corrected_text_comes_first(self):
        self.assertEqual(self.s.corrected("blakc dres")[0], "black dres")
        self.assertEqual(self.s("blakc dres")[0]["text"], "black dress")
        self.assertIsNone(self.s.corrected("black dress "))  # nothing to correct
        self.assertEqual(suggest.osa("dress", "drses", 2), 1)
        self.assertEqual(suggest.osa("dress", "skirt", 2), 3)

    def test_a_word_searched_often_is_not_a_typo(self):
        self.assertEqual(self.s.closest("blakc", begun=False), ("black", 5 / 100000))
        self.assertIsNone(self.s.closest("swift", begun=False))  # nearly as searched as "shift"

    def test_nothing_the_catalog_has_nothing_for(self):
        self.assertTrue(self.s.empty(["dresses", "for", "men"]))  # no dress for men
        self.assertTrue(self.s.empty("t shirt white women".split()))  # the white T-shirt is for men
        self.assertFalse(self.s.empty(["black", "dress"]))
        self.assertNotIn("dresses for men", [x["text"] for x in self.s("dresses f")])
        self.assertNotIn("t shirt white women", [x["text"] for x in self.s("t shirt wh")])

    def test_one_suggestion_per_query_however_written(self):
        same = {suggest.same_query(suggest.words(t)) for t in
                ("leather jacket for woman", "womens leather jacket", "leather jackets women", "ladies leather jacket")}
        self.assertEqual(len(same), 1)
        self.assertNotEqual(suggest.same_query(["dress", "for", "men"]), suggest.same_query(["dress", "for", "women"]))

    def test_abbreviations_lose_their_dots(self):
        self.assertEqual(suggest.words("A.P.C. dress"), ["apc", "dress"])
        self.assertEqual(suggest.words("u.s. polo"), ["us", "polo"])
        self.assertEqual(suggest.words("dr. martens t-shirt"), ["dr", "martens", "t", "shirt"])

    def test_the_word_model_finishes_texts_no_query_starts_with(self):
        model = self.s.model
        self.assertEqual([w for w, _ in model.next_words(["dress", "for"], "wint", "Dresses", 3)], ["winter"])
        self.assertEqual(model.follower("polka"), "dot")
        self.assertIsNone(model.follower("white"))  # "t" follows it in too few searches
        out = self.s("dress for wint")
        self.assertEqual((out[0]["text"], out[0]["label"]), ("dress for winter", "completion"))
        self.assertNotIn("black for winter", [x["text"] for x in self.s("black for wint")])  # names no product

    def test_plural_endings(self):
        stems = [shopper_queries.stem(w) for w in ("dress", "dresses", "pants", "boxes", "shoes", "jeans", "status")]
        self.assertEqual(stems, ["dress", "dress", "pant", "box", "shoe", "jean", "status"])


if __name__ == "__main__":
    unittest.main()
