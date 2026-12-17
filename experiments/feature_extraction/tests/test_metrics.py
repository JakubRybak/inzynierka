"""Scoring must distinguish abstentions from incorrect assignments."""
import unittest

from experiments.feature_extraction.shared.common import metrics


class MetricsTests(unittest.TestCase):
    def test_partial_coverage_and_grouping(self):
        records = [
            dict(category=category, checks=[dict(feature='fit', source='llm',
                                                 assigned=assigned, correct=correct)])
            for category, assigned, correct in [
                ('T-shirts', True, True), ('T-shirts', True, False), ('Dresses', False, False)
            ]
        ]
        scores = metrics(records)
        expected = dict(total=3, assigned=2, correct=1, coverage=2/3,
                        accuracy_assigned=0.5, accuracy_all=1/3)
        for group in ('all', 'feature:fit', 'source:llm'):
            self.assertEqual(scores[group], expected)
        self.assertEqual(scores['category:T-shirts']['coverage'], 1)
        self.assertIsNone(scores['category:Dresses']['accuracy_assigned'])
        self.assertEqual(scores['category:Dresses']['accuracy_all'], 0)
