"""Order of colour shades: which of two products is closer to the asked shade?

    python evaluation/ranking/shade_judge.py run --execute   # after run.py judge
    python evaluation/ranking/shade_judge.py report          # results/shade_report.md

Only products with the same relevance grade are compared, each pair in both orders of the photos; a pair is decided when
both orders agree.
"""
import argparse
from collections import Counter
import hashlib
from itertools import combinations
import json

import numpy as np
from scipy.stats import binomtest

import run
from judge import load_grades
from metrics import K, RELEVANT
import report as tables
from second_judge import MODEL, MODEL_NAME, RANKINGS, ask, photo, queries, request
import vertex

JUDGMENTS = run.DATA / "shade_judgments.jsonl"
REPORT = tables.RESULTS / "shade_report.md"
USD_PER_CALL = 0.000105  # two 384 px photos and the prompt, about 850 tokens, and 40 output tokens
P = 0.9  # weight of the depth in compatibility
PROMPT = ('A shopper searched a fashion store for: "{query}"\n\n'
          "Photo A and photo B show two products. Look only at the colour of the garment being sold: ignore the "
          "model, other clothing, the background, the shape, the style and every other part of the query. First name "
          "the colour of the garment in each photo as precisely as you can, then decide which is closer to the colour "
          "the shopper asked for: A, B, or same (if both match it equally well or you cannot tell them apart). The "
          "order of the photos means nothing.")
SCHEMA = {"type": "object", "properties": {"colour_a": {"type": "string"}, "colour_b": {"type": "string"},
                                           "closer": {"type": "string", "enum": ["A", "B", "same"]}},
          "required": ["colour_a", "colour_b", "closer"], "additionalProperties": False}


def version():
    return hashlib.sha256((MODEL + PROMPT + json.dumps(SCHEMA, sort_keys=True)).encode()).hexdigest()[:12]


def judged():
    """{(query id, product shown as A, product shown as B): "a", "b" or "same"} of the current prompt."""
    return {(r["id"], r["a"], r["b"]): r["answer"] for r in vertex.read_log(JUDGMENTS)
            if "answer" in r and r["prompt_version"] == version()}


def pairs(q, grades):
    """The pairs of shown relevant products with the same grade."""
    g = grades[q["id"]]
    shown = sorted({p for top in q["tops"].values() for p in top if g.get(p, 0) >= RELEVANT}, key=int)
    return [(a, b) for a, b in combinations(shown, 2) if g[a] == g[b]]


def body(task, products):
    content = [{"type": "text", "text": PROMPT.format(query=task["query"])},
               {"type": "text", "text": "Photo A:"}, photo(products[task["a"]]),
               {"type": "text", "text": "Photo B:"}, photo(products[task["b"]])]
    return request(content, "colour", SCHEMA["properties"], max_tokens=100, temperature=0)


def judge(execute, budget_usd, workers):
    grades, done, products = load_grades(), judged(), {p["product_id"]: p for p in run.common.load_index()[0]}
    tasks = [dict(id=q["id"], query=q["query"], a=a, b=b) for q in queries("colour") for x, y in pairs(q, grades)
             for a, b in ((x, y), (y, x)) if (q["id"], a, b) not in done]
    ask(tasks, lambda t: body(t, products), lambda t: version(),
        lambda t, answer: dict(answer=answer["closer"].lower(), colours=[answer["colour_a"], answer["colour_b"]]),
        JUDGMENTS, USD_PER_CALL, execute, budget_usd, workers)


def verdicts(q, grades, done):
    """{(a, b): 1 when the judge chose a in both orders of the photos, 0 when b, 0.5 for a tie}"""
    value = {"a": 1.0, "b": 0.0, "same": 0.5}
    out = {}
    for a, b in pairs(q, grades):
        first, second = value[done[q["id"], a, b]], 1 - value[done[q["id"], b, a]]
        out[a, b] = first if first == second else 0.5
    return out


def concordance(top, verdict):
    """Share of the decided pairs inside a top 10 with the closer shade higher, or None, and their number."""
    position = {p: i for i, p in enumerate(top)}
    decided = [(a, b) if v == 1 else (b, a) for (a, b), v in verdict.items()
               if v != 0.5 and a in position and b in position]
    return np.mean([position[w] < position[l] for w, l in decided]) if decided else None, len(decided)


def rbo(ranking, ideal):
    return (1 - P) * sum(P ** (d - 1) * len(set(ranking[:d]) & set(ideal[:d])) / d for d in range(1, K + 1))


def compatibility(top, grades, share):
    """compatibility@10 (Clarke, Vtyurina and Smucker 2021): the rank-biased overlap of a top 10 with the ideal order,
    by grade and inside a grade by the share of won comparisons, over that of the ideal with itself. Products equal in
    both keep the order of the top 10."""
    position = {p: i for i, p in enumerate(top)}
    ideal = sorted((p for p, g in grades.items() if g > 0), key=lambda p: (
        -grades[p], bool(share) and p not in share, -share.get(p, 0), position.get(p, float("inf")), int(p)))
    return rbo(top, ideal) / rbo(ideal, ideal)


def won_share(verdict):
    """{product: share of its comparisons it won}, a tie as a half."""
    won = {}
    for (a, b), v in verdict.items():
        won.setdefault(a, []).append(v)
        won.setdefault(b, []).append(1 - v)
    return {p: np.mean(v) for p, v in won.items()}


def signs(d):
    """Wins, losses and ties of paired differences, with the sign test."""
    wins, losses = sum(x > 1e-9 for x in d), sum(x < -1e-9 for x in d)
    return f"{wins} / {losses} / {len(d) - wins - losses} (sign test p = {binomtest(wins, wins + losses).pvalue:.3f})"


def difference(values, name, base, ids):
    return [values[name][i] - values[base][i] for i in ids if i in values[name] and i in values[base]]


def report():
    grades, done, pool = load_grades(), judged(), run.load_pool()
    qs = [q for q in queries("colour") if pairs(q, grades)]
    verdict = {q["id"]: verdicts(q, grades, done) for q in qs}
    agree, scores, by_grade, decided = ({r: {} for r in RANKINGS} for _ in range(4))
    for q in qs:
        i, share = q["id"], won_share(verdict[q["id"]])
        g = {p: x for p, x in grades[i].items() if p in pool[i]}
        for r in RANKINGS:
            closer, decided[r][i] = concordance(q["tops"][r], verdict[i])
            if closer is not None:
                agree[r][i] = closer
            scores[r][i] = compatibility(q["tops"][r], g, share)
            by_grade[r][i] = compatibility(q["tops"][r], g, {})
    every = [v for by in verdict.values() for v in by.values()]
    answers = Counter(done[q["id"], a, b] for q in qs for x, y in verdict[q["id"]] for a, b in ((x, y), (y, x)))
    chosen = sum(v != 0.5 for v in every)
    lines = ["# Order of colour shades", "",
             f"Judge {MODEL_NAME}: two photos and the query, never the ranking. {len(qs)} test queries that ask for a "
             "shade, with every pair of their shown relevant products of the same grade, in both orders of the photos. Means "
             "with 95% bootstrap intervals over queries; differences paired by query.", "",
             f"- pairs: {len(every)}; the same product chosen in both orders: {chosen} ({chosen / len(every):.0%}), the "
             "others are ties",
             f"- answers over both orders: A {answers['a']}, B {answers['b']}, same {answers['same']}", "",
             "## Closer shade higher", "",
             "Of the decided pairs inside a ranking's top 10, the share with the closer shade higher; over the queries "
             "whose top 10 holds such a pair.", "",
             "| ranking | queries | pairs | closer shade higher | vs combined | wins / losses / ties vs combined |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in RANKINGS:
        d = difference(agree, r, "combined", agree[r])
        lines.append(f"| {r} | {len(agree[r])} | {sum(decided[r].values())} | {tables.interval(list(agree[r].values()))} | "
                     + (" |  |" if r == "combined" else f"{tables.interval(d, '+')} | {signs(d)} |"))
    lines += ["", "## compatibility@10", "",
              "Overlap of the top 10 with the ideal order: by grade, and inside a grade by the judge's order of shades. "
              "'By grade only' leaves the shades out and behaves like nDCG.", ""]
    for name in ("all", "benchmark", "catalogue"):
        ids = [q["id"] for q in qs if name in ("all", q["set"])]
        lines += [f"### {name} ({len(ids)} queries)", "",
                  "| ranking | compatibility@10 | by grade only | vs combined | vs hybrid | "
                  "wins / losses / ties vs combined |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
        for r in RANKINGS:
            cells = ["" if r == base else tables.interval(difference(scores, r, base, ids), "+")
                     for base in ("combined", "hybrid")]
            lines.append(f"| {r} | {tables.interval([scores[r][i] for i in ids])} | "
                         f"{np.mean([by_grade[r][i] for i in ids]):.3f} | {cells[0]} | {cells[1]} | "
                         + ("" if r == "combined" else signs(difference(scores, r, "combined", ids))) + " |")
        lines.append("")
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print(f"-> {REPORT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["run", "report"])
    ap.add_argument("--execute", action="store_true", help="make the paid calls")
    ap.add_argument("--budget-usd", type=float, default=1.0, help="at most this much on top of earlier runs")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    report() if a.step == "report" else judge(a.execute, a.budget_usd, a.workers)
