"""Embeddings of the description and of the front photo of every ready product; a rerun embeds what is new or changed.

    python ranking/offline/product_embeddings.py [--execute]
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "ranking"), str(ROOT / "product_search")]
import common
from prepare import build_index
import vertex

MODEL, DIM = "gemini-embedding-2", 3072
USD_PER_MILLION = dict(text=0.20, image=0.45)
IMAGE_TOKENS = 258
SAVE_EVERY = 4000


def content(p, modality):
    """What is embedded: the description without any prefix, or the bytes of the original front photo."""
    if modality == "text":
        return p["description"].encode()
    return (common.DATASET / next(path for path in p["images"] if "id_gridfs_1." in path)).read_bytes()


def stored(modality, hashes):
    """The saved embeddings whose input has not changed."""
    path = common.EMBEDDINGS / f"{modality}.parquet"
    if not path.exists():
        return {}
    d = pd.read_parquet(path, columns=["product_id", "embedding", "input_sha256"])
    return {pid: np.asarray(v, np.float32) for pid, v, sha in zip(d["product_id"], d["embedding"], d["input_sha256"])
            if hashes.get(pid) == sha}


def save(modality, vectors, hashes):
    ids = [pid for pid in hashes if pid in vectors]
    values = pa.array(np.concatenate([vectors[pid] for pid in ids]))
    path = common.EMBEDDINGS / f"{modality}.parquet"
    part = path.with_suffix(".part")
    pq.write_table(pa.table({"product_id": ids, "embedding": pa.FixedSizeListArray.from_arrays(values, DIM),
                             "input_sha256": [hashes[pid] for pid in ids]}), part, compression="zstd")
    part.replace(path)


def embedder():
    http, project = vertex.session()
    url = (f"https://aiplatform.googleapis.com/v1/projects/{project}/locations/global/publishers/google/models/"
           f"{MODEL}:embedContent")

    def embed(p, modality):
        """-> (normalized vector, tokens), or the error of the call."""
        data = content(p, modality)
        part = {"text": data.decode()} if modality == "text" else \
            {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(data).decode()}}

        def post():
            r = http.post(url, json={"content": {"parts": [part]}, "outputDimensionality": DIM}, timeout=120)
            if not r.ok:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
            return r.json()

        try:
            response = vertex.retry(post, attempts=6)
            v = np.asarray(response["embedding"]["values"], np.float32)
            return v / np.linalg.norm(v), response.get("usageMetadata", {}).get("promptTokenCount", 0)
        except Exception as e:
            return e
    return embed


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--execute", action="store_true", help="make the paid calls")
    ap.add_argument("--limit", type=int, help="embed at most this many descriptions and photos now")
    ap.add_argument("--budget-usd", type=float, default=0.05)
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()

    products = build_index(common.load_features([common.FEATURES])).to_dict("records")
    work, estimate = {}, 0.0
    for modality, rate in USD_PER_MILLION.items():
        with ThreadPoolExecutor(8) as pool:
            digests = pool.map(lambda p: hashlib.sha256(content(p, modality)).hexdigest(), products)
            hashes = {p["product_id"]: h for p, h in zip(products, digests)}
        vectors = stored(modality, hashes)
        todo = [p for p in products if p["product_id"] not in vectors][:args.limit]
        tokens = sum(len(p["description"]) / 4 for p in todo) if modality == "text" else len(todo) * IMAGE_TOKENS
        cost = tokens * rate / 1e6
        print(f"{modality}: {len(products)} products, {len(vectors)} embedded, {len(todo)} to embed (about ${cost:.2f})")
        work[modality], estimate = (hashes, vectors, todo), estimate + cost
    if not args.execute or not any(todo for _, _, todo in work.values()):
        return
    if estimate > args.budget_usd:
        raise SystemExit(f"estimate ${estimate:.2f} is over --budget-usd {args.budget_usd}")

    embed = embedder()
    common.EMBEDDINGS.mkdir(parents=True, exist_ok=True)
    for modality, (hashes, vectors, todo) in work.items():
        errors, tokens = 0, 0
        for k in range(0, len(todo), SAVE_EVERY):
            part = todo[k:k + SAVE_EVERY]
            with ThreadPoolExecutor(args.workers) as pool:
                for p, result in zip(part, pool.map(lambda p: embed(p, modality), part)):
                    if isinstance(result, Exception):
                        errors += 1
                        print(f"error: {p['product_id']} {type(result).__name__}: {str(result)[:200]}", flush=True)
                    else:
                        vectors[p["product_id"]] = result[0]
                        tokens += result[1]
            save(modality, vectors, hashes)
            print(f"{modality}: {k + len(part)}/{len(todo)}, {errors} errors, "
                  f"${tokens * USD_PER_MILLION[modality] / 1e6:.3f}", flush=True)
    manifest = dict(model=MODEL, output_dimensionality=DIM, text_input="description only, no prefix",
                    image_input="original front photo, PNG", normalization="L2",
                    counts={modality: len(vectors) for modality, (_, vectors, _) in work.items()})
    (common.EMBEDDINGS / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
