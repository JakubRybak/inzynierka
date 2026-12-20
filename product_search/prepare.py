"""Builds the search index, the catalog database and the embeddings of the ranking in data/; only what is new is embedded.

    python product_search/prepare.py
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ranking"))
import bank
import colours
import common
import concepts
import database
import details
import feature_text
import jev_reranker


def build_index(features):
    """The ready products with their catalog data and photo paths."""
    ready = common.exclude_products(features[features["status"] == "ready"])
    catalog = pd.read_csv(common.DATASET / "products.csv", dtype={"product_id": str})
    photos = pd.read_csv(common.DATASET / "images.csv", dtype={"product_id": str})
    d = ready[["product_id", "section", "category", "status", "features"]].merge(
        catalog.drop(columns=["section", "category"]), on="product_id", how="left", validate="one_to_one")
    unknown = d.loc[d["name"].isna(), "product_id"].tolist()
    if unknown:
        raise ValueError(f"{len(unknown)} products are not in the catalog, e.g. {unknown[:3]}")
    d["images"] = d["product_id"].map(photos.groupby("product_id")["image_path"].agg(list))
    return d.sort_values(["category", "product_id"]).reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--features", nargs="+", default=[common.FEATURES], type=Path, help=".csv, .parquet or .jsonl")
    ap.add_argument("--embeddings", type=Path, default=common.EMBEDDINGS)
    ap.add_argument("--output", type=Path, default=common.DATA)
    args = ap.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)

    features = common.load_features(args.features)
    d = build_index(features)
    print(f"Products: {len(d)} of {len(features)} are ready and not excluded")
    manifest, text, image = common.load_embeddings(args.embeddings)
    missing = [i for i in d["product_id"] if i not in text or i not in image]
    if missing:
        sys.exit(f"No embeddings for {len(missing)} products, e.g. {missing[:3]}")
    embedder = common.QueryEmbedder(manifest["model"], manifest["output_dimensionality"])

    stored = pd.read_parquet(output / concepts.FILE) if (output / concepts.FILE).exists() else None
    d, rows, scored, partial = concepts.build(d, concepts.load_list(), pd.read_parquet(concepts.SCORES), stored,
                                              lambda name: embedder(common.query_text(name)))
    rows.to_parquet(output / concepts.FILE, index=False)
    print(f"Concepts: {len(rows)}" + "".join(f"; {c}: only {a} of {b} scored" for c, (a, b) in partial.items()))

    d.assign(features=d["features"].map(lambda f: json.dumps(f, ensure_ascii=False, sort_keys=True)),
             images=d["images"].map(json.dumps)).to_parquet(output / common.INDEX, index=False)
    meta = dict(created=datetime.now().isoformat(timespec="seconds"),
                features=[common.repo_relative(p) for p in args.features],
                dataset=common.repo_relative(common.DATASET), embeddings=common.repo_relative(args.embeddings),
                model=manifest["model"], dim=manifest["output_dimensionality"],
                products=len(d), categories=d["category"].value_counts().to_dict(),
                concepts=dict(yaml=common.repo_relative(concepts.CONCEPTS_YAML),
                              yaml_sha256=concepts.file_hash(concepts.CONCEPTS_YAML),
                              scores=common.repo_relative(concepts.SCORES),
                              scores_sha256=concepts.file_hash(concepts.SCORES), scored=scored))
    (output / common.META).write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Index: {output / common.INDEX}")

    products, _ = common.load_index(output)
    (output / database.FILE).unlink(missing_ok=True)
    database.create(products, output / database.FILE).close()
    print(f"Database: {output / database.FILE}")

    vectors, new = bank.embed_bank(bank.load_rows(), embedder, output)
    print(f"Phrase bank: {len(vectors)} phrases ({new} new)")
    names = list(pd.read_parquet(colours.NAMES)["name"])
    print(f"Colour names: {len(names)} ({colours.embed_names(names, embedder, output)} new)")
    names = details.names(pd.read_parquet(details.PRODUCTS))
    print(f"Detail names: {len(names)} ({details.embed_names(names, embedder, output)} new)")
    new = common.embed_texts([p["product_id"] for p in products], [feature_text.feature_text(p) for p in products],
                             embedder, output / common.FEATURE_VECTORS)
    print(f"Feature texts: {len(products)} ({new} new)")
    made = jev_reranker.prepare_photos(products, common.DATASET, output / jev_reranker.PHOTO_CACHE.name)
    print(f"Jev photos: {made} new")


if __name__ == "__main__":
    main()
