"""SQLite database of the catalog, queried by the filters: the products and their feature values."""
import sqlite3

import conditions

FILE = "catalog.sqlite"
SCHEMA = """
create table products (
    product_id text primary key,
    name text not null,
    brand text not null collate nocase,
    section text not null collate nocase,
    category text not null collate nocase,
    price real
);
create table product_features (
    product_id text not null references products,
    feature text not null,
    value text not null collate nocase,
    primary key (product_id, feature, value)
) without rowid;
create index products_by_value on product_features (feature, value);
"""


def feature_values(p):
    """(feature, value) pairs of a product; a composition gives its materials."""
    features = dict(p["features"], gender=p["features"].get("gender") or p.get("gender"))
    for feature, value in features.items():
        for v in value if isinstance(value, (list, dict)) else [value]:
            if v is not None:
                yield feature, str(v)


def create(products, path=":memory:"):
    db = sqlite3.connect(path, check_same_thread=False)
    db.executescript(SCHEMA)
    with db:
        db.executemany("insert into products values (?, ?, ?, ?, ?, ?)",
                       [(p["product_id"], p.get("name") or "", p.get("brand") or "", p["section"], p["category"],
                         conditions.product_price(p)) for p in products])
        db.executemany("insert into product_features values (?, ?, ?)",
                       [(p["product_id"], *pair) for p in products for pair in feature_values(p)])
    return db


def connect(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)


def filter_products(tree, db):
    """Ids of the products meeting the condition."""
    where, params = conditions.to_sql(tree)
    return {pid for pid, in db.execute(f"select product_id from products where {where}", params)}
