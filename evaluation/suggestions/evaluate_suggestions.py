"""
Evaluation of the suggestions of the search bar on the test set of AmazonQAC: searches of Amazon US shoppers of 1-14
October 2023, later than the September searches the shopper queries come from; each row holds the prefix the shopper
had typed when suggestions were shown and the search the shopper ended with.

    python experiments/suggestions/evaluate_suggestions.py          # data/report.md

The rows kept are those whose search names one of the 22 categories and passes the filters of offline/amazonqac.py
(sizes cut; no fit groups, children or other products); among them, the answerable ones use only words the search
knows. They are split in halves by query id: dev for choosing settings, test to report. Ways to suggest:
- catalog: the suggestions built from the catalog, as before the shopper queries (suggest.Suggester without them);
- shopper queries: the most searched shopper queries that start with the prefix (shopper_queries.py), with no typo
  correction;
- both: the search bar as it runs: shopper queries first, then the catalog, the suggestions of a typo corrected first.
A suggestion is right when it is the shopper's search, plural endings and stop words aside (merge_key; the order
of the words counts).
Metrics over the first LIMIT suggestions: success (the right one among them), MRR, and the share of prefixes with any
suggestion; by whether the search is one of the shopper queries (seen), and whether the prefix is not the start of the
search (a typo or a change of mind).
"""
import hashlib
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(REPO / "search_ui"), str(REPO / "search_ui/core"), str(REPO / "search_ui/offline"),
                str(REPO / "ranking"), str(REPO / "experiments/ranking"), str(REPO / "evaluation/ranking")]
import amazonqac  # noqa: E402
import shopper_queries  # noqa: E402
import suggest  # noqa: E402

DATA = HERE / "data"
TEST = DATA / "amazonqac_test.parquet"
REPORT = HERE / "results" / "report.md"
LIMIT = suggest.LIMIT


def test_rows():
    if not TEST.exists():
        from huggingface_hub import HfFileSystem
        fs = HfFileSystem()
        path = next(p for p in fs.ls(f"{amazonqac.REPO_ID}/test", detail=False) if p.endswith(".parquet"))
        DATA.mkdir(exist_ok=True)
        TEST.write_bytes(fs.cat_file(path))
    d = pd.read_parquet(TEST, columns=["query_id", "prefix", "final_search_term"])
    known = amazonqac.known_words()
    rows = []
    for qid, prefix, term in zip(d["query_id"], d["prefix"], d["final_search_term"]):
        query, why = amazonqac.clean(term)
        if why:
            continue
        rows.append(dict(id=int(qid), prefix=str(prefix), query=query, answerable=amazonqac.clean(term, known)[1] is None,
                         split="dev" if int(hashlib.sha256(str(qid).encode()).hexdigest(), 16) % 2 == 0 else "test"))
    return pd.DataFrame(rows), len(d)


def key(text):
    return shopper_queries.merge_key(suggest.words(text), suggest.STOPWORDS)


def main():
    import final  # experiments/ranking: the search engine of the page, query embeddings from a disk cache
    rows, total = test_rows()
    engine = final.build_engine()
    both = suggest.Suggester.from_engine(engine)
    catalog = suggest.Suggester.from_engine(engine, with_shopper=False)
    pool = {key(q) for q in both.shopper.text}
    ways = {"catalog": lambda p: catalog(p), "shopper queries": lambda p: both.real(p, LIMIT), "both": lambda p: both(p)}
    rows["seen"] = [key(q) in pool for q in rows["query"]]
    typed = [" ".join(suggest.words(p)) for p in rows["prefix"]]
    rows["changed"] = [not q.startswith(t) for q, t in zip(rows["query"], typed)]
    times = {}
    for name, way in ways.items():
        ranks, ms, shown = [], [], []
        for prefix, query in zip(rows["prefix"], rows["query"]):
            start = time.perf_counter()
            out = way(prefix)[:LIMIT]
            ms.append((time.perf_counter() - start) * 1000)
            keys = [key(x["text"]) for x in out]
            ranks.append(keys.index(key(query)) + 1 if key(query) in keys else 0)
            shown.append(bool(out))
        rows[f"{name} rank"], rows[f"{name} shown"] = ranks, shown
        times[name] = ms
        print(f"{name}: done", flush=True)
    lines = ["# Suggestions of the search bar on the AmazonQAC test set", "",
             f"{len(rows)} of {total} test searches name one of the 22 categories and pass the filters "
             f"({rows['answerable'].sum()} use only words the search knows); halves by query id: dev "
             f"{(rows['split'] == 'dev').sum()}, test {(rows['split'] == 'test').sum()}. A suggestion is right when it "
             f"is the shopper's search, plural endings and stop words aside; first {LIMIT} suggestions.", ""]
    groups = [("all", lambda r: r), ("answerable", lambda r: r[r["answerable"]]),
              ("search among the shopper queries", lambda r: r[r["seen"]]),
              ("search not among them", lambda r: r[~r["seen"]]),
              ("prefix is not the start of the search", lambda r: r[r["changed"]])]
    for split in ("test", "dev"):
        lines += [f"## {split}", "", "| rows | n | " + " | ".join(f"{w}: success / MRR / any" for w in ways) + " |",
                  "| --- | ---: | " + " | ".join("---:" for _ in ways) + " |"]
        part = rows[rows["split"] == split]
        for label, pick in groups:
            g = pick(part)
            cells = []
            for w in ways:
                r = g[f"{w} rank"].to_numpy()
                cells.append(f"{np.mean(r > 0):.1%} / {np.mean(np.where(r > 0, 1 / np.maximum(r, 1), 0)):.3f} / "
                             f"{g[f'{w} shown'].mean():.0%}" if len(g) else "–")
            lines.append(f"| {label} | {len(g)} | " + " | ".join(cells) + " |")
        lines.append("")
    lines += ["## Time per prefix", "", "| way | p50 ms | p99 ms |", "| --- | ---: | ---: |"]
    lines += [f"| {w} | {np.percentile(t, 50):.1f} | {np.percentile(t, 99):.1f} |" for w, t in times.items()]
    misses = rows[(rows["split"] == "dev") & (rows["both rank"] == 0) & rows["answerable"]].head(25)
    lines += ["", "## Dev searches the search bar missed (answerable, first 25)", "",
              "| prefix | search |", "| --- | --- |"] + [f"| {p} | {q} |" for p, q in zip(misses["prefix"], misses["query"])]
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
