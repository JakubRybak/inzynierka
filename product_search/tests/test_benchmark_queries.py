import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path[:0] = [str(TESTS), str(TESTS.parent), str(TESTS.parents[1] / "ranking")]
import benchmark_queries as bq
import parser_adapter as pa


def benchmark(*rows):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["query", "expected_output", "language", "source"])
    for query, category, filters, residual in rows:
        w.writerow([query, json.dumps(dict(category=category, filters=filters, residual=residual)), "en", "test"])
    return [("evaluation/ranking/benchmark_queries/test.csv", out.getvalue())]


def queries(split, n):
    """n query texts of one split."""
    out, i = [], 0
    while len(out) < n:
        q = f"query {i}"
        if bq.split(bq.query_id(q, "Jeans")) == split:
            out.append(q)
        i += 1
    return out


class Benchmark(unittest.TestCase):
    def setUp(self):
        self.dev, self.test = queries("dev", 7), queries("test", 1)
        rows = [(q, "Jeans", [{"feature": "fit", "operator": "in", "values": ["Slim"]}], ["stretch"] if i < 6 else [])
                for i, q in enumerate(self.dev)]
        rows += [(self.test[0], "Jeans", [], []), (self.dev[0], "Jeans", [], ["duplicate"])]
        self.rows = bq.load(benchmark(*rows))

    def test_split_is_the_ranking_evaluation_split(self):
        import hashlib
        qid = hashlib.sha256("black jeans|Jeans".encode()).hexdigest()[:12]
        self.assertEqual(bq.query_id("black jeans", "Jeans"), qid)
        self.assertEqual(bq.split(qid), "dev" if int(hashlib.sha256(f"split|{qid}".encode()).hexdigest(), 16) % 2 == 0
                         else "test")

    def test_repeated_query_kept_once(self):
        self.assertEqual(len(self.rows), 8)
        self.assertEqual(next(r for r in self.rows if r["query"] == self.dev[0])["residual"], ["stretch"])

class Files(unittest.TestCase):
    def test_the_benchmark_files_are_read(self):
        self.assertEqual({r["split"] for r in bq.ROWS}, {"dev", "test"})
        with tempfile.TemporaryDirectory() as empty, self.assertRaises(FileNotFoundError):
            bq.benchmark_files(Path(empty))


class AroundPrice(unittest.TestCase):
    def test_around_becomes_a_range(self):
        raw = {"category": "Jeans", "filters": [{"feature": "price", "operator": "around", "value": 100}]}
        self.assertEqual(pa.to_condition(raw)["args"][1:], [
            {"feature": "price", "operator": "gte", "value": 80.0},
            {"feature": "price", "operator": "lte", "value": 120.0}])


if __name__ == "__main__":
    unittest.main()
