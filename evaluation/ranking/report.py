"""Reports of the evaluation from the saved runs and grades: results/ranking_report.md and results/vsm_report.md.

    python evaluation/ranking/report.py
"""
from collections import defaultdict

import numpy as np

import run
from judge import load_grades
from metrics import K, RELEVANT, bootstrap, metrics
import benchmark_queries
import vertex

RESULTS = run.HERE / "results"
NAMES = ("random", "combined", "hybrid", "hybrid_jev_vision")
TERMS = (("concept", "an occasion, style or season"), ("detail", "a detail"), ("colour", "a colour shade"),
         ("negation", "a negation"))
STAGES = ("parsing_ms", "query_embedding_ms", "filtering_ms", "bank_ms", "rerank_ms", "ranking_ms", "total_ms")
METHODS = dict(vsm_text="vector search, description", vsm="vector search, description and image",
               hybrid="our search, filters + first stage", hybrid_jev_vision="our search, filters + both stages")


def interval(values, sign=""):
    if not len(values):
        return "-"
    mean, lo, hi = bootstrap(values)
    return f"{mean:{sign}.3f} [{lo:{sign}.3f}, {hi:{sign}.3f}]"


def table(runs, grades, ids, names, base_name):
    """Markdown rows: the metrics of each ranking and its nDCG difference from the base ranking, paired by query."""
    lines = ["| ranking | queries | nDCG@10 | vs " + base_name + " | MRR | P@1 | P@10 | errors@10 |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    scored = {n: {i: metrics(runs[n][i]["top"], grades.get(i, {})) for i in ids if i in runs.get(n, {})} for n in names}
    base = {i: m["ndcg"] for i, m in scored[base_name].items()}
    for name in names:
        m = scored[name]
        if not m:
            continue
        ndcg = [x["ndcg"] for x in m.values() if x["ndcg"] is not None]
        pairs = [x["ndcg"] - base[i] for i, x in m.items() if x["ndcg"] is not None and base.get(i) is not None]
        others = []
        for k in ("mrr", "p1", "p10", "err10"):
            v = [x[k] for x in m.values() if x[k] is not None]
            others.append(f"{np.mean(v):.3f}" if v else "-")
        lines.append(f"| {name} | {len(ndcg)} | {interval(ndcg)} | {interval(pairs, '+')} | " + " | ".join(others) + " |")
    return lines


def groups(name, hybrid, grades, languages, kinds):
    """[(label, query ids)] of the tables of one set."""
    size = {i: r["n"] for i, r in hybrid.items()}
    ids = list(hybrid)
    good = {i for i in ids if any(g >= RELEVANT for g in grades.get(i, {}).values())}
    out = [("all", ids), ("with a good product in the catalogue", [i for i in ids if i in good]),
           ("without one", [i for i in ids if i not in good]),
           ("candidates 2-9", [i for i in ids if 2 <= size[i] <= 9]),
           ("candidates 10-49", [i for i in ids if 10 <= size[i] <= 49]),
           ("candidates 50+", [i for i in ids if size[i] >= 50])]
    if name in ("catalogue", "bilingual", "bilingual_parser"):
        out += [(f"language {g}", [i for i in ids if languages[i] == g]) for g in ("en", "pl")]
    if name in ("bilingual", "bilingual_parser"):
        out += [(f"{k} queries", [i for i in ids if kinds[i] == k]) for k in ("simple", "complex")]
    out += [(f"asks for {label}", [i for i in ids if t in hybrid[i].get("terms", [])]) for t, label in TERMS]
    return out + [("nothing hybrid adds to the whole query", [i for i in ids if not hybrid[i].get("terms")])]


def parser_lines(runs, grades):
    """What the mistakes of the parser cost, against the reviewed parses of the same queries."""
    parsed, reviewed, parses = runs["benchmark_parser", "test"], runs["benchmark", "test"], run.parses()
    gold = {r["id"]: r["category"] for r in benchmark_queries.ROWS}
    size = {i: r["n"] for i, r in parsed["hybrid"].items()}
    ndcg = [[metrics(by["hybrid_jev_vision"][i]["top"], grades.get(i, {}))["ndcg"] for by in (parsed, reviewed)]
            for i in size]
    pairs = [a - b for a, b in ndcg if a is not None]
    return ["### parser against the reviewed parses", "",
            f"- category as reviewed: {sum(parses[i].get('category') == gold[i] for i in size)} of {len(size)}",
            f"- no candidates after the parser's filters: {sum(n == 0 for n in size.values())}; "
            f"1-9 candidates: {sum(0 < n < 10 for n in size.values())}",
            f"- nDCG@10 of hybrid_jev_vision, parser minus reviewed parses: {interval(pairs, '+')} over "
            f"{len(pairs)} queries", ""]


def bilingual_note(name):
    """What the bilingual sets are."""
    if name == "bilingual_parser":
        return ["The queries of the bilingual set, with the parses of the parser saved by its evaluation "
                "(`evaluation/query_parsing/results/benchmark_all.json`).", ""]
    pairs = sum(len(run.read_csv(run.BILINGUAL / f"en_{kind}.csv")) for kind in ("simple", "complex"))
    return [f"The queries of the parser evaluation (`evaluation/query_parsing/benchmark/datasets`): {pairs} pairs of the "
            "same query in English and in Polish, simple and complex, with reviewed parses. "
            f"{len(run.bilingual_rows()) // 2} pairs are kept; a pair is left out when its English query is a dev query "
            "of the benchmark, on which the ranking was tuned, or outside the catalogue. The products of both languages "
            "are graded against the English query.", ""]


def bilingual_lines(runs, grades):
    """The Polish version of a query against the English one: the difference of their nDCG@10, paired by query."""
    pairs, kind = defaultdict(dict), {}
    for r in run.bilingual_rows():
        pairs[r["judge_id"]][r["language"]], kind[r["judge_id"]] = r["id"], r["kind"]
    lines = ["### Polish against English", "",
             f"nDCG@{K} of the Polish query minus that of the same query in English, paired by query; the products of "
             "both are graded against the English query.", "",
             "| parses | ranking | all pairs | simple | complex |", "| --- | --- | ---: | ---: | ---: |"]
    for name, label in (("bilingual", "reviewed"), ("bilingual_parser", "parser")):
        by = runs.get((name, "test"), {})
        for ranking in [n for n in NAMES if n in by]:
            ndcg = {i: metrics(r["top"], grades.get(i, {}))["ndcg"] for i, r in by[ranking].items()}
            d = {j: ndcg[p["pl"]] - ndcg[p["en"]] for j, p in pairs.items()
                 if ndcg.get(p["pl"]) is not None and ndcg.get(p["en"]) is not None}
            cells = [interval([v for j, v in d.items() if k in (None, kind[j])], "+") for k in (None, "simple", "complex")]
            lines.append(f"| {label} | {ranking} | " + " | ".join(cells) + " |")
    return lines + [""]


def ranking_report(runs, grades):
    lines = ["# Evaluation of the ranking", "",
             f"Means over queries with 95% bootstrap intervals. nDCG@{K}, MRR and P@1 over the grades 0-3 of the "
             f"judge, Gemini 3.5 Flash Lite, with a grade of at least {RELEVANT} as relevant; a query whose "
             "graded products are all 0 has no nDCG, one without a relevant product no MRR or P@1. "
             f"P@{K}: share of the shown products with a grade of at least {RELEVANT}; errors@{K}: share with grade 0. "
             "The ideal order of nDCG is that of the graded products that pass the filters, because the rankings only "
             "order those.", ""]
    languages = {r["id"]: r["language"] for r in run.catalogue_rows() + run.bilingual_rows()}
    kinds = {r["id"]: r["kind"] for r in run.bilingual_rows()}
    for (name, split), by in runs.items():
        empty = sum(r["n"] == 0 for r in by["hybrid"].values())
        lines += [f"## {name}, {split}", ""] + (bilingual_note(name) if name.startswith("bilingual") else []) + [
            f"{empty} of {len(by['hybrid'])} queries have no product after the filters.", ""]
        names = [n for n in NAMES if n in by]
        for label, ids in groups(name, by["hybrid"], grades, languages, kinds):
            lines += [f"### {label} ({len(ids)} queries)", ""]
            if ids:
                lines += table(by, grades, ids, names, "combined" if "combined" in by else "hybrid") + [""]
        if name == "benchmark_parser":
            lines += parser_lines(runs, grades)
        if name == "bilingual_parser":
            lines += bilingual_lines(runs, grades)
    jev = [r["rerank"]["cost_usd"] for by in runs.values() for r in by["hybrid_jev_vision"].values()
           if r.get("rerank", {}).get("cost_usd")]
    parser = [r["cost_usd"] for r in run.parses().values() if r.get("cost_usd")]
    lines += ["## Cost per query", "", f"- Jev: ${np.mean(jev):.5f} over {len(jev)} calls",
              f"- parser: ${np.mean(parser):.5f} over {len(parser)} queries", ""]
    timed = [r["timings"] for r in vertex.read_log(run.LATENCY)]
    lines += [f"## Time per query ({len(timed)} catalogue queries one at a time, hybrid_jev_vision)", "",
              "| stage | p50 ms | p95 ms |", "| --- | ---: | ---: |"]
    for stage in STAGES:
        v = [t[stage] for t in timed if stage in t]
        lines.append(f"| {stage.removesuffix('_ms')} | {np.percentile(v, 50):.0f} | {np.percentile(v, 95):.0f} |")
    return lines + [""]


def vsm_report(runs, grades):
    def shown(by, ids, test):
        """Mean over the queries with a result of the share of their shown products whose grade passes the test."""
        return np.mean([np.mean([test(grades[i].get(p, 0)) for p in by[i]["top"]]) for i in ids if by[i]["top"]])

    lines = ["# Search as a program against vector search alone", "",
             "Test queries read by the real parser. The vector search orders the whole catalogue without the parser; our "
             "search orders the products that pass the parser's filters, so the methods return result sets of "
             "different sizes. The main measures are therefore about the shown products: the share of them graded "
             "relevant (2 or 3), excellent (3) and wrong (0), averaged over the queries with a result; P@1, with an "
             f"empty result counted as a miss; and the queries with an empty result. nDCG@{K} assumes ten results, so "
             "it is given only for the queries whose filters leave at least ten candidates, with the ideal order of "
             "every graded product of the query.", ""]
    for name in ("benchmark_parser", "catalogue"):
        by = runs[name, "test"]
        ids = [i for i in sorted(by["hybrid"]) if all(i in by[n] and "error" not in by[n][i] for n in METHODS)]
        relevant = [i for i in ids if any(g >= RELEVANT for g in grades[i].values())]
        none = [i for i in ids if i not in relevant]
        full = [i for i in relevant if by["hybrid"][i]["n"] >= K]
        ndcg = {n: np.array([metrics(by[n][i]["top"], grades[i])["ndcg"] for i in full]) for n in METHODS}
        lines += [f"## {name}", "",
                  f"{len(relevant)} queries with a relevant product in the catalogue, {len(full)} of them with at least "
                  f"ten candidates after the filters; {len(none)} queries with none.", "",
                  "| method | relevant shown | excellent shown | wrong shown | P@1 | empty results | "
                  "nDCG@10, 10+ candidates | vs our search |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for n, label in METHODS.items():
            p1 = np.mean([bool(by[n][i]["top"]) and grades[i].get(by[n][i]["top"][0], 0) >= RELEVANT for i in relevant])
            lines.append(f"| {label} | {shown(by[n], relevant, lambda g: g >= RELEVANT):.1%} | "
                         f"{shown(by[n], relevant, lambda g: g == 3):.1%} | "
                         f"{shown(by[n], relevant, lambda g: g == 0):.1%} | {p1:.1%} | "
                         f"{sum(not by[n][i]['top'] for i in relevant)} | {interval(ndcg[n])} | "
                         + (interval(ndcg[n] - ndcg["hybrid_jev_vision"], "+") if n != "hybrid_jev_vision" else "") + " |")
        lines += ["", f"Queries with no relevant product in the catalogue ({len(none)}):", "",
                  "| method | wrong shown | empty results |", "| --- | ---: | ---: |"]
        lines += [f"| {label} | {shown(by[n], none, lambda g: g == 0):.1%} | {sum(not by[n][i]['top'] for i in none)} |"
                  for n, label in METHODS.items()] + [""]
    return lines


def main():
    runs = defaultdict(lambda: defaultdict(dict))  # (set, split) -> ranking -> query id -> run
    for r in run.latest_runs().values():
        runs[r["set"], r["split"]][r["ranking"]][r["id"]] = r
    grades, pool = load_grades(), run.load_pool()
    filtered = {i: {p: g for p, g in by.items() if p in pool.get(i, ())} for i, by in grades.items()}
    for r in run.bilingual_rows():  # both languages of a pair share its grades
        filtered[r["id"]] = filtered.get(r["judge_id"], {})
    order = [(name, split) for name, split in (("benchmark", "dev"), ("benchmark", "test"), ("catalogue", "test"),
                                               ("benchmark_parser", "test"), ("bilingual", "test"),
                                               ("bilingual_parser", "test")) if (name, split) in runs]
    RESULTS.mkdir(exist_ok=True)
    for path, lines in (("ranking_report.md", ranking_report({k: runs[k] for k in order}, filtered)),
                        ("vsm_report.md", vsm_report(runs, grades))):
        (RESULTS / path).write_text("\n".join(lines), encoding="utf-8")
        print(f"-> {RESULTS / path}")


if __name__ == "__main__":
    main()
