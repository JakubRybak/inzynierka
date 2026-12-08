"""Runs every test suite under coverage and writes unit_tests.md.

    python evaluation/unit_tests/unit_tests.py
"""
import ast
from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from coverage.parser import PythonParser

REPO = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_suffix(".md")
SUITES = [  # (name, what it tests, path of its tests)
    ("search UI", "query parsing adapter, filters, index loading, the page without caching", "search_ui/tests"),
    ("search suggestions", "the suggestions of the search bar", "search_ui/tests/test_suggest.py"),
    ("ranking", "phrase bank, concepts, colours, details, Jev reranker", "ranking/tests"),
    ("sentence ranking", "the ranking by the sentences of the descriptions", "ranking/tests/test_sentences.py"),
    ("ranking experiments", "the baseline rankings", "experiments/ranking"),
    ("ranking evaluation", "the metrics of the final evaluation and which runs are repeated", "evaluation/ranking"),
    ("feature extraction", "prompts, schemas, keywords, the Gemini client and the batch pipeline",
     "feature_extraction/tests"),
    ("feature extraction evaluation", "preparation, transport and scoring of the evaluation runs",
     "evaluation/feature_extraction/tests"),
    ("query parsing experiments", "the query schema and the two-step parser", "experiments/query_parsing/tests"),
    ("query parser", "the production parser", "query_parsing/tests"),
    ("dataset preparation", "catalog preparation from Fashion-Gen", "dataset_preparation/tests"),
    ("image processing", "image reading and writing of the image modules", "image_processing/tests"),
]
IGNORE = {"search_ui/tests": ["search_ui/tests/test_suggest.py"], "ranking/tests": ["ranking/tests/test_sentences.py"]}
SOURCES = ["search_ui", "ranking", "experiments", "evaluation", "feature_extraction", "query_parsing"]
PARTS = [  # (part of the code, path prefix), the first matching prefix wins
    ("search UI: suggestions", "search_ui/core/suggest.py"), ("search UI: suggestions", "search_ui/core/shopper_queries.py"),
    ("search UI: core modules", "search_ui/core/"), ("search UI: offline data scripts", "search_ui/offline/"),
    ("search UI: server and index", "search_ui/"), ("ranking: offline data scripts", "ranking/offline/"),
    ("ranking: sentences", "ranking/sentences.py"), ("ranking", "ranking/"), ("ranking experiments", "experiments/ranking/"),
    ("ranking evaluation", "evaluation/ranking/"), ("suggestion evaluation", "evaluation/suggestions/"),
    ("query parsing experiments", "experiments/query_parsing/"), ("query parsing evaluation", "evaluation/query_parsing/"),
    ("feature extraction experiments", "experiments/feature_extraction/"),
    ("feature extraction evaluation", "evaluation/feature_extraction/"), ("feature extraction", "feature_extraction/"),
    ("query parser", "query_parsing/"), ("image processing", "image_processing/"),
    ("dataset preparation", "dataset_preparation/")]
IO = re.compile(r"\b(tempfile|TemporaryDirectory|NamedTemporaryFile|write_text|read_text|write_bytes|read_bytes|"
                r"to_parquet|read_parquet|to_csv|read_csv|np\.save|np\.load|savez|json\.dump|json\.load|sqlite3|"
                r"open\(|mkdir|unlink|\.exists\(\))")


def io_tests(path):
    """{(class, test): whether it reads or writes files} for the tests of one file."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    source = path.read_text(encoding="utf-8").splitlines()

    def text(node):
        return "\n".join(source[node.lineno - 1:node.end_lineno])

    out = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
            out[(None, node.name)] = bool(IO.search(text(node)))
        if isinstance(node, ast.ClassDef):
            setup = any(isinstance(f, ast.FunctionDef) and f.name in ("setUp", "setUpClass") and IO.search(text(f))
                        for f in node.body)
            for f in node.body:
                if isinstance(f, ast.FunctionDef) and f.name.startswith("test"):
                    out[(node.name, f.name)] = setup or bool(IO.search(text(f)))
    return out


def run(tmp):
    rows = []
    for n, (name, what, path) in enumerate(SUITES):
        xml = tmp / f"{n}.xml"
        done = subprocess.run([sys.executable, "-m", "coverage", "run", "--parallel-mode", f"--data-file={tmp}/.coverage",
                               f"--source={','.join(SOURCES)}", "--omit=*/tests/*,*/test_*.py", "-m", "pytest", path, *[f"--ignore={i}" for i in IGNORE.get(path, ())],
                               "-q", "-p", "no:cacheprovider", f"--junitxml={xml}"],
                              cwd=REPO, capture_output=True, text=True)
        last = (done.stdout.strip().splitlines() or [""])[-1]
        subtests = int(m.group(1)) if (m := re.search(r"(\d+) subtests passed", last)) else 0
        cases = []
        for case in ET.parse(xml).getroot().iter("testcase"):
            status = "failed" if case.find("failure") is not None or case.find("error") is not None else \
                "skipped" if case.find("skipped") is not None else "passed"
            cases.append(dict(classname=case.get("classname"), name=case.get("name"), status=status,
                              time=float(case.get("time") or 0)))
        rows.append(dict(name=name, what=what, path=path, cases=cases, subtests=subtests, summary=last))
    subprocess.run([sys.executable, "-m", "coverage", "combine", f"--data-file={tmp}/.coverage"], cwd=REPO,
                   capture_output=True)
    subprocess.run([sys.executable, "-m", "coverage", "json", f"--data-file={tmp}/.coverage", "-o", f"{tmp}/cov.json"],
                   cwd=REPO, capture_output=True)
    return rows, json.loads((tmp / "cov.json").read_text())


def test_file(path, classname):
    """The test file of a JUnit class name (module.Class or module)."""
    base = REPO / path
    parts = classname.split(".")
    for k in range(len(parts), 0, -1):
        for candidate in (base / Path(*parts[-k:]).with_suffix(".py"), base.parent / Path(*parts[-k:]).with_suffix(".py"),
                          REPO / Path(*parts[:k]).with_suffix(".py")):
            if candidate.is_file():
                return candidate, parts[k:] or [None]
    return (base, [parts[-1]]) if base.is_file() else (None, [None])


def main():
    with tempfile.TemporaryDirectory() as t:
        rows, cov = run(Path(t))
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    lines = ["# Unit tests", "",
             f"Generated by `python evaluation/unit_tests/unit_tests.py` on {date.today().isoformat()} at commit {commit}. "
             "No test calls an API: the clients of Gemini, Jev, Cerebras and Cloud Storage are replaced by fakes. A "
             "test counts as an input/output (I/O) test when it, or the setUp of its class, writes or reads files "
             "(temporary folders, JSON, Parquet, NumPy, SQLite, CSV). Subtests are the cases checked in loops inside "
             "a test.", "", "## Results", "",
             "| suite | what it tests | tests | passed | failed | skipped | I/O tests | subtests | time |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    appendix, total = [], Counter()
    for r in rows:
        by_file, io_count = defaultdict(list), 0
        for c in r["cases"]:
            path, rest = test_file(r["path"], c["classname"])
            io = io_tests(path).get((rest[0] if rest and rest[0] != c["name"] else None, c["name"]), False) if path else False
            io = io or (path is not None and io_tests(path).get((None, c["name"]), False))
            io_count += io
            by_file[path.relative_to(REPO).as_posix() if path else r["path"]].append(dict(c, io=io))
        status = Counter(c["status"] for c in r["cases"])
        total.update(dict(status, tests=len(r["cases"]), io=io_count, subtests=r["subtests"]))
        lines.append(f"| {r['name']} | {r['what']} | {len(r['cases'])} | {status['passed']} | {status['failed']} | "
                     f"{status['skipped']} | {io_count} | {r['subtests']} | {sum(c['time'] for c in r['cases']):.1f} s |")
        for f, cases in sorted(by_file.items()):
            appendix += [f"### {f}", "", f"{len(cases)} tests, {sum(c['io'] for c in cases)} of them I/O.", ""]
            appendix += [f"- {c['name'].removeprefix('test_').replace('_', ' ')}" + (" (I/O)" if c["io"] else "") +
                         ("" if c["status"] == "passed" else f" — **{c['status']}**") for c in cases]
            appendix.append("")
    lines.append(f"| **all** | | **{total['tests']}** | **{total['passed']}** | **{total['failed']}** | "
                 f"**{total['skipped']}** | **{total['io']}** | **{total['subtests']}** | |")
    measured = {f: (d["summary"]["num_statements"], d["summary"]["covered_lines"]) for f, d in cov["files"].items()}
    parts = defaultdict(lambda: [0, 0, 0])
    tracked = subprocess.run(["git", "ls-files", "*.py"], cwd=REPO, capture_output=True, text=True).stdout.split()
    for f in tracked:
        part = next((name for name, prefix in PARTS if f.startswith(prefix)), None)
        if part is None or "/tests/" in f or Path(f).name.startswith("test_") or f == "evaluation/unit_tests/unit_tests.py":
            continue
        if f not in measured:  # never imported by a test: every statement counts as not covered
            parser = PythonParser(filename=str(REPO / f))
            parser.parse_source()
            measured[f] = (len(parser.statements), 0)
        parts[part][0] += measured[f][0]
        parts[part][1] += measured[f][1]
        parts[part][2] += 1
    lines += ["", "## Coverage", "",
              "Statements run by the tests, per part of the code; files that no test imports count as not covered.", "",
              "| part of the code | files | statements | covered | coverage |", "| --- | ---: | ---: | ---: | ---: |"]
    for name in dict.fromkeys(name for name, _ in PARTS):
        if name in parts:
            n, c, files = parts[name]
            lines.append(f"| {name} | {files} | {n} | {c} | {c / n:.0%} |" if n else f"| {name} | {files} | 0 | 0 | – |")
    n, c = sum(v[0] for v in parts.values()), sum(v[1] for v in parts.values())
    lines += [f"| **all** | {sum(v[2] for v in parts.values())} | {n} | {c} | {c / n:.0%} |", "",
              "## The tests", ""] + appendix
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{total['tests']} tests: {total['passed']} passed, {total['failed']} failed, {total['skipped']} skipped; "
          f"{total['io']} I/O; coverage {c / n:.0%} -> {OUT}")


if __name__ == "__main__":
    main()
