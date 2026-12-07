"""
Shopper queries for the suggestions of the search bar, from AmazonQAC (Everaert, Patki, Zheng and Potts, EMNLP 2024
Industry Track; huggingface.co/datasets/amazon/AmazonQAC, CDLA-Permissive-2.0): real Amazon US searches of September
2023, each with its popularity, the number of times the search term was searched.

    python search_ui/offline/amazonqac.py extract --files 3   # two columns of the first training files, over HTTP
    python search_ui/offline/amazonqac.py build               # ranking_data/shopper_queries.parquet, shopper_words.parquet

extract reads only the search term and its popularity, keeps the terms that name one of the 22 categories (by the
category names of suggest.py) and writes them with their popularity to data/amazonqac/clothing_<n>.parquet; a search
term popular enough repeats in every file, so a few files hold nearly all of them. build keeps the terms the catalog can
answer: no prices or ages, sizes are cut from the text, then no fit groups, children, costumes or products outside the 22 categories
(shoes, socks, bags...), and only words the search knows (catalog text, feature values, phrase bank, brands), which
drops brands and characters the catalog does not have; singular and plural forms of one query are merged under the
most searched one, and only the queries searched at least MIN_POPULARITY times are kept. build also counts, over
every extracted term before any filter, how many searches have each word (WORDS): a word searched often is a word the
catalog lacks, one searched rarely next to a common word close to it is a typo (suggest.Suggester.closest).
"""
import argparse
from collections import defaultdict
from pathlib import Path
import re
import sys

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "core"), str(Path(__file__).resolve().parents[2] / "ranking")]
import bank  # noqa: E402
import common  # noqa: E402
import shopper_queries  # noqa: E402
import suggest  # noqa: E402

REPO_ID = "datasets/amazon/AmazonQAC"
FOLDER = common.DATA / "amazonqac"
OUT = common.SEARCH_UI / "suggestion_data/shopper_queries.parquet"
WORDS = common.SEARCH_UI / "suggestion_data/shopper_words.parquet"
WORD_MIN = 10  # searches with a word for it to be listed in WORDS
COLUMNS = ["final_search_term", "popularity"]
SIZES = re.compile(r"\b(size\s+\w+|sizes?|\d*x+l|xxs|xs|\d+x|\d+t|(extra|ex)[\s-]+(small|large)|small|medium|large)\b"
                   r"|(?<![\w/])\d{1,2}(?![\w/])")
# prices in Amazon dollars ("dresses under 50 dollars") and ages ("dress for 10 year old", "sweaters for women over
# 50"), which cutting the numbers would leave broken ("dresses under dollars")
PRICES_OR_AGES = re.compile(
    r"\$\s*\d|\b\d+\s*(dollars?|bucks|usd)\b|\b(under|below|less than|cheaper than|around)\s+\$?\d|"
    r"\b\d+\s*-?\s*(years?|yrs?|months?)\b|\byears?\s+olds?\b|\bover\s+\d|\bages?\s+\d")
MIN_POPULARITY = 10  # the queries searched at least so often: about a sixth of them, four fifths of the searches
# product types outside the 22 categories, which a category name inside a query would otherwise let in
OTHER_PRODUCTS = re.compile(
    r"\b(shoes?|socks?|boots?|sandals?|sneakers?|heels|slippers?|loafers?|hats?|caps?|beanies?|bags?|purses?|wallets?|"
    r"backpacks?|belts?|gloves?|mittens?|scarf|scarves|ties?|bowtie|watch(es)?|jewelry|necklace|earrings?|rings?|"
    r"bracelets?|sunglasses|glasses|underwear|briefs|boxers?|bras?|bralette|lingerie|panties|pajamas?|pyjamas?|"
    r"sleepwear|nightgown|robe|swimsuits?|bikinis?|swim|leggings|tights|stockings|costumes?|cosplay|halloween|"
    r"uniform|scrubs|mask|wig|doll|toys?|dog|cat|pet|baby|onesie|bib|apron|hanger|organizer|rack|stand|machine|"
    r"iron|steamer|patch|patches|decal|sticker|fabric|pattern|sewing|vinyl|printer|press|transfer|svg|mug|cup|"
    r"pillow|blanket|towel|curtain|book|poster|frame|keychain|case|cover|charger|jumpsuits?|rompers?|overalls?|"
    r"tracksuits?|onesies?|pjs?|suits?|shapewear|outfits?|sets?|hooks?|tree|folder|form|wall|bed|queen|king|"
    r"dress up|(top|base|clear|throat|lab|chef) coats?|scrubs?|weighted|weight|safety|reflective|construction|"
    r"tactical|life|dupes?|pack|bulk|pcs|piece|tips|paint|repair|ceremony|arms|tissue|flats|north)\b")


def category_pattern():
    """A regular expression for the category names of suggest.py, for filtering inside Arrow."""
    names = sorted({" ".join(suggest.key(w)) for ws in suggest.CATEGORY_WORDS.values() for w in ws}, key=len, reverse=True)
    return r"\b(" + "|".join(re.escape(n).replace(r"\ ", r"[\s-]+") for n in names) + r")\b"


def extract(files):
    from huggingface_hub import HfFileSystem
    fs = HfFileSystem()
    paths = sorted(p for p in fs.ls(f"{REPO_ID}/train", detail=False) if p.endswith(".parquet"))[:files]
    FOLDER.mkdir(parents=True, exist_ok=True)
    pattern = category_pattern()
    for n, path in enumerate(paths):
        out = FOLDER / f"clothing_{n}.parquet"
        if out.exists():
            print(f"{out.name} exists")
            continue
        kept, rows = [], 0
        with fs.open(path, "rb", block_size=16 * 2 ** 20) as f:
            pf = pq.ParquetFile(f)
            for g in range(pf.metadata.num_row_groups):
                t = pf.read_row_group(g, columns=COLUMNS)
                rows += t.num_rows
                terms = pc.utf8_lower(pc.utf8_trim_whitespace(t["final_search_term"]))
                mask = pc.match_substring_regex(terms, pattern)
                t = pa.table({"term": pc.filter(terms, mask), "popularity": pc.filter(t["popularity"], mask)})
                kept.append(t.group_by("term").aggregate([("popularity", "max")]))
                print(f"  {Path(path).name[:10]} row group {g + 1}/{pf.metadata.num_row_groups}", end="\r")
        t = pa.concat_tables(kept).group_by("term").aggregate([("popularity_max", "max")])
        pq.write_table(t.rename_columns(["term", "popularity"]), out)
        print(f"{out.name}: {rows} searches, {t.num_rows} unique terms naming a category")


def known_words():
    """Words the search knows: catalog names, descriptions and compositions, feature values, the phrase bank, concept
    and detail names, brands and the category names."""
    products, _ = common.load_index()
    out = set(suggest.STOPWORDS)
    for p in products:
        for field in ("name", "description", "composition", "brand"):
            out.update(suggest.words(str(p.get(field) or "")))
    out.update(w for r in bank.load_rows() for w in suggest.words(r["english"]))
    out.update(w for ws in suggest.CATEGORY_WORDS.values() for x in ws for w in suggest.words(x))
    for values in (suggest.DISPLAY.values(), [a for v in suggest.ALIASES.values() for a in v]):
        out.update(w for x in values for w in suggest.words(x))
    for f in pd.read_parquet(common.RANKING_DATA / "product_details.parquet")["name"].unique():
        out.update(suggest.words(f))
    for c in pd.read_parquet(common.DATA / "concepts.parquet")["name"]:
        out.update(suggest.words(c))
    return out


def clean(term, known=None):
    """-> (the query as the suggestions write it, None) or (None, why it is left out): no prices or ages, sizes cut,
    then no category, fit groups or children, other products, or (with known) a word the search does not know."""
    if PRICES_OR_AGES.search(str(term).lower()):
        return None, "prices or ages"
    term = " ".join(SIZES.sub(" ", str(term).lower()).split())
    w = suggest.words(term)
    if not w or not suggest.Suggester.find_category_of(w):
        return None, "no category left"
    if bank.UNSATISFIABLE.search(term):
        return None, "fit groups or children"
    if OTHER_PRODUCTS.search(term):
        return None, "other products"
    if known is not None and any(x not in known and not x.isdigit() for x in w):
        return None, "words the catalog does not have"
    return " ".join(w), None


def word_counts(d):
    """How many searches have each word, over every extracted search term; the words of at least WORD_MIN -> WORDS."""
    counts = defaultdict(int)
    for term, n in zip(d["term"], d["popularity"]):
        for w in set(suggest.words(term)):
            counts[w] += int(n)
    out = pd.DataFrame(sorted(((w, n) for w, n in counts.items() if n >= WORD_MIN), key=lambda x: -x[1]),
                       columns=["word", "popularity"])
    out.to_parquet(WORDS, index=False)
    print(f"{len(counts)} words, {len(out)} of them in at least {WORD_MIN} searches -> {WORDS}")


def build():
    parts = sorted(FOLDER.glob("clothing_*.parquet"))
    if not parts:
        raise SystemExit("no extracted files: run extract first")
    d = pd.concat([pd.read_parquet(p) for p in parts]).groupby("term", as_index=False)["popularity"].max()
    word_counts(d)
    total = len(d)
    known = known_words()
    rows, dropped, unknown = [], defaultdict(int), defaultdict(int)
    for term, popularity in zip(d["term"], d["popularity"]):
        query, why = clean(term, known)
        if why:
            dropped[why] += 1
            unknown.update({x: unknown[x] + int(popularity) for x in suggest.words(term) if x not in known}
                           if why == "words the catalog does not have" else {})
        else:
            rows.append((query, int(popularity), shopper_queries.merge_key(query.split(), suggest.STOPWORDS)))
    q = pd.DataFrame(rows, columns=["query", "popularity", "key"])
    q = q.sort_values(["popularity", "query"], ascending=[False, True], kind="stable")  # ties the same every build
    merged = q.groupby("key", sort=False).agg(query=("query", "first"), popularity=("popularity", "sum"))
    out = merged.reset_index(drop=True).sort_values(["popularity", "query"], ascending=[False, True], kind="stable")
    out = out[out["popularity"] >= MIN_POPULARITY]
    out.to_parquet(OUT, index=False)
    print(f"{total} terms from {len(parts)} files; dropped {dict(dropped)}; {len(q)} kept, {len(merged)} after merging "
          f"singular and plural, {len(out)} searched at least {MIN_POPULARITY} times -> {OUT}")
    print(out.head(15).to_string(index=False))
    print("most searched words the catalog does not have:",
          ", ".join(f"{w} {n}" for w, n in sorted(unknown.items(), key=lambda x: -x[1])[:80]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("command", choices=["extract", "build"])
    ap.add_argument("--files", type=int, default=3, help="extract: how many training files to read")
    a = ap.parse_args()
    extract(a.files) if a.command == "extract" else build()
