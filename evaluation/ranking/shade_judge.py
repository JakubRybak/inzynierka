"""
Whether the rankings put the closer shade first: a blind pairwise judge of colour for the queries that ask for a shade,
turned into compatibility@10 (Clarke, Vtyurina and Smucker 2021), which sees the order inside a grade that nDCG cannot.

    python experiments/ranking/shade_judge.py --split dev --limit 8 --pairs 15   # plan and cost estimate, no API calls
    python experiments/ranking/shade_judge.py --split dev --limit 8 --pairs 15 --execute  # paid calls (OpenRouter)
    python experiments/ranking/shade_judge.py report                           # data/shade_report.md
    python experiments/ranking/shade_judge.py check                            # data/shade_check.html for a person

Queries: those whose phrases go to the colour term of hybrid (final.py terms), in the benchmark and catalogue sets.
Pool of a query: the products with a grade of at least 2 (judge.py) in the top 10 of combined, hybrid or
hybrid_jev_vision. Every pair of pooled products with the same grade is shown to a model outside the Gemini family
(which extracted the colours the ranking uses) as two photos and the query, in both orders, and the model answers A, B
or same after naming the two colours (on the dev pilot, a bare one-word answer chose A 115 times against 44 for B);
it sees no product text, no extracted colour and no ranking. A pair counts as a win only when both orders agree,
otherwise as a tie. Every call is appended to data/shade_judgments.jsonl with its cost; a rerun asks only what
is missing for the current prompt version.

compatibility@10 = RBO@10(ranking, ideal) / RBO@10(ideal, ideal),
RBO@10 = (1 - p) sum_{d <= 10} p^(d-1) |overlap@d| / d.
The ideal orders the judged products of the query with a grade above 0 by grade, inside a grade by their share of won
comparisons, the remaining ties by the ranking itself (so that it is the ideal closest to the ranking); products that
no compared ranking showed come after the compared ones of their grade. Without the comparisons the same measure
orders only by grade and behaves like nDCG; the difference between the two is what the order of shades adds. The
report also gives the direct answer: of the decided pairs inside each ranking's top 10, the share it orders as the
judge did.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
from itertools import combinations
import json
from pathlib import Path
import random
import sys
import threading

import numpy as np
import requests
from scipy.stats import binomtest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments" / "ranking"))

import evaluate as ev
import jev_reranker

ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "anthropic/claude-haiku-5.5"
USD_PER_INPUT, USD_PER_OUTPUT = 0.1 / 1e6, 0.5 / 1e6  # list price of MODEL on OpenRouter, for the estimate
TOKENS_PER_CALL = 850  # two 384 px photos and the prompt, measured on the dev pilot
RANKINGS = ("combined", "hybrid", "hybrid_jev_vision")
SETS = ("benchmark", "catalogue")
P, P_SENSITIVITY = 0.9, 0.8
PROMPT = ('A shopper searched a fashion store for: "{query}"\n\n'
          "Photo A and photo B show two products. Look only at the colour of the garment being sold: ignore the "
          "model, other clothing, the background, the shape, the style and every other part of the query. First name "
          "the colour of the garment in each photo as precisely as you can, then decide which is closer to the colour "
          "the shopper asked for: A, B, or same (if both match it equally well or you cannot tell them apart). The "
          "order of the photos means nothing.")
SCHEMA = {"type": "object", "properties": {"colour_a": {"type": "string"}, "colour_b": {"type": "string"},
                                           "closer": {"type": "string", "enum": ["A", "B", "same"]}},
          "required": ["colour_a", "colour_b", "closer"], "additionalProperties": False}
OUTPUT_TOKENS = 40  # the two colour names and the verdict (36 on the dev pilot)
OUT = ev.DATA / "shade_judgments.jsonl"
REPORT = Path(__file__).resolve().parent / "results" / "shade_report.md"
CHECK_PAGE, CHECK_PAIRS = ev.DATA / "shade_check.html", ev.DATA / "shade_check_pairs.json"
CHECK_GRADES = "shade_check_grades.json"
CHECK_DECIDED, CHECK_TIED, CHECK_PER_QUERY = 60, 40, 4  # pairs the judge decided, pairs it left tied, cap a query
lock = threading.Lock()


def version():
    return hashlib.sha256((MODEL + PROMPT + json.dumps(SCHEMA, sort_keys=True)).encode()).hexdigest()[:12]


def read(path):
    return [json.loads(line) for line in path.open(encoding="utf-8")] if path.exists() else []


def tops():
    """(set, split, query id) -> ranking -> its top 10."""
    out = defaultdict(dict)
    for r in read(ev.DATA / "final_runs.jsonl"):
        if "error" not in r and r["ranking"] in RANKINGS:
            out[r["set"], r["split"], r["id"]][r["ranking"]] = r["top"][:ev.K]
    return out


def shade_queries(split):
    """The queries of a split that ask for a shade and have a top 10 from every compared ranking, with their tops."""
    runs, query = tops(), {r["id"]: r["query"] for r in read(ev.DATA / "final_pool.jsonl")}
    rows = [r for r in read(ev.DATA / "final_terms.jsonl") if r["set"] in SETS and "colour" in r["terms"]
            and (split == "all" or r["split"] == split)]
    return [dict(set=r["set"], split=r["split"], id=r["id"], query=query[r["id"]],
                 tops=runs[r["set"], r["split"], r["id"]])
            for r in rows if set(RANKINGS) <= set(runs.get((r["set"], r["split"], r["id"]), {}))]


def pairs(q, grades):
    """The same-grade pairs of the query's pool, each product pair once in a fixed order."""
    g = grades.get(q["id"], {})
    pool = sorted({p for top in q["tops"].values() for p in top if g.get(p, 0) >= ev.RELEVANT}, key=int)
    return [(a, b) for a, b in combinations(pool, 2) if g[a] == g[b]]


def asked():
    """(query id, product shown as A, product shown as B) -> answer, for the current prompt version."""
    v = version()
    return {(r["id"], r["a"], r["b"]): r["answer"] for r in read(OUT) if r.get("prompt_version") == v and "answer" in r}


def tasks(split, limit, per_query):
    grades, done = ev.load_grades(), asked()
    qs = [q for q in shade_queries(split) if pairs(q, grades)]
    random.Random(0).shuffle(qs)
    qs = qs[:limit] if limit else qs

    def some(q):
        found = pairs(q, grades)
        return random.Random(q["id"]).sample(found, min(per_query, len(found))) if per_query else found

    todo = [dict(id=q["id"], query=q["query"], a=a, b=b) for q in qs for x, y in some(q)
            for a, b in ((x, y), (y, x)) if (q["id"], a, b) not in done]
    return qs, todo


def photo(pid):
    path = jev_reranker.PHOTO_CACHE / f"{pid}.jpg"
    return jev_reranker.photo_part(path.read_bytes()) if path.exists() else None


def body(task):
    content = [{"type": "text", "text": PROMPT.format(query=task["query"])},
               {"type": "text", "text": "Photo A:"}, photo(task["a"]),
               {"type": "text", "text": "Photo B:"}, photo(task["b"])]
    return {"model": MODEL, "messages": [{"role": "user", "content": content}], "max_tokens": 100, "temperature": 0,
            "reasoning": {"enabled": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "colour", "strict": True,
                                                                       "schema": SCHEMA}}}


def answer(text):
    """The verdict a, b or same and the two colours the judge named."""
    out = json.loads(text)
    if out.get("closer") not in ("A", "B", "same"):
        raise ValueError(f"unexpected answer {text[:80]!r}")
    return out["closer"].lower(), [out.get("colour_a"), out.get("colour_b")]


def run(split, limit, per_query, execute, budget, workers):
    qs, todo = tasks(split, limit, per_query)
    spent = sum(r.get("cost_usd") or 0 for r in read(OUT))
    estimate = len(todo) * (TOKENS_PER_CALL * USD_PER_INPUT + OUTPUT_TOKENS * USD_PER_OUTPUT)
    print(f"{len(qs)} shade queries ({Counter(q['set'] for q in qs)}), {len(todo)} calls ({len(todo) // 2} pairs in "
          f"both orders), {MODEL}, prompt version {version()}; estimate ${estimate:.2f}; spent so far ${spent:.4f}, "
          f"budget ${budget:.2f}")
    missing = {p for t in todo for p in (t["a"], t["b"]) if not (jev_reranker.PHOTO_CACHE / f"{p}.jpg").exists()}
    if missing:
        print(f"no photo for {len(missing)} products: their pairs are skipped")
        todo = [t for t in todo if t["a"] not in missing and t["b"] not in missing]
    if not (execute and todo):
        return
    if spent + estimate > budget:
        raise SystemExit("the estimate exceeds the budget")
    key, session = jev_reranker.api_key(), requests.Session()
    state = dict(spent=spent)

    def one(task):
        if state["spent"] > budget:
            return None
        row = dict(task, model=MODEL, prompt_version=version(),
                   judged_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        try:
            response = session.post(ENDPOINT, headers={"Authorization": f"Bearer {key}"}, json=body(task), timeout=60)
            if not response.ok:
                raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
            data = response.json()
            usage = data.get("usage") or {}
            row.update(usage={k: usage.get(k) for k in ("prompt_tokens", "completion_tokens")},
                       cost_usd=usage.get("cost"))
            row["answer"], row["colours"] = answer(data["choices"][0]["message"]["content"] or "")
        except Exception as e:
            row["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        with lock:
            state["spent"] += row.get("cost_usd") or 0
            with OUT.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    with ThreadPoolExecutor(workers) as pool:
        rows = [r for r in pool.map(one, todo) if r]
    errors = [r["error"] for r in rows if "error" in r]
    print(f"done {len(rows) - len(errors)}, errors {len(errors)}{': ' + errors[0] if errors else ''}; this run "
          f"${sum(r.get('cost_usd') or 0 for r in rows):.4f}, answers {Counter(r.get('answer') for r in rows)}")


def wins(q, grades, answers):
    """Each pooled product's share of won comparisons (a tie or a disagreement of the two orders counts half) and the
    verdict of every pair: 1 when the first product won, 0 when it lost, 0.5 for a tie."""
    won, played, verdicts = Counter(), Counter(), {}
    for a, b in pairs(q, grades):
        x, y = answers.get((q["id"], a, b)), answers.get((q["id"], b, a))
        if x is None or y is None:
            continue
        first = {"a": 1.0, "b": 0.0, "same": 0.5}[x]
        second = {"a": 0.0, "b": 1.0, "same": 0.5}[y]
        v = first if first == second else 0.5
        verdicts[a, b] = (v, x, y)
        won[a] += v
        won[b] += 1 - v
        played[a] += 1
        played[b] += 1
    return {p: won[p] / played[p] for p in played}, verdicts


def rbo(ranking, ideal, p):
    return (1 - p) * sum(p ** (d - 1) * len(set(ranking[:d]) & set(ideal[:d])) / d for d in range(1, ev.K + 1))


def compatibility(top, grades, share, p):
    """compatibility@10 of a top 10 against the ideal closest to it; share None orders the ideal by grade alone."""
    position = {pid: i for i, pid in enumerate(top)}
    inf = float("inf")

    def key(pid):
        s = (share or {}).get(pid)
        return (-grades[pid], 0 if share is None or s is not None else 1, -(s or 0), position.get(pid, inf), int(pid))

    ideal = sorted((pid for pid in grades if grades[pid] > 0), key=key)
    best = rbo(ideal, ideal, p)
    return rbo(top, ideal, p) / best if best else None


def concordance(top, verdicts):
    """Share of the decided pairs inside a top 10 that it orders as the judge did (the closer shade higher), and their
    number; the share is None when the top 10 holds no decided pair."""
    position = {pid: i for i, pid in enumerate(top)}
    decided = [(a, b) if v == 1 else (b, a) for (a, b), (v, _, _) in verdicts.items()
               if v != 0.5 and a in position and b in position]
    share = sum(position[w] < position[l] for w, l in decided) / len(decided) if decided else None
    return share, len(decided)


def check():
    """A page for a person to answer the judge's question blind on test pairs: CHECK_DECIDED pairs the judge decided
    and CHECK_TIED it left tied, at most CHECK_PER_QUERY of each from a query, sides drawn at random."""
    grades, answers = ev.load_grades(), asked()
    rng = random.Random(0)
    decided, tied = [], []
    for q in shade_queries("test"):
        for (a, b), (v, _, _) in wins(q, grades, answers)[1].items():
            (tied if v == 0.5 else decided).append((q, a if v == 1 else b if v == 0 else None, a, b))
    chosen = []
    for group, size in ((decided, CHECK_DECIDED), (tied, CHECK_TIED)):
        rng.shuffle(group)
        taken = Counter()
        for q, winner, a, b in group:
            if len(chosen) < size + (CHECK_DECIDED if group is tied else 0) and taken[q["id"]] < CHECK_PER_QUERY:
                taken[q["id"]] += 1
                chosen.append((q, winner) + ((a, b) if rng.random() < 0.5 else (b, a)))
    rng.shuffle(chosen)
    CHECK_PAIRS.write_text(json.dumps([dict(n=n, query_id=q["id"], query=q["query"], left=left, right=right,
                                            judge=winner) for n, (q, winner, left, right) in enumerate(chosen)],
                                      indent=1, ensure_ascii=False), encoding="utf-8")
    items = [dict(n=n, query=q["query"], left=(jev_reranker.PHOTO_CACHE / f"{left}.jpg").resolve().as_uri(),
                  right=(jev_reranker.PHOTO_CACHE / f"{right}.jpg").resolve().as_uri())
             for n, (q, _, left, right) in enumerate(chosen)]
    question = PROMPT.split("\n\n", 1)[1].split(" First name")[0] + " Which product's colour is closer to the " \
        "colour the shopper asked for?"
    CHECK_PAGE.write_text(CHECK_TEMPLATE.replace("__ITEMS__", json.dumps(items, ensure_ascii=False)).replace(
        "__QUESTION__", question.replace("Photo A and photo B show", "The two photos show")).replace(
        "__FILE__", CHECK_GRADES), encoding="utf-8")
    print(f"{len(chosen)} pairs ({sum(w is not None for _, w, _, _ in chosen)} decided by the judge) -> {CHECK_PAGE}\n"
          f"open it in a browser: {CHECK_PAGE.resolve().as_uri()}")


def person(path):
    """Report lines: the person's answers of the check page against the judge's verdicts."""
    from human_check import kappa
    pairs_ = json.loads(CHECK_PAIRS.read_text(encoding="utf-8"))
    answers = json.loads(Path(path).read_text(encoding="utf-8"))["answers"]
    side = {"left": 0, "right": 1, "same": 2}
    rows = [(x, side[answers[str(x["n"])]]) for x in pairs_ if str(x["n"]) in answers]
    judge = [0 if x["judge"] == x["left"] else 1 if x["judge"] == x["right"] else 2 for x, _ in rows]
    human = [h for _, h in rows]
    table = Counter((j == 2, "same" if h == 2 else "same product" if h == j else "other product")
                    for j, h in zip(judge, human))
    both = [(j, h) for j, h in zip(judge, human) if j != 2 and h != 2]
    agree = np.mean([j == h for j, h in zip(judge, human)])
    lines = ["## The judge against a person", "",
             f"{len(rows)} of {len(pairs_)} test pairs answered blind by a person on the page of "
             "`shade_judge.py check` (two photos, the query, the judge's question; sides drawn at random).", "",
             "| judge | pairs | person chose the judge's product | person chose a product the judge did not "
             "| person: same |", "| --- | ---: | ---: | ---: | ---: |"]
    for tie, label in ((False, "chose a product in both orders"), (True, "tie")):
        n = sum(v for (t, _), v in table.items() if t == tie)
        lines.append(f"| {label} | {n} | {'' if tie else table[tie, 'same product']} | "
                     f"{table[tie, 'other product']} | {table[tie, 'same']} |")
    lines += ["", f"- where both chose a product: the same one in {sum(j == h for j, h in both)} of {len(both)}"
              + (f" ({np.mean([j == h for j, h in both]):.0%})" if both else ""),
              f"- agreement over the three answers (left, right, same): {agree:.0%}, "
              f"Cohen's kappa {kappa(judge, human, k=3):.2f}", ""]
    return lines


def report(person_grades=None):
    grades, answers = ev.load_grades(), asked()
    qs = [q for q in shade_queries("test") if pairs(q, grades)]
    judged = [q for q in qs if all((q["id"], a, b) in answers and (q["id"], b, a) in answers
                                   for a, b in pairs(q, grades))]
    lines = ["# Order of shades: compatibility@10 from a blind pairwise colour judge", "",
             f"Judge {MODEL}, prompt version {version()}; test queries that ask for a shade, with every same-grade "
             f"pair of their pool asked in both orders: {len(judged)} of {len(qs)}. Means with 95% bootstrap "
             f"intervals over queries; differences paired by query; p = {P} (and {P_SENSITIVITY} as a check).", ""]
    verdicts = {}
    scores = defaultdict(dict)  # (ranking, p, with comparisons) -> query id -> score
    agree, decided = defaultdict(dict), Counter()  # ranking -> query id -> concordance with the judge; pairs
    for q in judged:
        share, v = wins(q, grades, answers)
        verdicts.update({(q["id"],) + k: x for k, x in v.items()})
        g = grades[q["id"]]
        for name in RANKINGS:
            c, n = concordance(q["tops"][name], v)
            decided[name] += n
            if c is not None:
                agree[name][q["id"]] = c
            for p in (P, P_SENSITIVITY):
                scores[name, p, True][q["id"]] = compatibility(q["tops"][name], g, share, p)
                scores[name, p, False][q["id"]] = compatibility(q["tops"][name], g, None, p)
    if not judged:
        REPORT.write_text("\n".join(lines + ["No judged query yet."]) + "\n", encoding="utf-8")
        print(f"-> {REPORT}")
        return
    v = list(verdicts.values())
    consistent = sum(x != y and "same" not in (x, y) for _, x, y in v)
    lines += ["## The judge", "",
              f"- pairs: {len(v)}; the same product chosen in both orders: {consistent} ({consistent / len(v):.0%}); "
              f"ties (same in both, or the orders disagree): {len(v) - consistent} ({1 - consistent / len(v):.0%})",
              f"- answers over both orders: A {sum(x == 'a' for _, x, _ in v) + sum(y == 'a' for *_, y in v)}, "
              f"B {sum(x == 'b' for _, x, _ in v) + sum(y == 'b' for *_, y in v)}, "
              f"same {sum(x == 'same' for _, x, _ in v) + sum(y == 'same' for *_, y in v)} (a share of A far from "
              "the share of B is a bias for a position)",
              f"- cost ${sum(r.get('cost_usd') or 0 for r in read(OUT) if r.get('prompt_version') == version()):.4f}",
              "",
              "## Closer shade higher", "",
              "Of the pairs inside a ranking's top 10 with the same grade and a verdict (the same product chosen in "
              "both orders), the share it orders as the judge did, the closer shade higher; mean over the queries "
              "whose top 10 holds such a pair, differences over the queries where both rankings have one.", "",
              "| ranking | queries | pairs | closer shade higher | vs combined | wins / losses / ties vs combined |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name in RANKINGS:
        a, base = agree[name], agree["combined"]
        mean, lo, hi = ev.bootstrap(list(a.values()))
        both = [i for i in a if i in base]
        d = [a[i] - base[i] for i in both]
        w, l, t = sum(x > 0 for x in d), sum(x < 0 for x in d), sum(x == 0 for x in d)
        diff = "" if name == "combined" else "{:+.3f} [{:+.3f}, {:+.3f}]".format(*ev.bootstrap(d))
        sign = "" if name == "combined" else f"{w} / {l} / {t} (sign test p = {binomtest(w, w + l).pvalue:.3f})"
        lines.append(f"| {name} | {len(a)} | {decided[name]} | {mean:.3f} [{lo:.3f}, {hi:.3f}] | {diff} | {sign} |")
    lines += ["", "## compatibility@10", "",
              "Grades first, the judge's order of shades inside a grade; 'by grade only' leaves out the comparisons "
              "and behaves like nDCG.", ""]
    for label, sel in (("all shade queries", [q["id"] for q in judged]),
                       ("benchmark", [q["id"] for q in judged if q["set"] == "benchmark"]),
                       ("catalogue", [q["id"] for q in judged if q["set"] == "catalogue"])):
        if not sel:
            continue
        lines += [f"### {label} ({len(sel)} queries)", "",
                  "| ranking | compatibility@10 | by grade only | vs combined | vs hybrid "
                  f"| wins / losses / ties vs combined | p = {P_SENSITIVITY}, vs combined |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for name in RANKINGS:
            s, base = scores[name, P, True], scores["combined", P, True]
            mean, lo, hi = ev.bootstrap([s[i] for i in sel])
            by_grade = np.mean([scores[name, P, False][i] for i in sel])
            cells = []
            for other in ("combined", "hybrid"):
                d = [s[i] - scores[other, P, True][i] for i in sel]
                cells.append("" if other == name else "{:+.3f} [{:+.3f}, {:+.3f}]".format(*ev.bootstrap(d)))
            d = [s[i] - base[i] for i in sel]
            w, l, t = sum(x > 1e-9 for x in d), sum(x < -1e-9 for x in d), sum(abs(x) <= 1e-9 for x in d)
            sign = f"{w} / {l} / {t} (sign test p = {binomtest(w, w + l).pvalue:.3f})" if name != "combined" and w + l \
                else ""
            low = [scores[name, P_SENSITIVITY, True][i] - scores["combined", P_SENSITIVITY, True][i] for i in sel]
            lines.append(f"| {name} | {mean:.3f} [{lo:.3f}, {hi:.3f}] | {by_grade:.3f} | {cells[0]} | {cells[1]} | "
                         f"{sign} | {'' if name == 'combined' else '{:+.3f}'.format(np.mean(low))} |")
        lines.append("")
    if person_grades and Path(person_grades).exists() and CHECK_PAIRS.exists():
        lines += person(person_grades)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"-> {REPORT}")


CHECK_TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Shade check</title>
<style>
body { margin:0; font:15px/1.45 -apple-system, system-ui, sans-serif; background:#fafaf9; color:#1c1917; }
main { max-width:980px; margin:0 auto; padding:18px; }
header { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-bottom:12px; }
.q { font-size:24px; font-weight:600; margin:6px 0 4px; } .ask { color:#57534e; margin-bottom:12px; }
.photos { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
.photos figure { margin:0; background:#fff; border:1px solid #e7e5e4; border-radius:10px; padding:10px; text-align:center; }
.photos img { width:100%; max-width:440px; aspect-ratio:1; object-fit:contain; background:#f5f5f4; border-radius:6px; }
.answers { display:flex; gap:10px; justify-content:center; margin-top:16px; }
.answers button { font:inherit; font-size:17px; padding:10px 22px; border:1px solid #d6d3d1; border-radius:8px; background:#fff; cursor:pointer; }
.answers button.on { border-color:#1d4ed8; background:#1d4ed8; color:#fff; }
button.nav { font:inherit; padding:6px 12px; border:1px solid #d6d3d1; border-radius:6px; background:#fff; cursor:pointer; }
.meta { color:#78716c; font-size:13px; }
</style></head><body><main>
<header><div><b>Shade check</b> <span class="meta" id="progress"></span></div>
<div><button class="nav" id="prev">back</button> <button class="nav" id="next">next</button>
<button class="nav" id="save">Save answers</button></div></header>
<p class="meta">Keys: left arrow = left photo, right arrow = right photo, down arrow = same; Backspace goes back.</p>
<div id="card"></div>
<p class="meta">Answers are kept in this browser. When done, press <b>Save answers</b>: it downloads __FILE__.</p>
</main><script>
const ITEMS = __ITEMS__, KEY = "shade-check-v1", QUESTION = "__QUESTION__";
const CHOICES = [["left", "Left"], ["same", "Same / cannot tell"], ["right", "Right"]];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let answers = JSON.parse(localStorage.getItem(KEY) || "{}"), at = ITEMS.findIndex(x => !(x.n in answers));
if (at < 0) at = 0;
function draw() {
  const x = ITEMS[at];
  document.getElementById("progress").textContent = `pair ${at + 1} of ${ITEMS.length} · answered ${Object.keys(answers).length}`;
  document.getElementById("card").innerHTML = `<p class="q">${esc(x.query)}</p><p class="ask">${esc(QUESTION)}</p>
    <div class="photos"><figure><img src="${esc(x.left)}" alt=""><figcaption>Left</figcaption></figure>
    <figure><img src="${esc(x.right)}" alt=""><figcaption>Right</figcaption></figure></div>
    <div class="answers">${CHOICES.map(([k, l]) => `<button data-k="${k}" class="${answers[x.n] === k ? "on" : ""}">${l}</button>`).join("")}</div>`;
  document.querySelectorAll(".answers button").forEach(b => b.onclick = () => answer(b.dataset.k));
}
function answer(k) {
  answers[ITEMS[at].n] = k; localStorage.setItem(KEY, JSON.stringify(answers));
  if (at < ITEMS.length - 1) at++;
  draw();
}
document.addEventListener("keydown", e => {
  if (e.key === "ArrowLeft") answer("left");
  else if (e.key === "ArrowRight") answer("right");
  else if (e.key === "ArrowDown") { e.preventDefault(); answer("same"); }
  else if (e.key === "Backspace") { at = Math.max(at - 1, 0); draw(); }
});
document.getElementById("prev").onclick = () => { at = Math.max(at - 1, 0); draw(); };
document.getElementById("next").onclick = () => { at = Math.min(at + 1, ITEMS.length - 1); draw(); };
document.getElementById("save").onclick = () => {
  const blob = new Blob([JSON.stringify({saved: new Date().toISOString(), answers}, null, 1)], {type: "application/json"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "__FILE__"; a.click();
};
draw();
</script></body></html>
"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("command", nargs="?", default="run", choices=["run", "report", "check"])
    ap.add_argument("--split", default="dev", choices=["dev", "test", "all"])
    ap.add_argument("--limit", type=int, help="at most this many queries, drawn with a fixed seed")
    ap.add_argument("--pairs", type=int, help="at most this many pairs a query, drawn with a fixed seed (a pilot)")
    ap.add_argument("--execute", action="store_true", help="make the paid calls")
    ap.add_argument("--budget-usd", type=float, default=1.0, help="total for the log, earlier runs included")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--grades", default=str(Path.home() / "Downloads" / CHECK_GRADES),
                    help="report: the answers saved by the check page")
    a = ap.parse_args()
    if a.command == "run":
        run(a.split, a.limit, a.pairs, a.execute, a.budget_usd, a.workers)
    else:
        check() if a.command == "check" else report(a.grades)
