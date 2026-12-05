"""
A check of the relevance judge by a person: SAMPLE dev pairs graded blind by hand, compared with the judge's grades.

    python experiments/ranking/human_check.py make     # data/human_check.html, the pairs to grade in a browser
    python experiments/ranking/human_check.py report   # agreement, from the grades the page saves
    python experiments/ranking/human_check.py pdf      # data/human_check.pdf, the same pairs for a chat model
    python experiments/ranking/human_check.py report --grades <grades.csv from the chat model>

The pairs are drawn with a fixed seed from the graded pairs of the dev queries, PER_GRADE for each grade of the judge,
so that every grade is checked. The page shows them in a shuffled order with what the judge saw (the query, the
category, the main photo, name, brand, description and composition) and the judge's instructions, but neither the
judge's grade nor the ranking. The grades stay in the browser until its button saves them to a JSON file. The report
gives the exact agreement, the agreement within one grade and on relevance (grade >= 2, as the metrics count it),
Cohen's kappa, unweighted and quadratic, and the confusion matrix; the exact agreement also reweighted to the share of
each judge grade among all dev pairs, since the sample is balanced by grade. The PDF holds the same pairs, one a page,
after the judge's instructions word for word, for grading by a chat model; it answers with a CSV of pair,grade that
report reads as well.
"""
import argparse
import html
import json
from pathlib import Path
import random

import numpy as np

import evaluate as ev
from evaluate import common
import judge

PER_GRADE = 25
SEED = 0
PAGE = ev.DATA / "human_check.html"
PAIRS = ev.DATA / "human_check_pairs.json"
GRADES = "human_check_grades.json"
REPORT = ev.DATA / "human_check_report.md"
POOL = ev.DATA / "final_pool.jsonl"


def dev_pairs():
    """{grade: [(query id, product id)]} of the graded pairs of the dev queries, and the dev queries."""
    grades = ev.load_grades()
    queries = {r["id"]: r for r in map(json.loads, POOL.open(encoding="utf-8")) if r["split"] == "dev"}
    out = {g: [] for g in range(4)}
    for qid, q in queries.items():
        for pid in q["product_ids"]:
            g = grades.get(qid, {}).get(pid)
            if g is not None:
                out[g].append((qid, pid))
    return out, queries


def make():
    pairs, queries = dev_pairs()
    rng = random.Random(SEED)
    chosen = [(g, qid, pid) for g in range(4) for qid, pid in rng.sample(sorted(pairs[g]), PER_GRADE)]
    rng.shuffle(chosen)
    products = {p["product_id"]: p for p in common.load_index()[0]}
    items = []
    for n, (_, qid, pid) in enumerate(chosen):
        p, q = products[pid], queries[qid]
        image = (common.DATASET / judge.main_image(p)).resolve().as_uri() if p["images"] else ""
        items.append(dict(n=n, query=q["query"], category=q["category"], name=html.unescape(str(p["name"])),
                          brand=html.unescape(str(p["brand"])), description=html.unescape(str(p["description"])),
                          composition=str(p["composition"]), image=image))
    PAIRS.write_text(json.dumps(dict(seed=SEED, per_grade=PER_GRADE, pairs=[
        dict(n=n, query_id=qid, product_id=pid, judge=g) for n, (g, qid, pid) in enumerate(chosen)],
        all_dev={g: len(v) for g, v in pairs.items()}), indent=1), encoding="utf-8")
    page = TEMPLATE.replace("__ITEMS__", json.dumps(items, ensure_ascii=False)).replace(
        "__INSTRUCTIONS__", html.escape(judge.SYSTEM.read_text(encoding="utf-8"))).replace("__FILE__", GRADES)
    PAGE.write_text(page, encoding="utf-8")
    print(f"{len(items)} pairs, {PER_GRADE} for each judge grade -> {PAGE}\nopen it in a browser: {PAGE.resolve().as_uri()}")


PDF_ASK = """Grade every pair in this file as the instructions above say. Each page after this one is one pair: the
shopper's query, the category of the results and one product (photo, name, brand, description, composition). Use the
photo and the text together. Return a CSV file named grades.csv with the columns pair,grade: one row for each of the
{n} pairs, the pair number as written on its page and the grade 0, 1, 2 or 3. Grade every pair on its own."""


def pdf():
    """data/human_check.pdf: the instructions and the pairs of make(), one a page, printed by headless Chrome."""
    import base64
    import subprocess
    import tempfile
    pairs = json.loads(PAIRS.read_text(encoding="utf-8"))["pairs"]
    queries = {r["id"]: r for r in map(json.loads, POOL.open(encoding="utf-8"))}
    products = {p["product_id"]: p for p in common.load_index()[0]}
    pages = [f"<section><h1>Instructions</h1><pre>{html.escape(judge.SYSTEM.read_text(encoding='utf-8'))}</pre>"
             f"<p>{html.escape(PDF_ASK.format(n=len(pairs)))}</p></section>"]
    for x in pairs:
        p, q = products[x["product_id"]], queries[x["query_id"]]
        image = base64.b64encode((common.DATASET / judge.main_image(p)).read_bytes()).decode() if p["images"] else ""
        pages.append(f"<section><h2>Pair {x['n']}</h2><p class=q>Query: {html.escape(q['query'])}</p>"
                     f"<p>Category of the results: {html.escape(q['category'])}</p>"
                     + (f'<img src="data:image/png;base64,{image}">' if image else "") +
                     f"<p><b>{html.escape(html.unescape(str(p['name'])))}</b> | {html.escape(html.unescape(str(p['brand'])))}</p>"
                     f"<p>{html.escape(html.unescape(str(p['description'])))}</p>"
                     f"<p>Composition: {html.escape(str(p['composition']))}</p></section>")
    style = ("<style>body{font:14px/1.4 sans-serif} section{page-break-after:always} pre{white-space:pre-wrap;"
             "font-size:12px} .q{font-size:18px;font-weight:bold} img{width:384px;height:384px;object-fit:contain}</style>")
    out = ev.DATA / "human_check.pdf"
    with tempfile.TemporaryDirectory() as t:
        page = Path(t) / "pairs.html"
        page.write_text(f"<!doctype html><html><head><meta charset=utf-8>{style}</head><body>{''.join(pages)}</body></html>",
                        encoding="utf-8")
        subprocess.run(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless=new", "--disable-gpu",
                        f"--user-data-dir={t}/chrome", "--no-pdf-header-footer", f"--print-to-pdf={out}",
                        page.as_uri()], check=True, capture_output=True)
    print(f"{len(pairs)} pairs and the instructions -> {out} ({out.stat().st_size / 1e6:.1f} MB)")


def load_grades(path):
    """Grades saved by the page (JSON, by pair number) or a CSV of pair,grade from a chat model."""
    path = Path(path)
    if path.suffix == ".csv":
        import csv
        with path.open(encoding="utf-8-sig") as f:
            return {str(int(r["pair"])): int(r["grade"]) for r in csv.DictReader(f)}
    return json.loads(path.read_text(encoding="utf-8"))["grades"]


def kappa(a, b, weights=None, k=4):
    """Cohen's kappa of two raters' grades 0..k-1; weights "quadratic" for the weighted one."""
    observed = np.zeros((k, k))
    for x, y in zip(a, b):
        observed[x, y] += 1
    observed /= observed.sum()
    expected = np.outer(observed.sum(axis=1), observed.sum(axis=0))
    i, j = np.indices((k, k))
    w = (i - j) ** 2 / (k - 1) ** 2 if weights == "quadratic" else (i != j).astype(float)
    return 1 - (w * observed).sum() / (w * expected).sum()


def report(path):
    saved = load_grades(path)
    meta = json.loads(PAIRS.read_text(encoding="utf-8"))
    pairs = [p for p in meta["pairs"] if str(p["n"]) in saved]
    judge_g = np.array([p["judge"] for p in pairs])
    human = np.array([int(saved[str(p["n"])]) for p in pairs])
    all_dev = {int(g): n for g, n in meta["all_dev"].items()}
    share = {g: all_dev[g] / sum(all_dev.values()) for g in range(4)}
    in_sample = {g: (judge_g == g).mean() for g in range(4)}
    w = np.array([share[g] / in_sample[g] for g in judge_g])
    matrix = np.zeros((4, 4), int)
    for x, y in zip(judge_g, human):
        matrix[x, y] += 1
    lines = [
        "# The judge against a person", "",
        f"{len(pairs)} of {len(meta['pairs'])} dev pairs graded by hand, blind, {meta['per_grade']} for each judge grade "
        f"(seed {meta['seed']}).", "",
        f"- exact agreement: {(judge_g == human).mean():.1%} (reweighted to the dev grades: "
        f"{np.average(judge_g == human, weights=w):.1%})",
        f"- within one grade: {(abs(judge_g - human) <= 1).mean():.1%}",
        f"- on relevance (grade >= {ev.RELEVANT}): {((judge_g >= ev.RELEVANT) == (human >= ev.RELEVANT)).mean():.1%}",
        f"- Cohen's kappa: {kappa(judge_g, human):.3f}; quadratic weighted: {kappa(judge_g, human, 'quadratic'):.3f}",
        "", "| judge \\ person | 0 | 1 | 2 | 3 |", "| --- | ---: | ---: | ---: | ---: |"]
    lines += [f"| {g} | " + " | ".join(str(v) for v in matrix[g]) + " |" for g in range(4)]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Judge check</title>
<style>
body { margin:0; font:15px/1.45 -apple-system, system-ui, sans-serif; background:#fafaf9; color:#1c1917; }
main { max-width:980px; margin:0 auto; padding:18px; }
header { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-bottom:12px; }
.card { display:grid; grid-template-columns:minmax(0, 420px) minmax(0, 1fr); gap:18px; background:#fff;
  border:1px solid #e7e5e4; border-radius:10px; padding:16px; }
.card img { width:100%; max-height:520px; object-fit:contain; background:#f5f5f4; border-radius:6px; }
.q { font-size:22px; font-weight:600; margin:0 0 2px; } .cat { color:#78716c; margin-bottom:14px; }
.name { font-weight:600; } .brand { color:#57534e; margin-bottom:8px; } .comp { color:#57534e; font-size:13px; margin-top:8px; }
.grades { display:flex; gap:8px; margin-top:16px; flex-wrap:wrap; }
.grades button { font:inherit; padding:10px 14px; border:1px solid #d6d3d1; border-radius:8px; background:#fff; cursor:pointer; text-align:left; }
.grades button.on { border-color:#1d4ed8; background:#1d4ed8; color:#fff; }
.grades b { display:block; font-size:18px; }
button.nav { font:inherit; padding:6px 12px; border:1px solid #d6d3d1; border-radius:6px; background:#fff; cursor:pointer; }
details { margin:10px 0 14px; } pre { white-space:pre-wrap; font:13px/1.4 ui-monospace, monospace; background:#fff;
  border:1px solid #e7e5e4; border-radius:8px; padding:12px; }
.meta { color:#78716c; font-size:13px; }
</style></head><body><main>
<header><div><b>Judge check</b> <span class="meta" id="progress"></span></div>
<div><button class="nav" id="prev">&larr; back</button> <button class="nav" id="next">next &rarr;</button>
<button class="nav" id="save">Save grades</button></div></header>
<details><summary>The judge's instructions (grade as they say; keys 0-3 grade, arrows move)</summary><pre>__INSTRUCTIONS__</pre></details>
<div id="card"></div>
<p class="meta">Grades are kept in this browser. When done, press <b>Save grades</b>: it downloads __FILE__.</p>
</main><script>
const ITEMS = __ITEMS__, KEY = "judge-check-v1";
const LABELS = ["wrong", "weak", "good", "excellent"];
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let grades = JSON.parse(localStorage.getItem(KEY) || "{}"), at = ITEMS.findIndex(x => !(x.n in grades));
if (at < 0) at = 0;
function draw() {
  const x = ITEMS[at], done = Object.keys(grades).length;
  document.getElementById("progress").textContent = `pair ${at + 1} of ${ITEMS.length} · graded ${done}`;
  document.getElementById("card").innerHTML = `<div class="card"><div>${x.image ? `<img src="${esc(x.image)}" alt="">` : ""}</div><div>
    <p class="q">${esc(x.query)}</p><div class="cat">Category of the results: ${esc(x.category)}</div>
    <div class="name">${esc(x.name)}</div><div class="brand">${esc(x.brand)}</div><div>${esc(x.description)}</div>
    <div class="comp">Composition: ${esc(x.composition)}</div>
    <div class="grades">${LABELS.map((l, g) => `<button data-g="${g}" class="${grades[x.n] === g ? "on" : ""}"><b>${g}</b>${l}</button>`).join("")}</div></div></div>`;
  document.querySelectorAll(".grades button").forEach(b => b.onclick = () => grade(+b.dataset.g));
}
function grade(g) {
  grades[ITEMS[at].n] = g; localStorage.setItem(KEY, JSON.stringify(grades));
  if (at < ITEMS.length - 1) at++;
  draw();
}
document.addEventListener("keydown", e => {
  if ("0123".includes(e.key) && e.key.length === 1) grade(+e.key);
  else if (e.key === "ArrowRight") { at = Math.min(at + 1, ITEMS.length - 1); draw(); }
  else if (e.key === "ArrowLeft") { at = Math.max(at - 1, 0); draw(); }
});
document.getElementById("prev").onclick = () => { at = Math.max(at - 1, 0); draw(); };
document.getElementById("next").onclick = () => { at = Math.min(at + 1, ITEMS.length - 1); draw(); };
document.getElementById("save").onclick = () => {
  const blob = new Blob([JSON.stringify({saved: new Date().toISOString(), grades}, null, 1)], {type: "application/json"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "__FILE__"; a.click();
};
draw();
</script></body></html>
"""

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("command", choices=["make", "report", "pdf"])
    ap.add_argument("--grades", default=str(Path.home() / "Downloads" / GRADES), help="report: the saved grades")
    a = ap.parse_args()
    make() if a.command == "make" else pdf() if a.command == "pdf" else report(a.grades)
