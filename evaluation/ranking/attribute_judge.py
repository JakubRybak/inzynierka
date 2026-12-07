"""
How each part of hybrid answers the part of a query it is meant for, product by product: an occasion, style or season
(concepts), a detail (details) and a negated detail (negation), judged blind by a model outside the Gemini family
(which wrote the concept scores and detail labels the ranking uses), as shade_judge.py does for colour shades.

    python experiments/ranking/attribute_judge.py negation-runs [--execute]          # rankings of the negation queries
    python experiments/ranking/attribute_judge.py run --split dev --limit 5          # plan and cost estimate, no calls
    python experiments/ranking/attribute_judge.py run --split test --execute         # paid calls (OpenRouter)
    python experiments/ranking/attribute_judge.py report                             # data/attribute_report.md
    python experiments/ranking/attribute_judge.py check [--modules ...] [--round N]  # data/attribute_check*.html

Queries: concept and detail, the benchmark and catalogue queries whose phrases go to that term of hybrid (final.py
terms), with the top 10 of combined, hybrid and hybrid_jev_vision of final.py; negation, the 65 queries of negation.py
(a garment without one detail, all dev), parsed into their category and the negated phrase as negation.py does, run
here through the same three rankings (Jev is paid). Every product in the top 10 of any of the three is shown to the
judge alone, with the query, its photo and its text, never the ranking, and the judge first says what it sees of the
asked part, then answers: yes, partly, no or cannot tell. One call per (module, query, product), appended to
data/attribute_judgments.jsonl with its cost; a rerun asks only what is missing for the current prompt version.

The report gives, per ranking, the share of its top 10 that has what the query asks for (yes 1, partly 0.5) and, for
negation, the share that has what the query rules out (violations@10, lower is better), with the share the judge could
not tell; means over queries with 95% bootstrap intervals, differences paired by query.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import sys
import threading

import numpy as np
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments" / "ranking"))

import evaluate as ev
import final
import jev_reranker

ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "anthropic/claude-haiku-5.5"
USD_PER_CALL = 0.00009  # a 384 px photo, the product text and the prompt, about 700 tokens, and 40 output tokens
RANKINGS = ("combined", "hybrid", "hybrid_jev_vision")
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
# negation: "yes" and "no" to "has it what the shopper does not want?" were swapped by the judge and by a person on
# dev, so its answers name what they mean
VERDICTS = {"concept": ["yes", "partly", "no"], "detail": ["yes", "partly", "no", "cannot tell"],
            "negation": ["has it", "does not have it", "cannot tell"]}
NEGATIVE = {"concept": "no", "detail": "no", "negation": "does not have it"}
PROMPT = ('A shopper searched a fashion store for: "{query}"\n\n{question}\n\nFirst say in at most 15 words what '
          "the product shows of that part only, then answer {verdicts}.\n\nProduct: {text}")
OUT = ev.DATA / "attribute_judgments.jsonl"
NEG_RUNS = ev.DATA / "attribute_negation_runs.jsonl"
REPORT = Path(__file__).resolve().parent / "results" / "attribute_report.md"
CHECK_PER_MODULE = 40
lock = threading.Lock()


def version(module):
    blob = MODEL + PROMPT + QUESTIONS[module] + json.dumps(VERDICTS[module])
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def negation_queries():
    return [dict(q, set="negation", parse=dict(category=q["category"], filters=[], residual=q["residual"]))
            for q in final.read(ev.DATA / "negation_queries.jsonl")]


def negation_runs(execute, workers):
    """The three rankings of the 65 negation queries, as final.py runs them -> NEG_RUNS."""
    done = {(r["id"], r["ranking"]) for r in final.read(NEG_RUNS) if final.kept(r)}
    todo = [q for q in negation_queries() if any((q["id"], r) not in done for r in RANKINGS)]
    print(f"{len(todo)} negation queries to run; Jev estimate up to ${len(todo) * final.JEV_COST:.2f}")
    if not (execute and todo):
        return
    engine = final.build_engine()

    def one(q):
        hybrid, ids = final.search(engine, q, "hybrid")
        rows = {"hybrid": hybrid, "combined": final.baseline(engine, q, "combined", ids),
                "hybrid_jev_vision": final.search(engine, q, "hybrid_jev_vision")[0]}
        for r, row in rows.items():
            if (q["id"], r) not in done:
                final.append(NEG_RUNS, dict(set="negation", id=q["id"], split=q["split"], ranking=r, **row))

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, todo))
    print(f"-> {NEG_RUNS}; embedding calls {engine.embedder.calls}, cache hits {engine.embedder.hits}")


def queries(module, split):
    """[{set, split, id, query, tops: {ranking: top 10}}] of a module."""
    runs = defaultdict(dict)
    source = final.read(NEG_RUNS) if module == "negation" else final.read(final.RUNS)
    for r in source:
        if "error" not in r and r["ranking"] in RANKINGS:
            runs[r["set"], r["id"]][r["ranking"]] = r["top"][:ev.K]
    if module == "negation":
        rows = [q for q in negation_queries() if split in ("all", q["split"])]
    else:
        text = {r["id"]: r["query"] for r in final.read(final.POOL)}
        rows = [dict(set=r["set"], split=r["split"], id=r["id"], query=text[r["id"]])
                for r in final.read(final.TERMS) if module in r["terms"] and r["set"] in ("benchmark", "catalogue")
                and split in ("all", r["split"]) and r["id"] in text]
    return [dict(q, tops=runs[q["set"], q["id"]]) for q in rows if set(RANKINGS) <= set(runs[q["set"], q["id"]])]


def pool(q):
    return sorted({p for top in q["tops"].values() for p in top}, key=int)


def asked():
    """(module, query id, product id) -> row, for the current prompt version of the module."""
    v = {m: version(m) for m in QUESTIONS}
    return {(r["module"], r["id"], r["product"]): r for r in final.read(OUT)
            if r.get("prompt_version") == v.get(r["module"]) and "verdict" in r}


def tasks(modules, split, limit):
    done, out = asked(), []
    for m in modules:
        qs = queries(m, split)
        random.Random(0).shuffle(qs)
        for q in qs[:limit] if limit else qs:
            out += [dict(module=m, set=q["set"], id=q["id"], query=q["query"], product=p) for p in pool(q)
                    if (m, q["id"], p) not in done]
    return out


def body(task, by_id):
    p = by_id[task["product"]]
    verdicts = VERDICTS[task["module"]]
    text = PROMPT.format(query=task["query"], question=QUESTIONS[task["module"]], text=jev_reranker.product_text(p),
                         verdicts=", ".join(verdicts[:-1]) + " or " + verdicts[-1])
    content = [{"type": "text", "text": text}]
    photo = jev_reranker.product_photo(p, None, jev_reranker.PHOTO_CACHE)
    if photo:
        content.append(photo)
    fields = (["excluded"] if task["module"] == "negation" else []) + ["seen", "verdict"]
    schema = {"type": "object", "properties": {k: {"type": "string", "enum": verdicts} if k == "verdict" else
                                               {"type": "string"} for k in fields},
              "required": fields, "additionalProperties": False}
    return {"model": MODEL, "messages": [{"role": "user", "content": content}], "max_tokens": 300,
            "reasoning": {"enabled": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "verdict", "strict": True,
                                                                       "schema": schema}}}


def run(modules, split, limit, execute, budget, workers):
    todo = tasks(modules, split, limit)
    spent = sum(r.get("cost_usd") or 0 for r in final.read(OUT))
    estimate = len(todo) * USD_PER_CALL
    print(f"{split}: {len(todo)} calls ({dict(Counter(t['module'] for t in todo))}, "
          f"{len({(t['module'], t['id']) for t in todo})} queries), {MODEL}; estimate ${estimate:.2f}; "
          f"spent so far ${spent:.4f}, budget ${budget:.2f}")
    if not (execute and todo):
        return
    if spent + estimate > budget:
        raise SystemExit("the estimate exceeds the budget")
    by_id = {p["product_id"]: p for p in final.common.load_index()[0]}
    key, session, state = jev_reranker.api_key(), requests.Session(), dict(spent=spent)

    def one(task):
        if state["spent"] > budget:
            return None
        row = dict(task, model=MODEL, prompt_version=version(task["module"]),
                   judged_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        try:
            response = session.post(ENDPOINT, headers={"Authorization": f"Bearer {key}"}, json=body(task, by_id),
                                    timeout=60)
            if not response.ok:
                raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
            data = response.json()
            row["cost_usd"] = (data.get("usage") or {}).get("cost")
            out = json.loads(data["choices"][0]["message"]["content"])
            if out.get("verdict") not in VERDICTS[task["module"]]:
                raise ValueError(f"unexpected answer {str(out)[:100]}")
            row.update({k: out[k] for k in ("excluded", "seen") if k in out}, verdict=out["verdict"])
        except Exception as e:
            row["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        with lock:
            state["spent"] += row.get("cost_usd") or 0
            final.append(OUT, row)
        return row

    with ThreadPoolExecutor(workers) as pool_:
        rows = [r for r in pool_.map(one, todo) if r]
    errors = [r["error"] for r in rows if "error" in r]
    print(f"done {len(rows) - len(errors)}, errors {len(errors)}{': ' + errors[0] if errors else ''}; this run "
          f"${sum(r.get('cost_usd') or 0 for r in rows):.4f}; verdicts "
          f"{dict(Counter((r['module'], r.get('verdict')) for r in rows))}")


SCORE = {"yes": 1.0, "partly": 0.5, "no": 0.0, "cannot tell": 0.0}


def module_lines(m, split, done):
    qs = [q for q in queries(m, split) if all((m, q["id"], p) in done for p in pool(q))]
    if not qs:
        return []
    negation = m == "negation"
    lines = []
    for label, sel in [("all", qs)] + ([(s, [q for q in qs if q["set"] == s]) for s in ("benchmark", "catalogue")]
                                       if not negation else []):
        if not sel:
            continue
        name = "violations@10 (has what the query rules out)" if negation else "attribute precision@10"
        lines += [f"### {label} ({len(sel)} queries)", "",
                  f"| ranking | {name} | vs combined | vs hybrid | wins / losses / ties vs combined | cannot tell |",
                  "| --- | ---: | ---: | ---: | ---: | ---: |"]
        value = {}
        for r in RANKINGS:
            value[r] = {}
            for q in sel:
                verdicts = [done[m, q["id"], p]["verdict"] for p in q["tops"][r]]
                if verdicts:
                    value[r][q["id"]] = np.mean([v == "has it" if negation else SCORE[v] for v in verdicts])
        for r in RANKINGS:
            v = value[r]
            mean, lo, hi = ev.bootstrap(list(v.values()))
            cells = []
            for other in ("combined", "hybrid"):
                d = [v[i] - value[other][i] for i in v if i in value[other]]
                cells.append("" if other == r else "{:+.3f} [{:+.3f}, {:+.3f}]".format(*ev.bootstrap(d)))
            d = [v[i] - value["combined"][i] for i in v if i in value["combined"]]
            better = (lambda x: x < 0) if negation else (lambda x: x > 0)
            w, l = sum(better(x) for x in d if abs(x) > 1e-9), sum(not better(x) for x in d if abs(x) > 1e-9)
            wlt = "" if r == "combined" else f"{w} / {l} / {len(d) - w - l}"
            unknown = np.mean([done[m, q["id"], p]["verdict"] == "cannot tell" for q in sel for p in q["tops"][r]])
            lines.append(f"| {r} | {mean:.3f} [{lo:.3f}, {hi:.3f}] | {cells[0]} | {cells[1]} | {wlt} | {unknown:.0%} |")
        lines.append("")
    return lines


def report(answers_dir=None):
    done = asked()
    lines = ["# Parts of hybrid, product by product: a blind judge per module", "",
             f"Judge {MODEL}, one call per (query, product), the query, the product's photo and text, never the "
             "ranking. Attribute precision@10: share of the top 10 that has what the query asks for (yes 1, partly "
             "0.5, no and cannot tell 0); violations@10: share that has what the query rules out. Means over queries "
             "with 95% bootstrap intervals; differences paired by query.", ""]
    titles = {"concept": "Occasion, style or season (test)", "detail": "Detail (test)",
              "negation": "Negation (the 65 queries of negation.py, dev)"}
    for m in QUESTIONS:
        body_ = module_lines(m, "all" if m == "negation" else "test", done)
        if body_:
            verdicts = Counter(r["verdict"] for (mm, _, _), r in done.items() if mm == m)
            cost = sum(r.get("cost_usd") or 0 for r in final.read(OUT) if r.get("module") == m
                       and r.get("prompt_version") == version(m))
            lines += [f"## {titles[m]}", "", f"Verdicts: {dict(verdicts)}; cost ${cost:.4f}.", ""] + body_
    if answers_dir:
        lines += person(Path(answers_dir), done)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"-> {REPORT}")


def check_paths(round_):
    """The page, the items with the judge's verdicts and the name of the answers file of a round of the check."""
    suffix = "" if round_ == 1 else f"_{round_}"
    return (ev.DATA / f"attribute_check{suffix}.html", ev.DATA / f"attribute_check_items{suffix}.json",
            f"attribute_check_answers{suffix}.json")


def check(modules, round_):
    """A page for a person to answer the judge's questions blind on CHECK_PER_MODULE products of each module, drawn
    with a fixed seed (one for each round) from the judged ones of the report."""
    page_path, items_path, answers_file = check_paths(round_)
    done, rng, items = asked(), random.Random(round_ - 1), []
    for m in modules:
        keys = sorted(k for k in done if k[0] == m)
        items += rng.sample(keys, min(CHECK_PER_MODULE, len(keys)))
    rng.shuffle(items)
    by_id = {p["product_id"]: p for p in final.common.load_index()[0]}
    rows = []
    for n, (m, qid, pid) in enumerate(items):
        p, r = by_id[pid], done[m, qid, pid]
        rows.append(dict(n=n, module=m, id=qid, product=pid, query=r["query"], question=QUESTIONS[m],
                         verdicts=VERDICTS[m], judge=r["verdict"], text=jev_reranker.product_text(p),
                         photo=(jev_reranker.PHOTO_CACHE / f"{pid}.jpg").resolve().as_uri()))
    items_path.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    page = [{k: v for k, v in r.items() if k != "judge"} for r in rows]
    page_path.write_text(CHECK_TEMPLATE.replace("__ITEMS__", json.dumps(page, ensure_ascii=False))
                         .replace("__FILE__", answers_file).replace("__ROUND__", str(round_)), encoding="utf-8")
    print(f"{len(rows)} products -> {page_path}\nopen it in a browser: {page_path.resolve().as_uri()}")


def person(answers_dir, done):
    """Report lines: the person's answers on the check pages against the judge's current verdicts, per module from
    the latest round that checked it."""
    lines = ["## The judge against a person", "",
             "Products of the check pages (`attribute_judge.py check`), answered blind by a person; each module from "
             "the latest round that checked it.", "",
             "| module | round | products | same answer | judge positive, person negative "
             "| judge negative, person positive |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for m in QUESTIONS:
        for round_ in range(9, 0, -1):
            _, items_path, answers_file = check_paths(round_)
            path = answers_dir / answers_file
            if not (items_path.exists() and path.exists()):
                continue
            answers = json.loads(path.read_text(encoding="utf-8"))["answers"]
            rows = [(x["judge"], answers[str(x["n"])]) for x in json.loads(items_path.read_text(encoding="utf-8"))
                    if x["module"] == m and str(x["n"]) in answers and done.get((m, x["id"], x["product"]), {})
                    .get("verdict") == x["judge"] and x["judge"] in VERDICTS[m]]
            if rows:
                yes, no = VERDICTS[m][0], NEGATIVE[m]
                lines.append(f"| {m} | {round_} | {len(rows)} | {np.mean([a == b for a, b in rows]):.0%} | "
                             f"{sum(a == yes and b == no for a, b in rows)} | "
                             f"{sum(a == no and b == yes for a, b in rows)} |")
                break
    return lines + [""] if len(lines) > 6 else []


CHECK_TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Attribute check</title>
<style>
body { margin:0; font:15px/1.45 -apple-system, system-ui, sans-serif; background:#fafaf9; color:#1c1917; }
main { max-width:980px; margin:0 auto; padding:18px; }
header { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-bottom:12px; }
.card { display:grid; grid-template-columns:minmax(0, 400px) minmax(0, 1fr); gap:18px; background:#fff;
  border:1px solid #e7e5e4; border-radius:10px; padding:16px; }
.card img { width:100%; aspect-ratio:1; object-fit:contain; background:#f5f5f4; border-radius:6px; }
.q { font-size:22px; font-weight:600; margin:0 0 8px; } .ask { color:#57534e; margin-bottom:12px; }
.text { font-size:13px; color:#44403c; }
.answers { display:flex; gap:8px; margin-top:16px; flex-wrap:wrap; }
.answers button { font:inherit; padding:10px 16px; border:1px solid #d6d3d1; border-radius:8px; background:#fff; cursor:pointer; }
.answers button.on { border-color:#1d4ed8; background:#1d4ed8; color:#fff; }
button.nav { font:inherit; padding:6px 12px; border:1px solid #d6d3d1; border-radius:6px; background:#fff; cursor:pointer; }
.meta { color:#78716c; font-size:13px; }
</style></head><body><main>
<header><div><b>Attribute check</b> <span class="meta" id="progress"></span></div>
<div><button class="nav" id="prev">back</button> <button class="nav" id="next">next</button>
<button class="nav" id="save">Save answers</button></div></header>
<p class="meta">Answer only the question asked about the product, not whether it is a good result for the query
otherwise. Keys 1-4 choose the answers in their order; Backspace goes back.</p>
<div id="card"></div>
<p class="meta">Answers are kept in this browser. When done, press <b>Save answers</b>: it downloads __FILE__.</p>
</main><script>
const ITEMS = __ITEMS__, KEY = "attribute-check-round-__ROUND__";
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let answers = JSON.parse(localStorage.getItem(KEY) || "{}"), at = ITEMS.findIndex(x => !(x.n in answers));
if (at < 0) at = 0;
function draw() {
  const x = ITEMS[at];
  document.getElementById("progress").textContent = `product ${at + 1} of ${ITEMS.length} · answered ${Object.keys(answers).length}`;
  document.getElementById("card").innerHTML = `<div class="card"><div><img src="${esc(x.photo)}" alt=""></div><div>
    <p class="q">${esc(x.query)}</p><p class="ask">${esc(x.question)}</p><div class="text">${esc(x.text)}</div>
    <div class="answers">${x.verdicts.map((v, i) => `<button data-v="${esc(v)}" class="${answers[x.n] === v ? "on" : ""}">${i + 1}. ${esc(v)}</button>`).join("")}</div></div></div>`;
  document.querySelectorAll(".answers button").forEach(b => b.onclick = () => answer(b.dataset.v));
}
function answer(v) {
  answers[ITEMS[at].n] = v; localStorage.setItem(KEY, JSON.stringify(answers));
  if (at < ITEMS.length - 1) at++;
  draw();
}
document.addEventListener("keydown", e => {
  const x = ITEMS[at], i = parseInt(e.key, 10) - 1;
  if (i >= 0 && i < x.verdicts.length) answer(x.verdicts[i]);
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
    ap.add_argument("command", choices=["negation-runs", "run", "report", "check"])
    ap.add_argument("--modules", nargs="+", choices=list(QUESTIONS), default=list(QUESTIONS))
    ap.add_argument("--split", default="dev", choices=["dev", "test", "all"])
    ap.add_argument("--limit", type=int, help="run: at most this many queries a module, drawn with a fixed seed")
    ap.add_argument("--execute", action="store_true", help="make the paid calls")
    ap.add_argument("--budget-usd", type=float, default=1.0, help="run: total for the log, earlier runs included")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--round", type=int, default=1, help="check: the round of the check page")
    ap.add_argument("--answers-dir", help="report: the folder of the answers saved by the check pages, to compare "
                    "them with the judge")
    a = ap.parse_args()
    if a.command == "negation-runs":
        negation_runs(a.execute, a.workers)
    elif a.command == "run":
        run(a.modules, a.split, a.limit, a.execute, a.budget_usd, a.workers)
    elif a.command == "check":
        check(a.modules, a.round)
    else:
        report(a.answers_dir)
