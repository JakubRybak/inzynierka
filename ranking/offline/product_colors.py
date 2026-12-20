"""Colours of every product from its name and main photo, given by Gemini.

    python ranking/offline/product_colors.py --sample 50 --log pilot [--execute]
    python ranking/offline/product_colors.py --batch --bucket <bucket> --execute   # all products, Batch API
"""
import argparse
import base64
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import random
import re
import sys

import pandas as pd

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
import batch
import common
import vertex

HERE = Path(__file__).resolve().parent
SYSTEM = HERE / "prompts/color_system.txt"
DATA = common.DATA / "product_colors"
MAIN_LOG = "colors"
OUTPUT = common.RANKING_DATA / "product_colors.parquet"
NAMES = common.RANKING_DATA / "color_names.parquet"
NAMES_LOG = DATA / "names.jsonl"
NAME_CHECK = """For each name below, which describes the colour of a clothing product, say whether it is a colour name: a hue
or a shade, possibly with a lightness or tone ("light blue", "dusty rose", "light wash blue", "burgundy", "metallic
silver", "neon green", "heather grey"). Answer false when the name describes a pattern, a print, a texture, a material,
a finish other than a colour, or an object ("leopard print", "camo", "grey knit", "distressed white", "sheer white",
"strawberry"). Answer for every name, in the given order."""
FAMILIES = ["Black", "White", "Grey", "Blue", "Red", "Green", "Pink", "Beige", "Brown", "Yellow", "Orange", "Purple"]
THINKING = "MINIMAL"
HEX = re.compile(r"#[0-9A-Fa-f]{6}")


def schema():
    colour = {"type": "OBJECT", "required": ["name", "family", "hex", "share"],
              "propertyOrdering": ["name", "family", "hex", "share"],
              "properties": {"name": {"type": "STRING"}, "family": {"type": "STRING", "enum": FAMILIES},
                             "hex": {"type": "STRING"}, "share": {"type": "NUMBER", "minimum": 0, "maximum": 1}}}
    return {"type": "OBJECT", "required": ["colors"],
            "properties": {"colors": {"type": "ARRAY", "minItems": 1, "maxItems": 3, "items": colour}}}


def prompt_version():
    blob = json.dumps(dict(model=vertex.MODEL, thinking=THINKING, schema=schema()), sort_keys=True)
    return hashlib.sha256((blob + SYSTEM.read_text(encoding="utf-8")).encode()).hexdigest()[:12]


def main_image(p):
    return next((path for path in p["images"] if "id_gridfs_1." in path), p["images"][0] if p["images"] else None)


def user_text(p):
    return f"Category: {p['category']}\nProduct name: {html.unescape(p['name'])}"


def body(p, file_uri=None):
    image = {"fileData": {"mimeType": "image/png", "fileUri": file_uri}} if file_uri else \
        {"inlineData": {"mimeType": "image/png",
                        "data": base64.b64encode((common.DATASET / main_image(p)).read_bytes()).decode()}}
    config = {"temperature": 0, "maxOutputTokens": 1024, "mediaResolution": "MEDIA_RESOLUTION_MEDIUM",
              "responseMimeType": "application/json", "responseSchema": schema(),
              "thinkingConfig": {"thinkingLevel": THINKING}}
    return {"systemInstruction": {"parts": [{"text": SYSTEM.read_text(encoding="utf-8")}]},
            "contents": [{"role": "user", "parts": [{"text": user_text(p)}, image]}],
            "generationConfig": config}


def parse_colors(response):
    colors = json.loads(vertex.response_text(response))["colors"]
    for c in colors:
        c["hex"] = "#" + c["hex"].strip().lstrip("#")
    if not colors or not all(HEX.fullmatch(c["hex"]) and c["family"] in FAMILIES for c in colors):
        raise ValueError(f"invalid colours: {colors}")
    total = sum(max(c["share"], 0) for c in colors) or 1
    return [dict(name=c["name"].strip().lower(), family=c["family"], hex=c["hex"].upper(),
                 share=round(max(c["share"], 0) / total, 3)) for c in colors]


def lab(hex_value):
    """CIELAB (L*, a*, b*) of an sRGB hex colour, D65, in plain floats: with colours.lab the last digits differ and
    a name of two equally near colours can get the other hex than in color_names.parquet."""
    rgb = [int(hex_value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    xyz = ((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047, 0.2126 * r + 0.7152 * g + 0.0722 * b,
           (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883)
    fx, fy, fz = [t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116 for t in xyz]
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def name_key(name):
    return " ".join(name.replace("-", " ").lower().split())


def name_table(frame):
    """Every colour name of the products: the hex nearest the mean colour in Lab, the commonest family, products."""
    rows = []
    for key, g in frame.assign(key=frame["name"].map(name_key)).groupby("key"):
        points = [lab(h) for h in g["hex"]]
        centre = [sum(c) / len(points) for c in zip(*points)]
        nearest = min(range(len(points)), key=lambda i: sum((a - b) ** 2 for a, b in zip(points[i], centre)))
        rows.append(dict(name=key, hex=g["hex"].iloc[nearest], family=g["family"].mode()[0],
                         products=g["product_id"].nunique()))
    return pd.DataFrame(rows)


def check_names(names, budget):
    """-> {name: is a colour name}, asking Gemini only about names not in the log yet."""
    v = hashlib.sha256((NAME_CHECK + vertex.MODEL).encode()).hexdigest()[:12]
    done = {x["name"]: x["colour"] for r in vertex.read_log(NAMES_LOG) if r.get("prompt_version") == v
            for x in r["items"]}
    todo = [n for n in names if n not in done]
    tasks = [dict(id=f"names-{k}", names=todo[k:k + 100]) for k in range(0, len(todo), 100)]
    costs = [vertex.estimate(len(NAME_CHECK) + 25 * len(t["names"]), 15 * len(t["names"])) for t in tasks]
    print(f"colour names: {len(names)}, {len(todo)} to check in {len(tasks)} calls (up to ${sum(costs):.4f})")
    if tasks:
        item = {"type": "OBJECT", "required": ["name", "colour"],
                "properties": {"name": {"type": "STRING"}, "colour": {"type": "BOOLEAN"}}}

        def work(task, client):
            text = "Names:\n" + "\n".join(f"{i + 1}. {n}" for i, n in enumerate(task["names"]))
            response = client({"systemInstruction": {"parts": [{"text": NAME_CHECK}]},
                               "contents": [{"role": "user", "parts": [{"text": text}]}],
                               "generationConfig": {"temperature": 0, "maxOutputTokens": 8192,
                                                    "responseMimeType": "application/json",
                                                    "responseSchema": {"type": "OBJECT", "required": ["results"],
                                                                       "properties": {"results": {"type": "ARRAY", "items": item}}},
                                                    "thinkingConfig": {"thinkingLevel": THINKING}}})
            results = json.loads(vertex.response_text(response))["results"]
            if len(results) != len(task["names"]):
                raise ValueError(f"{len(results)} results for {len(task['names'])} names")
            return dict(id=task["id"], prompt_version=v, items=[dict(name=n, colour=bool(r["colour"]))
                                                                 for n, r in zip(task["names"], results)],
                        usage=response.get("usageMetadata", {}))
        vertex.run(tasks, costs, work, NAMES_LOG, budget + vertex.spent_in(NAMES_LOG), vertex.spent_in(NAMES_LOG))
        done = {x["name"]: x["colour"] for r in vertex.read_log(NAMES_LOG) if r.get("prompt_version") == v
                for x in r["items"]}
    return done


def stratified(products, n, seed=0):
    """n products spread over the categories: shuffled within each category, taken in turns."""
    by_category = defaultdict(list)
    for p in sorted(products, key=lambda p: p["product_id"]):
        by_category[p["category"]].append(p)
    rng = random.Random(seed)
    for group in by_category.values():
        rng.shuffle(group)
    out, k = [], 0
    while len(out) < n and any(k < len(g) for g in by_category.values()):
        out += [g[k] for g in by_category.values() if k < len(g)][:n - len(out)]
        k += 1
    return out


def to_frame(log):
    rows = {}
    for r in log:
        if r.get("colors"):
            rows[r["product_id"]] = [dict(product_id=r["product_id"], rank=i, **c, model=r["model"],
                                          prompt_version=r["prompt_version"]) for i, c in enumerate(r["colors"])]
    return pd.DataFrame([row for group in rows.values() for row in group])


def review(log, products, path):
    by_id = {p["product_id"]: p for p in products}
    cards = []
    for r in log:
        p = by_id.get(r["product_id"])
        if p is None or not r.get("colors"):
            continue
        image = base64.b64encode((common.DATASET / main_image(p)).read_bytes()).decode()
        chips = "".join(f'<div class="chip"><span style="background:{c["hex"]}"></span>{html.escape(c["name"])} · '
                        f'{c["family"]} · {c["hex"]} · L {lab(c["hex"])[0]:.0f} · {c["share"]:.0%}</div>'
                        for c in r["colors"])
        cards.append(f'<div class="card"><img src="data:image/png;base64,{image}"><div><b>{html.escape(html.unescape(p["name"]))}'
                     f'</b><br><small>{html.escape(p["category"])} · features: '
                     f'{html.escape(", ".join(p["features"].get("colors") or []))}</small>{chips}</div></div>')
    style = ("body{font:14px sans-serif;margin:16px;background:#fff;color:#111}.card{display:flex;gap:16px;border:1px "
             "solid #ccc;padding:10px;margin:10px 0}img{width:180px}.chip{margin-top:8px}.chip span{display:inline-block;"
             "width:44px;height:22px;border:1px solid #999;vertical-align:middle;margin-right:8px}")
    path.write_text(f"<!doctype html><meta charset=utf-8><title>Product colours</title><style>{style}</style>"
                    + "".join(cards), encoding="utf-8")
    print(f"{len(cards)} products -> {path}")


def record_for(p, version, response):
    return dict(id=p["product_id"], product_id=p["product_id"], category=p["category"], name=p["name"],
                image=main_image(p), model=vertex.MODEL, thinking=THINKING, prompt_version=version,
                at=datetime.now(timezone.utc).isoformat(timespec="seconds"), usage=response.get("usageMetadata", {}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample", type=int, help="only N products, spread over the categories")
    ap.add_argument("--log", default=MAIN_LOG, help="log name in data/product_colors/; only the main log writes the parquet")
    ap.add_argument("--execute", action="store_true", help="make the paid calls")
    ap.add_argument("--budget-usd", type=float, default=0.05, help="total for the log, earlier runs included")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--review", action="store_true", help="write an HTML page with photos and colours")
    ap.add_argument("--batch", action="store_true", help="use Vertex AI batch prediction (half price)")
    ap.add_argument("--bucket", help="Cloud Storage bucket the Vertex service agent can read (--batch)")
    ap.add_argument("--prefix", default="product-colors", help="folder of the batch jobs in the bucket")
    ap.add_argument("--image-prefix", default="photos", help="folder of the uploaded photos, shared by the scripts")
    ap.add_argument("--chunk", type=int, default=1500, help="requests per batch job")
    ap.add_argument("--poll-seconds", type=int, default=30)
    args = ap.parse_args()

    products, _ = common.load_index()
    products = [p for p in products if main_image(p)]
    chosen = stratified(products, args.sample) if args.sample else products
    log_path = DATA / f"{args.log}.jsonl"
    done = {r["product_id"] for r in vertex.read_log(log_path) if r.get("colors")}
    tasks = [dict(id=p["product_id"], product=p) for p in chosen if p["product_id"] not in done]
    system = len(SYSTEM.read_text(encoding="utf-8"))
    costs = [vertex.estimate(system + len(user_text(t["product"])) + 600, 150, images=1) for t in tasks]
    spent = vertex.spent_in(log_path)
    if args.batch:
        costs = [c / 2 for c in costs]
    print(f"{len(chosen)} products, {len(tasks)} {'batch requests' if args.batch else 'calls'} now (up to "
          f"${sum(costs):.3f}); prompt version {prompt_version()}; log {log_path.name}, spent so far ${spent:.4f}, "
          f"budget ${args.budget_usd:.2f}")
    if args.execute and args.batch:
        if not args.bucket:
            ap.error("--batch needs --bucket")
        if spent + sum(costs) > args.budget_usd:
            raise SystemExit(f"estimate ${spent + sum(costs):.2f} with earlier runs is over --budget-usd {args.budget_usd}")
        version = prompt_version()

        def record(p, response, request):
            out = record_for(p, version, response)
            try:
                out["colors"] = parse_colors(response)
            except Exception as e:
                out["error"] = f"{type(e).__name__}: {str(e)[:300]}"
            return out

        DATA.mkdir(parents=True, exist_ok=True)
        batch.run([t["product"] for t in tasks], folder=DATA / f"batch_{args.log}", log_path=log_path,
                  bucket=args.bucket, prefix=args.prefix, image_prefix=args.image_prefix, display="product-colors",
                  paths=lambda p: [main_image(p)], request=lambda p, uri: body(p, uri(main_image(p))), record=record,
                  chunk=args.chunk, poll_seconds=args.poll_seconds)
    elif tasks and args.execute:
        version = prompt_version()

        def work(task, client):
            p = task["product"]
            response = client(body(p), timeout=120)
            record = record_for(p, version, response)
            record["colors"] = parse_colors(response)
            return record

        DATA.mkdir(parents=True, exist_ok=True)
        vertex.run(tasks, costs, work, log_path, args.budget_usd, spent, args.workers)
    log = vertex.read_log(log_path)
    if log and args.log == MAIN_LOG:
        frame = to_frame(log)
        frame.to_parquet(OUTPUT, index=False)
        names = name_table(frame)
        colour = check_names(sorted(names["name"]), 0.05) if args.execute else {}
        if colour and set(names["name"]) <= set(colour):
            kept = names[names["name"].map(lambda n: colour.get(n, False))]
            kept.sort_values("products", ascending=False).to_parquet(NAMES, index=False)
            print(f"{len(kept)} of {len(names)} names are colours -> {NAMES}; left out: "
                  f"{', '.join(sorted(set(names['name']) - set(kept['name'])))}")
    if log and args.review:
        review(log, products, DATA / f"{args.log}_review.html")


if __name__ == "__main__":
    main()
