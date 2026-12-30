"""Occasions, styles and seasons, details and negations, each on its own: does every shown product meet that part of the
query?

    python evaluation/ranking/attribute_judge.py run --execute   # after run.py rank for both splits
    python evaluation/ranking/attribute_judge.py report          # results/attribute_report.md
"""
import argparse
from collections import Counter
import hashlib
import json

import numpy as np

import run
import report as tables
from second_judge import MODEL, MODEL_NAME, RANKINGS, ask, photo, queries, request
import jev_reranker
import vertex

JUDGMENTS = run.DATA / "attribute_judgments.jsonl"
REPORT = tables.RESULTS / "attribute_report.md"
USD_PER_CALL = 0.00009  # a 384 px photo, the product text and the prompt, about 700 tokens, and 40 output tokens
TITLES = dict(concept="Occasion, style or season (test queries)", detail="Detail (test queries)",
              negation="Negation (generated queries, also used to develop the ranking)")
QUESTIONS = {
    "concept": ("Judge only the occasion, style or season the shopper asks for (for example a wedding guest, the "
                "office, the beach, minimalist, streetwear, for winter). Ignore the kind of garment, the colour, the "
                "size, the brand, any detail and every other part of the query. Does this product suit that occasion, "
                "style or season? partly: it could be worn for it, but it is not a typical choice."),
    "detail": ("Judge only the details the shopper asks for: parts, trims, closures, pockets, prints, cut-outs and "
               "fabric features such as lace, ribbing or pleats. Ignore the kind of garment, the colour, the size, "
               "the occasion, the style and every other part of the query. Does this product have those details? "
               "partly: only when the query asks for more than one detail and the product has some of them; "
               "something that only resembles the asked detail is no; cannot tell: the photo and the text do not "
               "show whether it has them."),
    "negation": ("The shopper asks for the product without something. First name what the shopper does not want. "
                 "Then judge only that: has this product got it? Ignore every other part of the query. cannot tell: "
                 "the photo and the text do not show whether it has it."),
}
# not yes and no for a negation: "no" could mean that the product is wrong or that it lacks the excluded part
VERDICTS = {"concept": ["yes", "partly", "no"], "detail": ["yes", "partly", "no", "cannot tell"],
            "negation": ["has it", "does not have it", "cannot tell"]}
PROMPT = ('A shopper searched a fashion store for: "{query}"\n\n{question}\n\nFirst say in at most 15 words what '
          "the product shows of that part only, then answer {verdicts}.\n\nProduct: {text}")
SCORE = {"yes": 1.0, "partly": 0.5, "no": 0.0, "cannot tell": 0.0, "has it": 1.0, "does not have it": 0.0}


def version(module):
    blob = MODEL + PROMPT + QUESTIONS[module] + json.dumps(VERDICTS[module])
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def judged():
    """{(module, query id, product id): verdict} of the current prompts."""
    versions = {m: version(m) for m in QUESTIONS}
    return {(r["module"], r["id"], r["product"]): r["verdict"] for r in vertex.read_log(JUDGMENTS)
            if "verdict" in r and r["prompt_version"] == versions[r["module"]]}


def shown(q):
    return sorted({p for top in q["tops"].values() for p in top}, key=int)


def body(task, products):
    p, module = products[task["product"]], task["module"]
    verdicts = VERDICTS[module]
    text = PROMPT.format(query=task["query"], question=QUESTIONS[module], text=jev_reranker.product_text(p),
                         verdicts=", ".join(verdicts[:-1]) + " or " + verdicts[-1])
    fields = (["excluded"] if module == "negation" else []) + ["seen"]
    return request([{"type": "text", "text": text}, photo(p)], "verdict",
                   {k: {"type": "string"} for k in fields} | {"verdict": {"type": "string", "enum": verdicts}},
                   max_tokens=300)


def judge(execute, budget_usd, workers):
    done, products = judged(), {p["product_id"]: p for p in run.common.load_index()[0]}
    tasks = [dict(module=m, set=q["set"], id=q["id"], query=q["query"], product=p) for m in QUESTIONS
             for q in queries(m) for p in shown(q) if (m, q["id"], p) not in done]
    ask(tasks, lambda t: body(t, products), lambda t: version(t["module"]), lambda t, answer: answer, JUDGMENTS,
        USD_PER_CALL, execute, budget_usd, workers)


def table(module, qs, done):
    """Markdown rows of the mean share of the shown products with the asked or the excluded part."""
    negation = module == "negation"
    measure = "violations@10 (has what the query rules out)" if negation else "attribute precision@10"
    lines = [f"| ranking | {measure} | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    verdicts = {r: {q["id"]: [done[module, q["id"], p] for p in q["tops"][r]] for q in qs if q["tops"][r]}
                for r in RANKINGS}
    value = {r: {i: np.mean([SCORE[v] for v in vs]) for i, vs in by.items()} for r, by in verdicts.items()}
    for r in RANKINGS:
        cells = {other: [v - value[other][i] for i, v in value[r].items() if i in value[other]]
                 for other in ("combined", "hybrid") if other != r}
        wins = ""
        if r != "combined":
            d = np.array(cells["combined"]) * (-1 if negation else 1)
            wins = f"{sum(d > 1e-9)} / {sum(d < -1e-9)} / {sum(abs(d) <= 1e-9)}"
        unknown = np.mean([v == "cannot tell" for vs in verdicts[r].values() for v in vs])
        lines.append(f"| {r} | {tables.interval(list(value[r].values()))} | "
                     + " | ".join(tables.interval(cells[o], "+") if o in cells else "" for o in ("combined", "hybrid"))
                     + f" | {wins} | {unknown:.0%} |")
    return lines + [""]


def report():
    done = judged()
    lines = ["# Parts of the query, product by product", "",
             f"Judge {MODEL_NAME}, one call per query and product: it sees the query, the product's photo and text, never "
             "the ranking. Attribute precision@10: share of the shown products that have what the query asks for (yes 1, "
             "partly 0.5, no and cannot tell 0); violations@10: share that has what the query rules out. Means over "
             "queries with 95% bootstrap intervals; differences paired by query.", ""]
    for module, title in TITLES.items():
        qs = [q for q in queries(module) if all((module, q["id"], p) in done for p in shown(q))]
        verdicts = Counter(v for (m, _, _), v in done.items() if m == module)
        lines += [f"## {title}", "", "Verdicts: " + ", ".join(f"{v} {verdicts[v]}" for v in VERDICTS[module]) + ".", ""]
        sets = list(dict.fromkeys(q["set"] for q in qs))
        for name in ["all"] + (sets if len(sets) > 1 else []):
            some = [q for q in qs if name in ("all", q["set"])]
            lines += [f"### {name} ({len(some)} queries)", ""] + table(module, some, done)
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
