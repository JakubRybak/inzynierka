"""Validate annotations, sampling, exclusions and separation from few-shot examples."""
import csv
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from experiments.feature_extraction.schema import allowed_values, load_schemas
from experiments.query_parsing.benchmark.dataset import (
    QUERIES, load_dataset_rows, load_excluded_ids, query_id,
)
from experiments.query_parsing.benchmark.run import assert_no_data_leakage
from experiments.query_parsing.core.catalog import load_query_catalog, validate_response


class QuerySchemaTests(unittest.TestCase):
    def test_raw_csv_filters_match_product_schemas(self):
        schemas, _ = load_schemas()
        by_category = {category: schema for (_, category), schema in schemas.items()}
        self.assertEqual(len(by_category), len(schemas), "Category names must be unique")
        paths = sorted(QUERIES.rglob("*.csv"))
        self.assertTrue(paths, f"No CSV files found in {QUERIES}")

        for path in paths:
            with self.subTest(file=str(path.relative_to(QUERIES))):
                with path.open(encoding="utf-8", newline="") as handle:
                    reader = csv.DictReader(handle)
                    self.assertIn("expected_output", reader.fieldnames or [])
                    has_rows = False
                    for row in reader:
                        has_rows = True
                        with self.subTest(line=reader.line_num, query=row.get("query")):
                            expected = json.loads(row["expected_output"])
                            category = expected["category"]
                            filters = expected["filters"]
                            self.assertIsInstance(filters, list)
                            if category is None:
                                self.assertEqual(filters, [])
                                continue
                            self.assertIn(category, by_category)
                            for clause in filters:
                                with self.subTest(feature=clause.get("feature")):
                                    self.assert_filter_values(clause, by_category[category])
                    self.assertTrue(has_rows, "CSV has no query rows")

    def assert_filter_values(self, clause, schema):
        feature = clause["feature"]
        if feature == "price":
            value = clause.get("value")
            self.assertIn(type(value), (int, float))
            self.assertTrue(math.isfinite(value) and value >= 0, f"Invalid price: {value!r}")
            return

        values = clause.get("values")
        self.assertIsInstance(values, list)
        self.assertTrue(values and all(isinstance(value, str) and value.strip() for value in values))
        if feature == "brand":
            return

        self.assertIn(feature, schema)
        unknown = set(values) - (allowed_values(schema[feature]) - {"Other", "Not Applicable", "Unknown"})
        self.assertFalse(unknown, f"Unsupported values for {feature}: {sorted(unknown)!r}")


class DatasetExclusionTests(unittest.TestCase):
    def test_identity_normalizes_case_unicode_and_whitespace(self):
        self.assertEqual(query_id('  BIAŁA\t koszulka\n'), query_id('biała koszulka'))
        self.assertEqual(query_id('cafe\u0301'), query_id('café'))
        self.assertNotEqual(query_id('red shirt'), query_id('blue shirt'))

    def test_formats_and_multiple_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/'old.json').write_text(json.dumps({'queries': [{'query': 'RED SHIRT'}]}))
            (folder/'old.jsonl').write_text(json.dumps({'query': 'blue shirt'}))
            (folder/'ids.txt').write_text(query_id('green shirt')+'\n')
            (folder/'old.csv').write_text('query_id\n'+query_id('white shirt')+'\n')
            ids = load_excluded_ids([folder/name for name in ['old.json','old.jsonl','ids.txt','old.csv']])
            self.assertEqual(ids, {query_id(color+' shirt') for color in ['red','blue','green','white']})

    def test_exclusion_before_sampling_and_deduplication(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rows = [{'query': q, 'expected': {'category': c, 'filters': [], 'residual': []}}
                    for q,c in [('red shirt','Shirts'),('RED  SHIRT','Shirts'),('blue shirt','Shirts'),('boots',None)]]
            dataset=folder/'data.json';dataset.write_text(json.dumps(rows))
            exclude=folder/'old.json';exclude.write_text(json.dumps([{'query':'boots'}]))
            a=load_dataset_rows(dataset,size=2,seed=42,exclude=[exclude])
            b=load_dataset_rows(dataset,size=2,seed=42,exclude=[exclude])
            self.assertEqual(a,b)
            self.assertEqual({r['query_id'] for r in a},{query_id('red shirt'),query_id('blue shirt')})
            with self.assertRaises(ValueError):
                load_dataset_rows(dataset,size=3,exclude=[exclude])

    def test_invalid_exclusion_is_not_silently_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'bad.json';path.write_text('[{"index": 1}]')
            with self.assertRaises(ValueError):load_excluded_ids([path])
            with self.assertRaises(FileNotFoundError):load_excluded_ids([Path(tmp)/'missing.csv'])

    def test_cli_excludes_old_benchmark_reproducibly(self):
        old=Path('experiments/query_parsing/results/benchmark_50_seed42.json')
        command=[sys.executable,'-m','experiments.query_parsing.benchmark.dataset','--size','100','--seed','42','--exclude',str(old)]
        first=subprocess.run(command,capture_output=True,text=True,check=True)
        second=subprocess.run(command,capture_output=True,text=True,check=True)
        self.assertEqual(first.stdout,second.stdout)
        rows=list(csv.DictReader(first.stdout.splitlines()))
        self.assertEqual(len(rows),100)
        self.assertEqual(len({r['query_id'] for r in rows}),100)
        self.assertFalse({r['query_id'] for r in rows}&load_excluded_ids([old]))
        self.assertIn('eligible queries remain',first.stderr)
        failed=subprocess.run(command[:3]+['--size','99999','--exclude',str(old)],capture_output=True,text=True)
        self.assertNotEqual(failed.returncode,0)
        self.assertEqual(failed.stdout,'')
        self.assertIn('only',failed.stderr)


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = load_dataset_rows(size=None)

    def test_dataset_loader(self):
        self.assertTrue(self.rows)
        self.assertTrue(all(row["query_id"] and row["query"].strip() for row in self.rows))
        self.assertEqual(len({row["query_id"] for row in self.rows}), len(self.rows))

    def test_zero_overlap_between_few_shots_and_all_benchmark_queries(self):
        assert_no_data_leakage(self.rows)

    def test_expected_filter_features_and_values_exist_in_schema(self):
        catalog = load_query_catalog()
        for row in self.rows:
            with self.subTest(query=row["query"]):
                expected = row["expected"].copy()
                category = expected.pop("category")
                if category is None:
                    self.assertEqual(expected, {"filters": [], "residual": []})
                else:
                    self.assertIn(category, catalog)
                    validate_response(expected, category, catalog)

    def test_sampling_and_custom_json_dataset(self) -> None:
        rows_30 = load_dataset_rows(size=30, seed=42)
        self.assertEqual(len(rows_30), 30)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_json = Path(tmpdir) / "custom_test.json"
            tmp_json.write_text(
                json.dumps(rows_30[:5], ensure_ascii=False),
                encoding="utf-8",
            )
            loaded_custom = load_dataset_rows(dataset_path=tmp_json, size=None)
            self.assertEqual(len(loaded_custom), 5)
