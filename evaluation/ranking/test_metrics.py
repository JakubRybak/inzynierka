"""Tests of the metrics of the ranking evaluation (evaluate.py and final.py) on examples computed by hand.

    python -m pytest experiments/ranking/test_metrics.py
"""
import math
from pathlib import Path
import sys
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "experiments" / "ranking")]
import evaluate as ev  # noqa: E402
import final  # noqa: E402
import jev_reranker  # noqa: E402

LOG3 = math.log2(3)


class Metrics(unittest.TestCase):
    def test_dcg_gains_and_discounts(self):
        self.assertAlmostEqual(ev.dcg([3, 2, 0]), 7 + 3 / LOG3)
        self.assertEqual(ev.dcg([]), 0)

    def test_the_best_order_scores_one(self):
        m = ev.metrics(["a", "b", "c"], {"a": 3, "b": 2, "c": 0})
        self.assertEqual((m["ndcg"], m["mrr"], m["p1"], m["unjudged"]), (1.0, 1.0, 1.0, 0))

    def test_a_worse_order(self):
        m = ev.metrics(["a", "b", "c"], {"a": 0, "b": 2, "c": 3})
        self.assertAlmostEqual(m["ndcg"], (3 / LOG3 + 7 / 2) / (7 + 3 / LOG3))
        self.assertEqual((m["mrr"], m["p1"]), (0.5, 0.0))
        self.assertEqual(ev.metrics(["a", "b", "c"], {"a": 1, "b": 0, "c": 2})["mrr"], 1 / 3)

    def test_the_best_order_uses_every_judged_product(self):
        m = ev.metrics(["a"], {"a": 1, "b": 3})  # b was judged for another ranking
        self.assertAlmostEqual(m["ndcg"], 1 / (7 + 1 / LOG3))

    def test_unjudged_products_count_as_zero(self):
        m = ev.metrics(["x", "a"], {"a": 3})
        self.assertAlmostEqual(m["ndcg"], 1 / LOG3)
        self.assertEqual(m["unjudged"], 1)

    def test_only_the_first_ten_count(self):
        top = [f"p{i}" for i in range(12)]
        grades = {p: 0 for p in top} | {"p10": 3}
        m = ev.metrics(top, grades)
        self.assertEqual((m["ndcg"], m["mrr"], m["p1"]), (0.0, 0.0, 0.0))

    def test_queries_that_cannot_tell_rankings_apart(self):
        m = ev.metrics(["a", "b"], {"a": 0, "b": 0})
        self.assertEqual((m["ndcg"], m["mrr"], m["p1"]), (None, None, None))
        m = ev.metrics(["a", "b"], {"a": 1, "b": 0})  # nothing relevant: an order, but no first hit
        self.assertEqual((m["ndcg"], m["mrr"], m["p1"]), (1.0, None, None))

    def test_precision_and_errors_over_what_is_shown(self):
        m = final.scores(["a", "b", "c", "x"], {"a": 3, "b": 2, "c": 0})
        self.assertEqual((m["p10"], m["err10"]), (0.5, 0.25))  # the unjudged x is neither
        m = final.scores([], {"a": 3})
        self.assertEqual((m["p10"], m["err10"], m["ndcg"]), (0.0, None, 0.0))


class Bootstrap(unittest.TestCase):
    def test_the_same_seed_gives_the_same_interval(self):
        values = [0, 1, 1, 0.5, 0.2, 0.9, 0.4]
        self.assertEqual(ev.bootstrap(values), ev.bootstrap(values))

    def test_the_interval_holds_the_mean(self):
        mean, lo, hi = ev.bootstrap([0.0, 1.0] * 50)
        self.assertEqual(mean, 0.5)
        self.assertTrue(0.35 < lo < 0.5 < hi < 0.65)
        for x in ev.bootstrap([0.7] * 20):
            self.assertAlmostEqual(x, 0.7)


class Table(unittest.TestCase):
    GRADES = {"q1": {"a": 3, "b": 0}, "q2": {"c": 3, "d": 0}, "q3": {"e": 0}}
    RUNS = {"base": {"q1": {"top": ["b", "a"]}, "q2": {"top": ["d", "c"]}, "q3": {"top": ["e"]}},
            "good": {"q1": {"top": ["a", "b"]}, "q2": {"top": ["c", "d"]}, "q3": {"top": ["e"]}}}

    def test_rows_and_the_paired_difference(self):
        lines = final.table(self.RUNS, self.GRADES, ["q1", "q2", "q3"], ["base", "good"], "base")
        worse = 1 / LOG3  # the relevant product second of two
        # q3 has no nDCG (all 0), but its shown product is an error in P@10 and errors@10
        self.assertEqual(lines[2], f"| base | 2 | {worse:.3f} [{worse:.3f}, {worse:.3f}] | +0.000 [+0.000, +0.000] | "
                                   f"0.500 | 0.000 | 0.333 | 0.667 |")
        self.assertEqual(lines[3], f"| good | 2 | 1.000 [1.000, 1.000] | +{1 - worse:.3f} [+{1 - worse:.3f}, "
                                   f"+{1 - worse:.3f}] | 1.000 | 1.000 | 0.333 | 0.667 |")

    def test_a_ranking_without_runs_is_left_out(self):
        lines = final.table(self.RUNS, self.GRADES, ["q1"], ["base", "missing"], "base")
        self.assertEqual(len(lines), 3)


class Reruns(unittest.TestCase):
    def jev(self, **rerank):
        return dict(ranking="hybrid_jev_vision", n=30, top=[], rerank=rerank)

    def test_a_jev_run_with_another_first_stage_weight_is_run_again(self):
        self.assertTrue(final.kept(self.jev(status="applied", blend=jev_reranker.BLEND)))
        self.assertFalse(final.kept(self.jev(status="applied", blend=jev_reranker.BLEND + 0.5)))
        # made before the runs recorded the weight
        self.assertEqual(final.kept(self.jev(status="applied")), final.FIRST_BLEND == jev_reranker.BLEND)

    def test_failures_are_run_again(self):
        self.assertFalse(final.kept(self.jev(status="fallback")))
        self.assertTrue(final.kept(self.jev(status="skipped")))
        self.assertTrue(final.kept(dict(ranking="hybrid", n=30, top=[])))
        self.assertFalse(final.kept(dict(ranking="random", n=0, top=[], error="parse: HTTP 402")))


if __name__ == "__main__":
    unittest.main()
