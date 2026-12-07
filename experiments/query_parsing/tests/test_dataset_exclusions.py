"""Offline checks for exclusion formats and independent sampling."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from experiments.query_parsing.benchmark.dataset import load_dataset_rows, load_excluded_ids, query_id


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
        old=Path('experiments/query_parsing/benchmark/results/benchmark_50_seed42.json')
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


if __name__ == '__main__':
    unittest.main()
