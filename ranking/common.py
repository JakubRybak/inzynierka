"""Paths, feature-file loader, product embeddings and the query embedder."""
import csv
from concurrent.futures import ThreadPoolExecutor
import json
import random
import sqlite3
import time
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
RANKING_DATA = REPO / "ranking" / "data"
DATA = REPO / "product_search" / "data"
DATASET = REPO / "data/processed/fashiongen"
FEATURES = REPO / "feature_extraction/results/runs/fashiongen_full/products.parquet"
EMBEDDINGS = RANKING_DATA / "product_embeddings"
CATALOG = "catalog.sqlite"
META = "meta.json"
FEATURE_VECTORS = "feature_embeddings.npz"
CONCEPT_PREFIX = "concept__"
JSON_COLUMNS = ["features", "feature_metadata", "exclusion_reasons"]
EXCLUDED_PRODUCTS = RANKING_DATA / "excluded_products.csv"


def catalog_rows(dataset):
    """Product rows of the Fashion-Gen catalog (products.csv of dataset_preparation)."""
    with (Path(dataset) / "products.csv").open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def repo_relative(path):
    """The path relative to the repository when it is inside it, so that meta.json in git names no local folder."""
    path = Path(path).resolve()
    return str(path.relative_to(REPO)) if path.is_relative_to(REPO) else str(path)


def excluded_product_ids():
    return set(pd.read_csv(EXCLUDED_PRODUCTS, dtype=str)["product_id"])


def exclude_products(products):
    return products.loc[~products["product_id"].astype(str).isin(excluded_product_ids())].copy()


def _from_json(v):
    if isinstance(v, str):
        return json.loads(v) if v.strip() else None
    return v


def load_features(paths):
    """Extraction output (.csv, .parquet or .jsonl) -> DataFrame."""
    parts = []
    for path in map(Path, paths):
        if path.suffix == ".parquet":
            d = pd.read_parquet(path)
        elif path.suffix == ".jsonl":
            d = pd.read_json(path, lines=True, dtype={"product_id": str})
        elif path.suffix == ".csv":
            d = pd.read_csv(path, dtype={"product_id": str}, keep_default_na=False)
        else:
            raise ValueError(f"Unsupported format: {path}")
        for k in JSON_COLUMNS:
            if k in d:
                d[k] = d[k].map(_from_json)
        parts.append(d)
    d = pd.concat(parts, ignore_index=True)
    d["product_id"] = d["product_id"].astype(str)
    if d["product_id"].duplicated().any():
        raise ValueError(f"Duplicate product_id: {d.loc[d.product_id.duplicated(), 'product_id'].head().tolist()}")
    missing = {"product_id", "section", "category", "features", "status"} - set(d.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    d["features"] = d["features"].map(lambda f: f if isinstance(f, dict) else {})
    return d


def load_embeddings(directory=EMBEDDINGS):
    """-> (manifest, {product_id: description vector}, {product_id: image vector})."""
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    vectors = []
    for name in ("text.parquet", "image.parquet"):
        d = pd.read_parquet(directory / name, columns=["product_id", "embedding"])
        vectors.append({str(i): np.asarray(v, np.float32) for i, v in zip(d["product_id"], d["embedding"])})
    return manifest, *vectors


def embed_texts(ids, texts, embed, path, workers=16):
    """Embeddings of texts (plain, no prefix) kept in path with their ids and texts; only a new or changed text is
    embedded (one API call each). -> number of new calls."""
    known = {}
    if path.exists():
        stored = np.load(path)
        known = {(i, t): v for i, t, v in zip(stored["ids"].tolist(), stored["texts"].tolist(), stored["vectors"])}
    missing = [(i, t) for i, t in zip(ids, texts) if (i, t) not in known]
    with ThreadPoolExecutor(workers) as pool:
        known.update(zip(missing, pool.map(lambda it: embed(it[1]), missing)))
    vectors = normalize(np.stack([np.asarray(known[i, t], np.float32) for i, t in zip(ids, texts)]))
    np.savez(path, ids=np.array(ids), texts=np.array(texts), vectors=vectors)
    return len(missing)


def query_text(q):
    return f"task: search result | query: {q}"


def normalize(v):
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-12)


class QueryEmbedder:
    def __init__(self, model, dim):
        from google import genai
        self.model, self.dim = model, dim
        self.client = genai.Client()

    def __call__(self, text):
        from google.genai import types
        cfg = types.EmbedContentConfig(output_dimensionality=self.dim)
        for attempt in range(3):
            try:
                r = self.client.models.embed_content(model=self.model, contents=[text], config=cfg)
                return np.array(r.embeddings[0].values, dtype=np.float32)
            except Exception as e:
                last = e
                if isinstance(e, httpx.TransportError) or \
                        any(s in str(e) for s in ("429", "RESOURCE_EXHAUSTED", "500", "503", "UNAVAILABLE")):
                    time.sleep(0.5 * 2 ** attempt + random.random() / 4)
                    continue
                raise
        raise last


def load_index(folder=DATA):
    """The products of the catalog database with their concept scores as concept__<id>, and the metadata."""
    folder = Path(folder)
    if not (folder / CATALOG).is_file():
        raise FileNotFoundError(f"{folder / CATALOG} not found, run prepare.py first")
    db = sqlite3.connect(f"file:{folder / CATALOG}?mode=ro", uri=True)
    d = exclude_products(pd.read_sql("select * from products order by rowid", db))
    scores = db.execute("select product_id, concept, score from product_concepts").fetchall()
    db.close()
    for k in ("features", "images"):
        d[k] = d[k].map(json.loads)
    meta = json.loads((folder / META).read_text(encoding="utf-8"))
    for info, key in ((meta, "dataset"), (meta, "embeddings"), (meta.get("concepts"), "yaml"),
                      (meta.get("concepts"), "scores")):
        if info and key in info:
            info[key] = str(REPO / info[key])
    meta["products"] = len(d)
    meta["categories"] = d["category"].value_counts().to_dict()
    products = d.to_dict("records")
    by_id = {p["product_id"]: p for p in products}
    for pid, concept, score in scores:
        if pid in by_id:
            by_id[pid][CONCEPT_PREFIX + concept] = score
    return products, meta
