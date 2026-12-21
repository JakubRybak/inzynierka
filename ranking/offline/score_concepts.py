"""Concept scores 0-10 of the products from Gemini, with direct calls or through Vertex AI batch prediction.

    python ranking/offline/score_concepts.py --category Dresses --limit 20 [--execute]
    python ranking/offline/score_concepts.py --batch --bucket <bucket> --execute   # all products, Batch API
"""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import html
import json
import os
from pathlib import Path
import random
import re
import sys

import pandas as pd
import yaml

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
import batch
import common
import concepts as concept_files
import vertex
from vertex import IMAGE_TOKENS, MODEL, call_cost

HERE = Path(__file__).resolve().parent
CONCEPTS = concept_files.CONCEPTS_YAML
SYSTEM = HERE / "prompts/score_system.txt"
USER = HERE / "prompts/score_prompt.md"
DATA = common.DATA / "concept_scores"
MAIN_LOG = "scores"
SCORES = concept_files.SCORES
POSES = ("id_gridfs_1", "id_gridfs_3")
TYPES = ("occasion", "style", "season")
THINKING_TOKENS = 1500
MAX_OUTPUT = 4096


def load_concepts(path=CONCEPTS):
    concepts = yaml.safe_load(path.read_text(encoding="utf-8"))
    for c in concepts:
        if not {"id", "name", "type", "added"} <= set(c) <= {"id", "name", "type", "added", "description"} \
                or c["type"] not in TYPES \
                or not re.fullmatch(r"[a-z][a-z0-9_]*", str(c["id"])):
            raise SystemExit(f"{path.name}: invalid entry {c}")
        c["added"] = str(c["added"])
    for field in ("id", "name"):
        values = [c[field] for c in concepts]
        if len(set(values)) != len(values):
            raise SystemExit(f"{path.name}: duplicate {field}")
    return concepts


def user_template():
    return re.search(r"```text\n(.*?)```", USER.read_text(encoding="utf-8"), re.DOTALL).group(1).strip()


def settings(thinking):
    return dict(model=MODEL, thinking=thinking, temperature=0, media_resolution="MEDIA_RESOLUTION_MEDIUM",
                poses=POSES, max_output_tokens=MAX_OUTPUT)


def prompt_version(thinking):
    blob = json.dumps(settings(thinking), sort_keys=True) + SYSTEM.read_text(encoding="utf-8") + user_template()
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def images(p):
    by_pose = {re.search(r"id_gridfs_\d+", path).group(0): path for path in p["images"]}
    return [by_pose[pose] for pose in POSES if pose in by_pose] or None


def user_text(p, concepts):
    product = dict(category=p["category"], name=p["name"], brand=p["brand"], description=p["description"],
                   composition=p["composition"], features=p["features"])
    lines = "\n".join(f"- {c['id']}: {c['name']} ({c['type']})" + (f" – {c['description']}" if c.get("description") else "")
                      for c in concepts)
    return user_template().replace("{product}", json.dumps(product, ensure_ascii=False)).replace("{concepts}", lines)


def schema(concepts):
    ids = [c["id"] for c in concepts]
    return {"type": "OBJECT", "required": ids, "propertyOrdering": ids,
            "properties": {i: {"type": "INTEGER", "minimum": 0, "maximum": 10} for i in ids}}


def body(p, concepts, thinking, uri=None):
    """The request; uri(path) gives the Cloud Storage URI of a photo for a batch request, otherwise photos go inline."""
    photos = [{"fileData": {"mimeType": "image/png", "fileUri": uri(path)}} if uri else
              {"inlineData": {"mimeType": "image/png", "data": base64.b64encode((common.DATASET / path).read_bytes())
                              .decode()}} for path in images(p)]
    config = {"temperature": 0, "maxOutputTokens": MAX_OUTPUT, "mediaResolution": "MEDIA_RESOLUTION_MEDIUM",
              "responseMimeType": "application/json", "responseSchema": schema(concepts)}
    if thinking != "NONE":
        config["thinkingConfig"] = {"thinkingLevel": thinking}
    return {"systemInstruction": {"parts": [{"text": SYSTEM.read_text(encoding="utf-8")}]},
            "contents": [{"role": "user", "parts": [{"text": user_text(p, concepts)}, *photos]}],
            "generationConfig": config}


def estimated_cost(p, concepts, thinking):
    """Upper estimate: 4 characters per text token, measured image tokens, a full thinking allowance for LOW and
    MEDIUM (MINIMAL used no thinking tokens in any run)."""
    text = len(SYSTEM.read_text(encoding="utf-8")) + len(user_text(p, concepts)) + len(json.dumps(schema(concepts)))
    tokens_in = text / 4 + len(POSES) * IMAGE_TOKENS
    tokens_out = 10 * len(concepts) + (0 if thinking in ("NONE", "MINIMAL") else THINKING_TOKENS)
    return call_cost({"promptTokenCount": tokens_in, "candidatesTokenCount": tokens_out})


def parse_scores(response, ids):
    candidate = response["candidates"][0]
    if candidate.get("finishReason") != "STOP":
        raise ValueError(f"finishReason {candidate.get('finishReason')}")
    text = "".join(part.get("text", "") for part in candidate["content"]["parts"] if not part.get("thought"))
    scores = json.loads(text)
    if set(scores) != set(ids) or not all(type(v) is int and 0 <= v <= 10 for v in scores.values()):
        raise ValueError(f"invalid scores: {text[:300]}")
    return {i: scores[i] for i in ids}


def record_for(p, ids, version, thinking, response=None, error=None):
    """The log record of one product: its scores, or the error of the call or of the response."""
    record = dict(product_id=p["product_id"], category=p["category"], concepts=ids, model=MODEL, thinking=thinking,
                  prompt_version=version, scored_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  images=images(p))
    if response is not None:
        record["usage"] = response.get("usageMetadata", {})
        try:
            record["scores"] = parse_scores(response, ids)
        except Exception as e:
            error = e
    if error is not None:
        record["error"] = f"{type(error).__name__}: {str(error)[:300]}"
    return record


def to_frame(log):
    rows = {}
    for r in log:
        for cid, score in (r.get("scores") or {}).items():
            rows[(r["product_id"], cid)] = dict(product_id=r["product_id"], concept_id=cid, score=score,
                                                model=r["model"], prompt_version=r["prompt_version"],
                                                scored_at=r["scored_at"])
    return pd.DataFrame(list(rows.values()), columns=["product_id", "concept_id", "score", "model",
                                                      "prompt_version", "scored_at"]).astype({"score": "int8"})


def summary(scores, products, concepts):
    d = scores[scores["product_id"].isin({p["product_id"] for p in products})]
    if d.empty:
        return
    stats = d.groupby("concept_id")["score"].agg(n="size", mean="mean", high=lambda s: int((s >= 7).sum()))
    print(f"\n{d['product_id'].nunique()} products scored; per concept: mean, products with score >= 7")
    for c in concepts:
        if c["id"] in stats.index:
            s = stats.loc[c["id"]]
            print(f"  {c['type']:8s} {c['name']:16s} {s['mean']:4.1f}  {int(s['high']):3d}/{int(s['n'])}")


def review(scores, products, concepts, path):
    by_product = {pid: dict(zip(g["concept_id"], g["score"])) for pid, g in scores.groupby("product_id")}
    cards = []
    for p in products:
        if p["product_id"] not in by_product:
            continue
        s = by_product[p["product_id"]]
        imgs = "".join(f'<img src="{html.escape(os.path.relpath(common.DATASET / image, path.parent))}">'
                       for image in images(p))
        rows = "".join(f'<tr class="s{s[c["id"]]}"><td>{c["name"]}</td><td>{s[c["id"]]}</td></tr>'
                       for c in sorted((c for c in concepts if c["id"] in s), key=lambda c: -s[c["id"]]))
        cards.append(f'<div class="card"><div>{imgs}</div><h3>{html.escape(p["brand"])} – {html.escape(p["name"])}'
                     f'</h3><p>{html.escape(p["description"])}</p><table>{rows}</table></div>')
    style = ("body{font:14px sans-serif;margin:16px}.card{border:1px solid #ccc;padding:12px;margin:12px 0}"
             "img{width:200px;margin-right:8px}table{border-collapse:collapse}td{padding:1px 8px}"
             + "".join(f".s{i}{{background:hsl(140,60%,{100 - 5 * i}%)}}" for i in range(11)))
    path.write_text(f"<!doctype html><meta charset=utf-8><title>Concept scores</title><style>{style}</style>"
                      + "".join(cards), encoding="utf-8")
    print(f"{len(cards)} products -> {path.relative_to(common.REPO)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--category", help="only this category, e.g. Dresses")
    ap.add_argument("--concepts", help="comma-separated concept ids; default all from concepts.yaml")
    ap.add_argument("--limit", type=int, help="score at most this many products now")
    ap.add_argument("--thinking", default="MINIMAL", choices=["NONE", "MINIMAL", "LOW", "MEDIUM"])
    ap.add_argument("--execute", action="store_true", help="make the paid calls")
    ap.add_argument("--batch", action="store_true", help="through Vertex AI batch prediction, at half the price")
    ap.add_argument("--bucket", help="Cloud Storage bucket the Vertex service agent can read (--batch)")
    ap.add_argument("--prefix", default="concept-scores", help="folder of the batch jobs in the bucket")
    ap.add_argument("--image-prefix", default="photos", help="folder of the uploaded photos, shared by the scripts")
    ap.add_argument("--chunk", type=int, default=1500, help="requests per batch job")
    ap.add_argument("--poll-seconds", type=int, default=30)
    ap.add_argument("--budget-usd", type=float, default=0.25, help="total for the log, earlier runs included")
    ap.add_argument("--log", default=MAIN_LOG, help="log name in data/concept_scores/; only the main log updates the "
                                                    "parquet")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--review", action="store_true", help="write an HTML page with images and scores")
    ap.add_argument("--index", type=Path, default=common.DATA, help="search index folder built by prepare.py")
    ap.add_argument("--skip-log", action="append", default=[],
                    help="also skip (product, concept) pairs scored in this log of data/concept_scores/ (repeatable)")
    args = ap.parse_args()
    if not re.fullmatch(r"[a-z0-9_-]+", args.log):
        ap.error("--log: lowercase letters, digits, _ and - only")
    log_path = DATA / f"{args.log}.jsonl"

    concepts = load_concepts()
    if args.concepts:
        wanted = args.concepts.split(",")
        if set(wanted) - {c["id"] for c in concepts}:
            raise SystemExit(f"unknown concepts: {sorted(set(wanted) - {c['id'] for c in concepts})}")
        concepts = [c for c in concepts if c["id"] in wanted]
    products, _ = common.load_index(args.index)
    if args.category:
        if args.category not in {p["category"] for p in products}:
            raise SystemExit(f"no products in category {args.category!r}")
        products = [p for p in products if p["category"] == args.category]
    products.sort(key=lambda p: p["product_id"])
    random.Random(0).shuffle(products)
    without_images = [p["product_id"] for p in products if images(p) is None]
    if without_images:
        print(f"skipped, no {' or '.join(POSES)} image: {without_images}")
        products = [p for p in products if images(p) is not None]

    log = vertex.read_log(log_path)
    earlier = log + [x for name in args.skip_log for x in vertex.read_log(DATA / f"{name}.jsonl")]
    scored = {(r["product_id"], cid) for r in earlier for cid in (r.get("scores") or {})}
    tasks = [(p, [c for c in concepts if (p["product_id"], c["id"]) not in scored]) for p in products]
    tasks = [(p, cs) for p, cs in tasks if cs][:args.limit]
    version, spent = prompt_version(args.thinking), sum(r["cost_usd"] for r in log)
    pending = batch.pending(DATA / f"batch_{args.log}") if args.batch else set()
    costs = [estimated_cost(p, cs, args.thinking) / (2 if args.batch else 1) for p, cs in tasks]
    new = sum(c for (p, _), c in zip(tasks, costs) if p["product_id"] not in pending)
    kind = "batch requests" if args.batch else "calls"
    print(f"{len(products)} products, {len(concepts)} concepts, {len(tasks)} {kind} now (up to ${new:.2f}, "
          f"{len(pending)} in earlier batch jobs); prompt version {version}, thinking {args.thinking}; "
          f"log {log_path.name}, spent so far ${spent:.4f}, budget ${args.budget_usd:.2f}")

    if tasks and not args.execute:
        p, cs = tasks[0]
        print(f"\nFirst request ({p['product_id']}), images {images(p)}:\n\n{user_text(p, cs)}")
        print("\nadd --execute to make the calls")
    elif tasks and args.batch:
        if not args.bucket:
            ap.error("--batch needs --bucket")
        if spent + new > args.budget_usd:
            raise SystemExit(f"estimate ${spent + new:.2f} with earlier runs is over --budget-usd {args.budget_usd}")
        run_batch(tasks, version, args, log_path)
    elif tasks:
        run(tasks, costs, version, spent, args, log_path)
    log = vertex.read_log(log_path)
    if log:
        scores = to_frame(log)
        if args.log == MAIN_LOG:
            scores.to_parquet(SCORES, index=False)
        summary(scores, products, concepts)
        if args.review:
            review(scores, products, concepts, DATA / f"{args.log}_review.html")


def run(tasks, costs, version, spent, args, log_path):
    def work(task, client):
        p, concepts = task
        ids = [c["id"] for c in concepts]
        try:
            response = client(body(p, concepts, args.thinking), timeout=120)
        except Exception as e:
            return record_for(p, ids, version, args.thinking, error=e)
        return record_for(p, ids, version, args.thinking, response)

    DATA.mkdir(parents=True, exist_ok=True)
    vertex.run(tasks, costs, work, log_path, args.budget_usd, spent, args.workers)


def run_batch(tasks, version, args, log_path):
    """The concepts asked of a product are read back from its request, the ids its response schema requires."""
    wanted = {p["product_id"]: concepts for p, concepts in tasks}

    def record(p, response, request):
        ids = request["generationConfig"]["responseSchema"]["required"]
        return record_for(p, ids, version, args.thinking, response)

    DATA.mkdir(parents=True, exist_ok=True)
    batch.run([p for p, _ in tasks], folder=DATA / f"batch_{args.log}", log_path=log_path, bucket=args.bucket,
              prefix=args.prefix, image_prefix=args.image_prefix, display=f"concept-scores-{args.log}",
              paths=images, request=lambda p, uri: body(p, wanted[p["product_id"]], args.thinking, uri),
              record=record, chunk=args.chunk, poll_seconds=args.poll_seconds)


if __name__ == "__main__":
    main()
