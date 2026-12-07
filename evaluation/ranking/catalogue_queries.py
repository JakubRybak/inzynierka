"""
A second test set: English and Polish queries written by a model that knows only the assortment of the store, not
the ranking.

    python experiments/ranking/catalogue_queries.py prompt   # catalogue_queries/prompt.md, the text to paste
    python experiments/ranking/catalogue_queries.py check    # checks catalogue_queries/queries.csv

The prompt holds a short description of the store and, for each of the 22 categories, 30 product names drawn with a
fixed seed: no descriptions, photos or ranking data. It was pasted once into a new incognito chat of Claude Opus 5.5
on claude.ai (no project, no memory) on 2026-12-04, and the CSV it returned was saved unchanged as
catalogue_queries/queries.csv. The queries are not regenerated or picked after the results are seen; check only
verifies the format. The ranking is frozen before this set is used, so all of it is test data.
"""
import argparse
import csv
from collections import Counter
from pathlib import Path
import random
import re
import sys

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "search_ui" / "core"), str(HERE.parents[1] / "ranking")]
import common  # noqa: E402

OUT = HERE / "catalogue_queries"
PROMPT = OUT / "prompt.md"
QUERIES = OUT / "queries.csv"
NAMES_PER_CATEGORY = 30
PER_LANGUAGE = {"en": 10, "pl": 10}  # queries per category
SEED = 0

INSTRUCTIONS = """Below is the assortment of an online store that sells designer clothing for women and men, in {n}
categories. For each category you see {names} product names picked at random from the store.

Write a test set for the store's search bar: for each category, {queries} search queries that shoppers could type when
they look for something of that category in this store: {en} by English-speaking shoppers, in English, and {pl} by Polish
shoppers, in Polish.

- Write each query the way people really type into a search bar.
- Each query looks for something of its category that a store like this could sell. The product names only show what
  the store sells: do not copy them or describe one of these products.
- Make the queries different from one another, short and long, as different shoppers would write them. The Polish
  queries are not translations of the English ones.

Return a CSV file named queries.csv with the columns category,language,query: one row per query, {total} rows, the
category exactly as written below and the language en or pl."""


def assortment():
    """{category: product names drawn with SEED}, the categories by size."""
    d = pd.read_parquet(common.DATA / "index.parquet", columns=["category", "name"])
    rng = random.Random(SEED)
    out = {}
    for category in d["category"].value_counts().index:
        names = sorted(set(d.loc[d["category"] == category, "name"].str.strip()))
        out[category] = sorted(rng.sample(names, min(NAMES_PER_CATEGORY, len(names))))
    return out


def prompt():
    shown = assortment()
    per_category = sum(PER_LANGUAGE.values())
    text = INSTRUCTIONS.format(n=len(shown), names=NAMES_PER_CATEGORY, queries=per_category, **PER_LANGUAGE,
                               total=per_category * len(shown))
    text = re.sub(r"(?<!\n)\n(?!- |\n)\s*", " ", text)  # one line per paragraph and per bullet
    blocks = [f"## {c}\n" + "\n".join(f"- {n}" for n in names) for c, names in shown.items()]
    OUT.mkdir(exist_ok=True)
    PROMPT.write_text(text + "\n\n" + "\n\n".join(blocks) + "\n", encoding="utf-8")
    print(f"{PROMPT}: {len(shown)} categories, {sum(map(len, shown.values()))} product names, "
          f"{len(PROMPT.read_text(encoding='utf-8'))} characters")


def check():
    categories = set(assortment())
    with QUERIES.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    problems = []
    if not rows or set(rows[0]) != {"category", "language", "query"}:
        problems.append(f"columns {list(rows[0]) if rows else []}, expected category,language,query")
    counts = Counter(r.get("category", "") for r in rows)
    problems += [f"unknown category {c!r} ({n} rows)" for c, n in counts.items() if c not in categories]
    languages = Counter(r.get("language", "") for r in rows)
    problems += [f"unknown language {g!r} ({n} rows)" for g, n in languages.items() if g not in PER_LANGUAGE]
    pairs = Counter((r.get("category", ""), r.get("language", "")) for r in rows)
    problems += [f"{c}, {g}: {pairs[c, g]} queries" for c in sorted(categories) for g, n in PER_LANGUAGE.items()
                 if pairs[c, g] != n]
    problems += [f"empty query in row {i + 2}" for i, r in enumerate(rows) if not (r.get("query") or "").strip()]
    seen = Counter(" ".join((r.get("query") or "").lower().split()) for r in rows)
    problems += [f"repeated query {q!r} ({n} times)" for q, n in seen.items() if q and n > 1]
    polish = Counter(r.get("language", "") for r in rows if set((r.get("query") or "").lower()) & set("ąćęłńóśźż"))
    print(f"{len(rows)} queries in {len(counts)} categories, by language {dict(languages)}; "
          f"with Polish letters {dict(polish)}")
    print("\n".join(problems) if problems else "format OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("command", choices=["prompt", "check"])
    {"prompt": prompt, "check": check}[ap.parse_args().command]()
