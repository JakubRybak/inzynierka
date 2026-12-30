"""SQLite database of the catalog: the products, their feature values for the filters and their concept scores."""
import json
import sqlite3

import conditions

TEXTS = ("gender", "season", "original_section", "original_category", "source_split", "composition", "description")
SCHEMA = """
create table products (
    product_id text primary key,
    name text not null,
    brand text not null collate nocase,
    section text not null collate nocase,
    category text not null collate nocase,
    price real,
    gender text,
    season text,
    original_section text,
    original_category text,
    source_split text,
    composition text,
    description text,
    features text not null,  -- JSON
    images text not null  -- JSON
);
create table product_features (
    product_id text not null references products,
    feature text not null,
    value text not null collate nocase,
    primary key (product_id, feature, value)
) without rowid;
create index products_by_value on product_features (feature, value);
create table product_concepts (
    product_id text not null references products,
    concept text not null,
    score real not null,
    primary key (product_id, concept)
) without rowid;
"""


def feature_values(p):
    """(feature, value) pairs of a product; a composition gives its materials."""
    features = dict(p["features"], gender=p["features"].get("gender") or p.get("gender"))
    for feature, value in features.items():
        for v in value if isinstance(value, (list, dict)) else [value]:
            if v is not None:
                yield feature, str(v)


def create(products, path=":memory:", concept_scores=()):
    """concept_scores: (product_id, concept, score) rows."""
    db = sqlite3.connect(path, check_same_thread=False)
    db.executescript(SCHEMA)
    with db:
        db.executemany(f"insert into products values ({', '.join('?' * (8 + len(TEXTS)))})",
                       [(p["product_id"], p.get("name") or "", p.get("brand") or "", p["section"], p["category"],
                         conditions.product_price(p), *(p.get(k) for k in TEXTS),
                         json.dumps(p["features"], ensure_ascii=False, sort_keys=True),
                         json.dumps(p.get("images") or [])) for p in products])
        db.executemany("insert into product_features values (?, ?, ?)",
                       [(p["product_id"], *pair) for p in products for pair in feature_values(p)])
        db.executemany("insert into product_concepts values (?, ?, ?)", concept_scores)
    return db


def connect(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)


def filter_products(tree, db):
    """Ids of the products meeting the condition."""
    where, params = conditions.to_sql(tree)
    return {pid for pid, in db.execute(f"select product_id from products where {where}", params)}
