"""Queries of the parser benchmark with their reviewed parses, split into dev and test."""
import csv
import hashlib
import io
import json

import common

BENCHMARK = common.REPO / "experiments/query_parsing/benchmark/queries"


def benchmark_files(folder=BENCHMARK):
    """-> [(path, csv text)] of the benchmark files."""
    return [(p.relative_to(common.REPO).as_posix(), p.read_text(encoding="utf-8")) for p in sorted(folder.rglob("*.csv"))]


def query_id(query, category):
    return hashlib.sha256(f"{query}|{category}".encode()).hexdigest()[:12]


def split(qid):
    return "dev" if int(hashlib.sha256(f"split|{qid}".encode()).hexdigest(), 16) % 2 == 0 else "test"


def load(files):
    """-> [{id, query, split, category, filters, residual}]; a repeated query and category is kept once."""
    rows = {}
    for path, text in files:
        for row in csv.DictReader(io.StringIO(text)):
            parse = json.loads(row["expected_output"])
            qid = query_id(row["query"], parse["category"])
            rows.setdefault(qid, dict(id=qid, query=row["query"], split=split(qid), category=parse["category"],
                                      filters=parse["filters"], residual=parse["residual"]))
    return list(rows.values())


ROWS = load(benchmark_files())
