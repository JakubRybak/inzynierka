"""
Suggestions for the search bar, in English, with no API call. Every suggestion starts with what the shopper typed and
finishes it: real shopper queries first, then suggestions built from the catalog, so that the query is one the search
understands and the catalog can answer.
- Shopper queries (shopper_queries.py, from AmazonQAC): the most searched clothing queries of Amazon US that start with
  the typed text, without those the catalog has nothing for (a feature value none of the products of the category
  has, as "cargo pants women" when every cargo pant is for men); the first REAL_FIRST of them come first.
- Texts few shopper queries start with: the word model of the shopper queries (shopper_queries.WordModel) finishes the
  word being typed, or after a space adds the next word, from which words follow which in them ("jeans for wint" ->
  "jeans for winter", "polo for go" -> "polo for golf"); when fewer than REAL_FIRST shopper queries are found,
  GENERATED_FIRST of them come next, and only those that name a product and that the catalog has something for.
- Built from the catalog: a category, a brand, a value of a feature of the category (colour, length, sleeves,
  material...), counted by the filters of the search (conditions.py), an occasion, style or season (a concept scored
  in the category, when at least CONCEPT_MIN of the candidates score CONCEPT_SCORE or more on it) or a detail the
  products of the category have, written as shoppers write it. While a word is typed, a suggestion finishes it where it
  is, with up to TAIL_WORDS words before it ("dress long sl" -> "dress long sleeve"); after a space, it adds a phrase
  that reads well after the product word: a colour or material with "in", who it is for with "for", sleeves, neckline
  or hood with "with", an occasion or season with "for", a detail with "with" ("dress " -> "dress in black", "dress
  for wedding guest", "dress with pockets"). They are ranked by how often shoppers ask for them in queries of the
  category (the shopper queries, weighted by how often each was searched, or else the Amazon ESCI clothing queries),
  then by the number of matching products; after a space, at most MAX_PER_KIND of one kind, a filter only when it
  narrows the results, and what shoppers never ask for only to fill up the list. A word not understood stays in the
  text ("dress for my sister " -> "dress for my sister in black"). After a negation word ("without", "no", "with
  no"), or the beginning of "without", a detail that at least NEGATED_SHARE of the products kept have ("dress without
  pockets", "dress witho" -> "dress without lace"), read as a phrase of the residual, as the ranking reads it.
Typed words are read as categories, feature values, brands, English phrases of the bank, concept names and detail
names; a category is suggested only where enough products have the details and concepts typed ("lace dr" -> "lace
dress"). A word not known is corrected to the most searched known word one edit from it, two from 7 letters ("drses"
-> "dresses"), when it is a typo by how often shoppers search it (TYPO_SHARE, MAYBE_SHARE: "blakc" is a typo of
"black", "swift" is not one of "shift"); the suggestions of the corrected text then come first. One suggestion per
query however it is written (same_query). When every word of a suggestion is understood, it carries its parse
(category, filters, residual), so the page searches it without the parser. Its count, the number of products that
match, is given only when its query has no occasion, style or detail, which only reorder the results.
"""
from bisect import bisect_left
import csv
import html
import re
from collections import Counter, defaultdict

import numpy as np

import common
import conditions
import shopper_queries

ESCI = common.SEARCH_UI / "ranking_data/esci_clothing_queries.csv"
LIMIT = 8
REAL_FIRST = 5  # shopper queries shown before the others
GENERATED_FIRST = 2  # texts finished by the word model shown next
# a word not known is a typo when shoppers search it less than this share as often as the known word close to it;
# under MAYBE_SHARE when they searched the corrected text; a word searched more often is a word of its own
TYPO_SHARE = 0.001
MAYBE_SHARE = 0.05
MAX_PER_KIND = 2
MAX_BRANDS = 2
BRAND_CHARS = 3  # letters typed before brands are suggested
TAIL_WORDS = 3
CONCEPT_SCORE = 7
CONCEPT_MIN = 10
DETAIL_MIN = 3
GENERAL_MIN = 3  # results of a filter suggested after a space
# negation words as the ranking reads them (bank.NEGATION), longest first
NEGATIONS = (("with", "no"), ("without",), ("no",), ("not",))
NEGATION_TYPED = 5  # letters of "without" typed before details are suggested after it ("dress witho")
# before a detail is begun, only details at least NEGATED_SHARE and at most NEGATED_MAX of the products kept have
# ("jeans without denim" is no query)
NEGATED_SHARE, NEGATED_MAX = 0.1, 0.8
DETAIL_MATCH = 0.80  # similarity of an English detail phrase of the bank to a detail name, as details.MATCH
# English names of the categories, the shown one first; the longest name in a query wins ("dress shirt" is a shirt)
CATEGORY_WORDS = {
    "Dresses": ["dress", "dresses"],
    "T-shirts": ["t-shirt", "t-shirts", "tee", "tees", "tshirt", "tshirts"],
    "Polos": ["polo", "polos", "polo shirt", "polo shirts"],
    "Knit Sweaters": ["sweater", "sweaters", "knit sweater", "knit sweaters", "jumper", "jumpers"],
    "Hoodies & Zipups": ["hoodie", "hoodies", "zip-up", "zip-ups"],
    "Sweatshirts": ["sweatshirt", "sweatshirts"],
    "Bombers": ["bomber jacket", "bomber jackets", "bomber", "bombers"],
    "Sweatpants & Lounge Pants": ["sweatpants", "joggers", "lounge pants", "track pants"],
    "Jeans": ["jeans"],
    "Shirts": ["shirt", "shirts", "dress shirt", "dress shirts", "button down shirt", "button up shirt"],
    "Shorts": ["shorts"],
    "Skirts": ["skirt", "skirts"],
    "Jackets": ["jacket", "jackets"],
    "Classic Coats": ["coat", "coats", "overcoat", "overcoats", "peacoat", "pea coat"],
    "Trousers": ["trousers", "pants", "slacks", "dress pants"],
    "Tank tops & Camisoles": ["tank top", "tank tops", "camisole", "camisoles", "cami", "camis"],
    "Cardigans": ["cardigan", "cardigans"],
    "Blouses": ["blouse", "blouses"],
    "Vests": ["vest", "vests", "gilet", "gilets"],
    "Cargo Pants": ["cargo pants", "cargos"],
    "Trench Coats": ["trench coat", "trench coats", "trench", "trenches"],
    "Bodysuits": ["bodysuit", "bodysuits"],
}
STOPWORDS = {"a", "an", "the", "for", "with", "and", "in", "of", "to", "on"}
SAME = {"woman": "women", "ladie": "women", "lady": "women", "man": "men"}  # after shopper_queries.stem
SKIP_FEATURES = {"price", "brand", "lining_composition", "cuff_style", "waistband_type"}
SKIP_VALUES = {"Regular", "Standard", "Standard Sleeved", "Solid", "Clean", "Without Hood", "Uninsulated",
               "Press-Stud", "Other", "Not Applicable", "Unknown"}
# how a value is written when shoppers do not write its name
DISPLAY = {("gender", "Women"): "women", ("gender", "Men"): "men", ("hood", "With Hood"): "hooded",
           ("insulation", "Synthetic Padding"): "padded", ("strap_width", "Spaghetti"): "spaghetti strap",
           ("strap_width", "Wide"): "wide strap", ("fit", "Slim"): "slim fit", ("fit", "Relaxed"): "relaxed fit",
           ("leg_shape", "Straight"): "straight leg", ("shorts_type", "Sweatshorts"): "sweat shorts"}
# other ways shoppers write a value: for reading a query, finishing a word and how often the value is asked for
ALIASES = {("gender", "Women"): ["womens", "women's", "woman", "ladies", "for women"],
           ("gender", "Men"): ["mens", "men's", "man", "for men"],
           ("sleeve_length", "Long Sleeve"): ["long sleeved", "long sleeves"],
           ("sleeve_length", "Short Sleeve"): ["short sleeved", "short sleeves"],
           ("sleeve_length", "Three-Quarter Sleeve"): ["3/4 sleeve"], ("neckline", "Collared"): ["collar"],
           ("hood", "With Hood"): ["hood"]}
# a value added after the product word: "dress in black", "dress for women", "dress with long sleeves"
AFTER_FORMS = {"colors": "in {}", "main_composition": "in {}", "neckline": "with {}"}
AFTER_TEXTS = {("gender", "Women"): "for women", ("gender", "Men"): "for men",
               ("sleeve_length", "Long Sleeve"): "with long sleeves", ("sleeve_length", "Short Sleeve"): "with short sleeves",
               ("neckline", "Collared"): "with collar", ("hood", "With Hood"): "with hood"}
LABELS = {"colors": "colour", "main_composition": "material", "sleeve_length": "sleeves", "gender": "for",
          "dress_type": "type", "skirt_type": "type", "shorts_type": "type", "jacket_style": "style",
          "coat_style": "style", "dress_silhouette": "silhouette", "skirt_silhouette": "silhouette"}
ARTICLES = {"a", "an", "the"}


def words(text):
    """Lower-case words: a hyphen splits words, apostrophes are dropped ("women's" -> "womens"), and so are the dots
    of an abbreviation ("A.P.C." -> "apc")."""
    text = str(text).lower().replace("’", "'").replace("'", "").replace("-", " ")
    text = re.sub(r"\b(?:[a-z]\.){2,}[a-z]?(?![a-z])", lambda m: m.group(0).replace(".", ""), text)
    return re.findall(r"[a-z0-9/]+", text)


def same_query(w):
    """One key for suggestions that ask for the same: no stop words, plural endings, word order or ways of writing
    who it is for ("leather jacket women", "leather jacket for woman", "womens leather jacket")."""
    return tuple(sorted(SAME.get(x, x) for x in shopper_queries.merge_key(w, STOPWORDS)))


def trailing_negation(w):
    """The negation words the words end with, or ()."""
    return next((n for n in NEGATIONS if len(w) >= len(n) and tuple(w[-len(n):]) == n), ())


def negating(tail):
    """Whether the words being finished start with a negation word ("without la", "with no ") or are the beginning
    of "without" ("witho")."""
    return len(tail) > 1 and (tail[0] in ("without", "no", "not") or tail[:2] == ["with", "no"]) or \
        len(tail) == 1 and len(tail[0]) >= NEGATION_TYPED and "without".startswith(tail[0])


def key(text):
    return tuple(words(text))


def operator(feature, kind):
    """The operator the parser sets for one value of a feature (as in the reviewed parses of the benchmark)."""
    return "equals_set" if feature == "colors" else "in" if kind == "single" else "contains_any"


def osa(a, b, limit):
    """Edit distance with transpositions (optimal string alignment), or limit + 1 once it is over limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    before, row = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        current = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            v = min(row[j] + 1, current[j - 1] + 1, row[j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                v = min(v, before[j - 2] + 1)
            current[j] = v
        if min(current) > limit:
            return limit + 1
        before, row = row, current
    return row[-1]


def extends(suggested, typed, ends):
    """Whether the words of a suggestion start with the typed words, the last one maybe begun."""
    if ends:
        return len(suggested) > len(typed) and suggested[:len(typed)] == typed
    return len(suggested) >= len(typed) and suggested[:len(typed) - 1] == typed[:-1] and \
        suggested[len(typed) - 1].startswith(typed[-1])


def names_product(text, product_keys):
    w = list(key(text))
    return any(len(k) <= len(w) and w[-len(k):] == list(k) for k in product_keys)


class Suggester:
    def __init__(self, products, facet_data, rows=(), vectors=None, details=None, concept_data=(), concept_raw=None,
                 scored=None, queries=(), shopper=None, word_counts=None):
        """products: prepared products (conditions.prepare_product); facet_data: facets.load(products); rows and
        vectors: the phrase bank and its embeddings; details: details.Details; concept_data: [{id, name, type}] in
        the order of the columns of concept_raw (products x concepts, the scores); scored: {category: concept ids
        usable in it}; queries: shopper queries, texts or (text, how often it was searched), for how often a phrase
        is asked for; shopper: shopper_queries.QueryIndex, the queries suggested as they are; word_counts: {word: how
        many shopper searches have it}, over every clothing search, to tell a typo from a word the catalog lacks."""
        self.shopper, self.model, self.word_counts = shopper, None, word_counts
        self.products, self.facets, self.details, self.concept_raw = products, facet_data, details, concept_raw
        self.scored = scored or {}
        members = defaultdict(list)
        for i, p in enumerate(products):
            members[p["category"]].append(i)
        self.members = {c: np.array(ix) for c, ix in members.items() if c in facet_data}
        self.product_keys = {c: [key(w) for w in CATEGORY_WORDS.get(c, [])] for c in self.members}
        self.category_of = {key(w): c for c, ws in CATEGORY_WORDS.items() if c in self.members for w in ws}
        self.feature_of = {c: {f["feature"]: f for f in fs} for c, fs in facet_data.items()}
        # how often each phrase is asked for in queries of each category (a query counts once per phrase)
        self.asked, self.category_asked = defaultdict(Counter), Counter()
        for q in queries:
            text, weight = (q, 1) if isinstance(q, str) else q
            w = words(text)
            found = self.find_category(w)
            table = self.asked[found[0] if found else None]
            for gram in {tuple(w[i:i + n]) for n in range(1, 5) for i in range(len(w) - n + 1)}:
                table[gram] += weight
            if found:
                self.category_asked[found[0]] += weight
        # what reading a query knows besides the categories: feature values, brands, phrases of the bank
        self.values = defaultdict(list)  # key -> [(feature, value)]
        self.brands = {}                 # key -> brand as the catalog writes it
        # key -> dict(phrase, concept: the column of its concept, detail: the column of its detail name): an English
        # phrase of the bank, a concept name or a detail name
        for features in facet_data.values():
            for f in features:
                if f["feature"] == "brand":
                    self.brands.update({key(html.unescape(b)): b for b, n in f["values"] if n and key(b)})
                if f["feature"] in SKIP_FEATURES or f["kind"] not in ("single", "multi"):
                    continue
                for v, n in f["values"]:
                    if n and v not in SKIP_VALUES:
                        for text in [DISPLAY.get((f["feature"], v), v)] + ALIASES.get((f["feature"], v), []):
                            if (f["feature"], v) not in self.values[key(text)]:
                                self.values[key(text)].append((f["feature"], v))
        english = [r for r in rows if r["phrase"] == r.get("english") and not r.get("negated")]
        # an English detail phrase of the bank asks for the detail name closest to it
        self.detail_phrases = []
        if details is not None and vectors is not None and len(details.names):
            stored = {r["phrase"]: i for i, r in enumerate(rows)}
            phrases = [r["phrase"] for r in english if r["kind"] == "detail" and r["phrase"] in stored]
            if phrases:
                sims = details.E @ np.asarray(vectors, np.float32)[[stored[p] for p in phrases]].T
                self.detail_phrases = [(p, int(np.argmax(sims[:, j]))) for j, p in enumerate(phrases)
                                       if sims[:, j].max() >= DETAIL_MATCH]
        self.concept_ids = [c["id"] for c in concept_data]
        column, detail_of = {c: j for j, c in enumerate(self.concept_ids)}, dict(self.detail_phrases)
        self.soft = {key(r["phrase"]): dict(phrase=r["phrase"], detail=detail_of.get(r["phrase"]),
                                            concept=column.get(r["concepts"][0]) if len(r["concepts"]) == 1 else None)
                     for r in english if r["kind"] != "size_or_audience"}
        # a concept: its column, the kind shown, its name and the short phrases with "for" that ask for it
        self.concepts = {}
        for j, c in enumerate(concept_data):
            name = c["name"].lower()
            own = {key(r["phrase"]): r for r in english if r["concepts"] == [c["id"]]
                   and r["kind"] in ("occasion", "style", "season")}
            self.soft.setdefault(key(name), dict(phrase=name, concept=j, detail=None))

            def plain(k):
                rest = list(k[1:])
                return tuple(rest[1:] if rest[:1] and rest[0] in ARTICLES else rest)

            phrased = sorted((r for k, r in own.items() if k[:1] == ("for",) and len(k) <= 3 and r["queries"] >= 2
                              and (plain(k) == key(name) or plain(k) in own)), key=lambda r: -r["queries"])
            self.concepts[c["id"]] = dict(column=j, label=c.get("type") or "occasion", texts=[name] + [
                r["phrase"] for r in phrased[:2]], own=[r["phrase"] for r in own.values()])
        if details is not None:
            for j, name in enumerate(details.names):
                self.soft.setdefault(key(name), dict(phrase=name, concept=None, detail=j))
        self.longest = max(len(k) for k in [*self.values, *self.brands, *self.soft, *self.category_of, ("",)])
        if shopper is not None:
            self.model = shopper_queries.WordModel(shopper.text, shopper.pop,
                                                   lambda w: (self.find_category(w) or (None,))[0])
        # the words a typo is corrected to, by first letter, the most searched first
        known = Counter(w for k in [*self.values, *self.brands, *self.soft, *self.category_of] for w in k)
        if shopper is not None:
            known.update(shopper.word_popularity)
        self.known = sorted(known)
        self.by_letter = defaultdict(list)
        for w, n in sorted(known.items(), key=lambda x: -x[1]):
            if w.isalpha() and len(w) >= 3:
                self.by_letter[w[0]].append(w)
        self._masks, self._candidates, self._fixes, self._empty = {}, {}, {}, {}

    @classmethod
    def from_engine(cls, engine, esci=ESCI, with_shopper=True):
        """A suggester over the index, phrase bank and concepts of a search engine (server.SearchEngine), with the
        shopper queries of ranking_data/shopper_queries.parquet, or else the ESCI queries for how often a phrase is
        asked for."""
        queries = []
        shopper = shopper_queries.QueryIndex.load(stopwords=STOPWORDS) if with_shopper else None
        if shopper is not None:
            queries = list(zip(shopper.text, shopper.pop.tolist()))
        elif esci.exists():
            import benchmark_parser
            from parser_adapter import normalize_text
            with esci.open(encoding="utf-8") as f:
                queries = [r["Query_Text"] for r in csv.DictReader(f)]
            test = {normalize_text(r["query"]) for r in benchmark_parser.ROWS if r["split"] == "test"}
            queries = [q for q in queries if normalize_text(q) not in test]
        bank, concept_data, listed = engine.bank, engine.concepts, []
        if concept_data is not None:
            import concepts
            types = {c["id"]: c["type"] for c in concepts.load_list()}
            listed = [dict(id=c, name=n, type=types.get(c)) for c, n in zip(concept_data.ids, concept_data.names)]
        return cls(engine.products, engine.facets, bank.rows if bank else (), bank.matrix if bank else None,
                   bank.details if bank else None, listed, concept_data.raw if concept_data else None,
                   bank.scored if bank else None, queries, shopper, shopper_queries.load_words() if with_shopper else None)

    @staticmethod
    def find_category_of(w):
        """The category of the longest category name in the words, or None, without a suggester."""
        names = {key(x): c for c, xs in CATEGORY_WORDS.items() for x in xs}
        for length in range(min(max(map(len, names)), len(w)), 0, -1):
            for s in range(len(w) - length + 1):
                if tuple(w[s:s + length]) in names:
                    return names[tuple(w[s:s + length])]
        return None

    def find_category(self, w):
        """-> (category, (start, end) of its name in the words) for the longest category name, the first one."""
        for length in range(min(max(map(len, self.category_of), default=0), len(w)), 0, -1):
            for s in range(len(w) - length + 1):
                category = self.category_of.get(tuple(w[s:s + length]))
                if category:
                    return category, (s, s + length)
        return None

    def popularity(self, category, texts):
        table = self.asked.get(category, Counter())
        return sum(table.get(key(t), 0) for t in dict.fromkeys(texts))

    def read(self, w):
        """Reads words: -> dict(category, noun: (start, end) of the product word, filters: {feature: value}, brand,
        soft: [phrases], asks: {("concept", id) or ("detail", column)} the phrases ask for, negated: {detail columns}
        after a negation word ("without lace", kept in soft as written), known: [whether each word belongs to
        something read], unknown: the number of words not understood)."""
        found = self.find_category(w)
        category, noun = found if found else (None, None)
        known, filters, brand, soft, asks, negated, unknown = [False] * len(w), {}, None, [], set(), set(), 0
        if noun:
            known[noun[0]:noun[1]] = [True] * (noun[1] - noun[0])
        features = self.feature_of.get(category)
        i = 0
        while i < len(w):
            if known[i]:
                i += 1
                continue
            negation = self.negated_detail(w, i, known)
            if negation:
                end, column = negation
                soft.append(" ".join(w[i:end]))
                negated.add(column)
                known[i:end] = [True] * (end - i)
                i = end
                continue
            hit, length = None, 1
            for length in range(min(self.longest, len(w) - i), 0, -1):
                if any(known[i:i + length]):
                    continue
                k = tuple(w[i:i + length])
                values = [(f, v) for f, v in self.values.get(k, []) if f not in filters and (
                    features is None or f in features and any(x == v and n for x, n in features[f]["values"]))]
                if values:
                    hit = ("filter", values[0])
                elif k in self.brands and brand is None:
                    hit = ("brand", self.brands[k])
                elif k in self.soft:
                    hit = ("soft", self.soft[k])
                elif length == 1 and k[0] in STOPWORDS:
                    hit = ("stop", None)
                if hit:
                    break
            if hit is None:
                unknown += 1
                i += 1
                continue
            kind, value = hit
            if kind == "filter":
                filters[value[0]] = value[1]
            elif kind == "brand":
                brand = value
            elif kind == "soft":
                soft.append(value["phrase"])
                if value["concept"] is not None:
                    asks.add(("concept", self.concept_ids[value["concept"]]))
                if value["detail"] is not None:
                    asks.add(("detail", value["detail"]))
            if kind != "stop":
                known[i:i + length] = [True] * length
            i += length
        return dict(category=category, noun=noun, filters=filters, brand=brand, soft=soft, asks=asks, negated=negated,
                    known=known, unknown=unknown)

    def negated_detail(self, w, i, known):
        """(end, detail column) when the words from i are a negation word and a detail phrase ("without lace",
        "with no pockets"), else None."""
        for n in NEGATIONS:
            j = i + len(n)
            if tuple(w[i:j]) != n:
                continue
            for length in range(min(self.longest, len(w) - j), 0, -1):
                entry = self.soft.get(tuple(w[j:j + length]))
                if entry and entry["detail"] is not None and not any(known[j:j + length]):
                    return j + length, entry["detail"]
        return None

    def empty(self, w):
        """Whether the search would find nothing for the words: they ask for a value of a feature of their category
        that none of its products has ("cargo pants women": every cargo pant of the catalog is for men), or for
        filters no product meets together ("orange shirt")."""
        k = tuple(w)
        if k not in self._empty:
            self._empty[k] = self._finds_nothing(list(w))
        return self._empty[k]

    def _finds_nothing(self, w):
        reading = self.read(w)
        category = reading["category"]
        if category is None:
            return False
        m = self.kept(category, reading)
        if m is not None and not m.any():
            return True
        features, known = self.feature_of[category], reading["known"]
        for i in range(len(w)):
            for length in range(1, min(self.longest, len(w) - i) + 1):
                if any(known[i:i + length]):
                    break
                for f, v in self.values.get(tuple(w[i:i + length]), []):
                    if f in features and dict(features[f]["values"]).get(v) == 0:
                        return True
        return False

    def mask(self, category, feature, value):
        """Which products of the category one filter keeps, by the filters of the search."""
        k = (category, feature, value)
        if k not in self._masks:
            kind = self.feature_of[category].get(feature, {}).get("kind", "single")
            leaf = {"feature": feature, "values": [value]} | (
                {"match": "exact"} if operator(feature, kind) == "equals_set" else {})
            f = conditions.compile_condition(leaf)
            ix = self.members[category]
            self._masks[k] = np.fromiter((f(self.products[i]) for i in ix), bool, len(ix))
        return self._masks[k]

    def kept(self, category, reading):
        """Products of the category the filters and brand of a reading keep, or None when a filter does not belong to
        the category."""
        m = np.ones(len(self.members[category]), bool)
        for f, v in reading["filters"].items():
            if f not in self.feature_of[category]:
                return None
            m &= self.mask(category, f, v)
        if reading["brand"]:
            m &= self.mask(category, "brand", reading["brand"])
        return m

    def parse(self, category, reading, feature=None, value=None, phrase=None, brand=None):
        """The parse of a suggestion in the parser format, for searching it without the parser."""
        filters = dict(reading["filters"]) | ({feature: value} if feature else {})
        out = [dict(feature=f, operator=operator(f, self.feature_of[category][f]["kind"]), values=[v])
               for f, v in filters.items()]
        if brand or reading["brand"]:
            out.append(dict(feature="brand", operator="in", values=[brand or reading["brand"]]))
        return dict(category=category, filters=out, residual=reading["soft"] + ([phrase] if phrase else []))

    def candidates(self, category):
        """What may be added to a query of the category, built once: feature values, concepts and details, each with
        the texts it may be written as, the shown one first."""
        if category in self._candidates:
            return self._candidates[category]
        keys, out = self.product_keys[category], []
        for f in self.facets.get(category, []):
            if f["feature"] in SKIP_FEATURES or f["kind"] not in ("single", "multi"):
                continue
            for v, n in f["values"]:
                if n and v not in SKIP_VALUES:
                    texts = [DISPLAY.get((f["feature"], v), v.lower())] + ALIASES.get((f["feature"], v), [])
                    out.append(dict(label=LABELS.get(f["feature"], f["feature"].replace("_", " ")),
                                    group=f["feature"], texts=texts, asked=self.popularity(category, texts),
                                    feature=f["feature"], value=v, unique=(f["feature"], v)))
        if self.concept_raw is not None:
            for c in sorted(self.scored.get(category, ())):
                if c in self.concepts:
                    d = self.concepts[c]
                    out.append(dict(label=d["label"], group="concept", texts=d["texts"], concept=d["column"],
                                    asked=self.popularity(category, d["own"] + d["texts"]), unique=("concept", c)))
        if self.details is not None:
            has = self.details.W[self.members[category]] > 0
            seen = {t for c in out for t in c["texts"]} | {" ".join(k) for ks in self.product_keys.values() for k in ks}
            for j in np.flatnonzero(has.any(axis=0)):
                name = self.details.names[j]
                plural = name if name.endswith("s") else name + "s"
                # a plural only as shoppers write it; the name and "with" the name otherwise
                forms = list(dict.fromkeys([name, plural, f"with {plural}", f"with {name}"]))
                asked = [self.popularity(category, [x]) for x in forms]
                texts = [x for a, x in sorted(zip(asked, forms), key=lambda t: -t[0]) if a] or [name, f"with {name}"]
                asked = max(asked)
                if not seen & set(texts) and not names_product(name, keys):
                    seen.update(texts)
                    out.append(dict(label="detail", group="detail", texts=texts, asked=asked, column=int(j),
                                    unique=("detail", int(j))))
            for phrase, j in self.detail_phrases:
                if has[:, j].any() and phrase not in seen and not names_product(phrase, keys):
                    seen.add(phrase)
                    out.append(dict(label="detail", group="detail", texts=[phrase], column=j,
                                    asked=self.popularity(category, [phrase]), unique=("detail", j)))
        self._candidates[category] = out
        return out

    def __call__(self, text, limit=LIMIT):
        """Suggestions for the text typed so far: [{text, label, count, parse}]; count and parse are None when not
        known. Shopper queries first, then the suggestions built from the catalog. When a word is a typo, the
        suggestions of the corrected text come first: a word shoppers search under TYPO_SHARE as often as the known
        word close to it ("blakc" -> "black"), or under MAYBE_SHARE when shoppers searched the corrected text
        ("womans elastic waist" -> "womens elastic waist pants")."""
        text = str(text)
        out = self.combined(text, limit)
        fixed = self.corrected(text)
        if fixed:
            first = self.combined(fixed[0], limit)
            if fixed[1] < TYPO_SHARE or any(x["label"] == "popular" for x in first):
                seen = {same_query(words(x["text"])) for x in first}
                out = first + [x for x in out if same_query(words(x["text"])) not in seen]
        return out[:limit]

    def combined(self, text, limit):
        """Up to REAL_FIRST shopper queries, up to GENERATED_FIRST texts finished by the word model, the suggestions
        built from the catalog, then more of the first two; each starts with the typed text, and one suggestion per
        query, plural and stop words aside."""
        out, seen = [], set()
        real, generated = self.real(text, limit), self.generated(text, limit)
        typed, ends = words(text), text[-1:].isspace()

        def add(items, until):
            for x in items:
                k = same_query(words(x["text"]))
                if len(out) < until and k not in seen and extends(words(x["text"]), typed, ends):
                    seen.add(k)
                    out.append(x)

        add(real, REAL_FIRST)
        if len(out) < REAL_FIRST:  # the word model where few shopper queries start with the text
            add(generated, len(out) + GENERATED_FIRST)
        add(self.structured(text, limit), limit)
        add(real, limit)
        add(generated, limit)
        return out

    def generated(self, text, limit):
        """The typed text with the word being typed finished, or after a space with the next word, by the word model
        of the shopper queries; each with its parse when every word is understood."""
        typed = words(text)
        if self.model is None or not typed:
            return []
        ends = text[-1].isspace()
        context, begun = (typed, "") if ends else (typed[:-1], typed[-1])
        if not context or any((w,) in NEGATIONS for w in context):
            return []  # a first word alone is not a query, and after a negation the catalog's details come
        found = self.find_category(context)
        out = []
        for word, _ in self.model.next_words(context, begun, found[0] if found else None, limit):
            if word == begun or word in STOPWORDS or (word,) in NEGATIONS or found and (word,) in self.category_of:
                continue  # nothing finished, a text ending in "for" or "without", or a second product word
            # a word that nearly always comes with the next one takes it along ("polka" -> "polka dot")
            follower = self.model.follower(word)
            added = [word] + ([follower] if follower and follower not in STOPWORDS
                              and (follower,) not in self.category_of else [])
            if not self.find_category(context + added) or self.empty(context + added):
                continue  # no product named ("black dri fit"), or nothing in the catalog ("dress for men")
            reading = self.read(context + added)
            understood = reading["category"] is not None and reading["unknown"] == 0
            out.append(dict(text=" ".join(context + added), label="completion", count=None,
                            parse=self.parse(reading["category"], reading) if understood else None))
        return out

    def real(self, text, limit):
        """Shopper queries that finish the text, the most searched first; each with its parse when every word is
        understood."""
        typed = words(text)
        if self.shopper is None or not typed:
            return []
        # more than needed: those the catalog has nothing for are left out
        ids = self.shopper.prefix(" ".join(typed) + (" " if text[-1].isspace() else ""), 3 * limit)
        out = []
        for i in ids:
            q = self.shopper.text[i]
            if self.empty(q.split()):
                continue
            reading = self.read(q.split())
            understood = reading["category"] is not None and reading["unknown"] == 0
            out.append(dict(text=q, label="popular", count=None,
                            parse=self.parse(reading["category"], reading) if understood else None))
            if len(out) == limit:
                break
        return out

    def corrected(self, text):
        """(the text with its typos corrected, the largest share of a corrected word), or None: a finished word not
        known becomes the most searched known word one edit from it (two from 7 letters), the word being typed the most
        searched beginning of a known word as close; the first letter as typed. The share is how often shoppers search
        the word against the known word; a word of MAYBE_SHARE or more is a word of its own and stays."""
        tokens = text.split()
        if not tokens:
            return None
        ends, out, share = text[-1].isspace(), [], None
        for n, token in enumerate(tokens):
            w = words(token)
            fix = self.fix(w[0], begun=n == len(tokens) - 1 and not ends) if len(w) == 1 else None
            out.append(fix[0] if fix else token)
            if fix:
                share = max(share or 0.0, fix[1])
        return (" ".join(out) + (" " if ends else ""), share) if share is not None else None

    def fix(self, word, begun):
        k = (word, begun)
        if k not in self._fixes:
            self._fixes[k] = self.closest(word, begun)
        return self._fixes[k]

    def closest(self, word, begun):
        if len(word) < 4 or not word.isalpha() or word in STOPWORDS:
            return None
        i = bisect_left(self.known, word)
        if begun and i < len(self.known) and self.known[i].startswith(word) or not begun and i < len(self.known) \
                and self.known[i] == word:
            return None  # nothing to correct
        allowed = 1 if len(word) < 7 else 2
        best = None
        for rank, w in enumerate(self.by_letter.get(word[0], [])):
            for length in ((len(word) - 1, len(word), len(word) + 1) if begun else (len(w),)):
                if length > len(w) or abs(length - len(word)) > allowed:
                    continue
                d = osa(word, w[:length], allowed)
                if d <= allowed and (best is None or (d, rank) < best[:2]):
                    best = (d, rank, w[:length], w)
        if best is None:
            return None
        searched = (self.word_counts or {}).get(best[3])
        share = self.word_counts.get(word, 0) / searched if searched else 0.0
        # searched too often for a typo: a word the catalog does not know ("swift" is not "shift")
        return (best[2], share) if share < MAYBE_SHARE else None

    def structured(self, text, limit):
        """The suggestions built from the catalog."""
        text = str(text)
        tokens = text.split()
        typed = [(w, t) for t, token in enumerate(tokens) for w in words(token)]
        if not typed:
            return []
        ends = text[-1].isspace()
        done, partial = (typed, "") if ends else (typed[:-1], typed[-1][0])
        known = self.read([w for w, _ in done])["known"]
        free = 0
        while free < min(TAIL_WORDS, len(done)) and not known[len(done) - 1 - free]:
            free += 1
        # the end of the text a suggestion finishes. After a space: the longest end of words not understood that a
        # suggestion finishes ("dress for "), or the whole text when there is none. While a word is typed: every end
        # of up to TAIL_WORDS words before it, their suggestions together; when a word not understood stays right
        # before the end, only suggestions that go at the end ("glittery dre" -> "glittery dress").
        ks = range(free, -1, -1) if ends else range(min(TAIL_WORDS, len(done)), -1, -1)
        out, seen = [], set()
        for k in ks:
            if ends and not k and free:
                break
            start = len(done) - k
            first = done[start][1] if k else len(tokens) if ends else typed[-1][1]
            if start and done[start - 1][1] == first:
                continue  # the end would start inside a token ("t-sh")
            before = [(w, t) for w, t in done[:start]]
            loose = bool(before) and not self.read([w for w, _ in before])["known"][-1]
            got = self.suggest(tokens[:first], before, [w for w, _ in done[start:]] + [partial], limit, loose)
            if ends and got:
                return got
            out += [x for x in got if x["text"] not in seen and not seen.add(x["text"])]
        if not out and ends and free and not trailing_negation([w for w, _ in done]):
            # no suggestion finishes the words not understood at the end: add to the text as it is
            out = self.suggest(tokens, done, [""], limit)
        return out[:limit]

    def suggest(self, tokens, done, tail, limit, loose=False):
        """Suggestions that add to the tokens typed before the tail and finish the tail (its last word maybe begun);
        a tail of one empty word only adds. loose: the tokens end with a word not understood, so a suggestion may only
        go at the end, where it does not leave that word hanging ("dress for" + "white" -> "white dress for")."""
        reading = self.read([w for w, _ in done])
        exact = reading["unknown"] == 0
        general = tail == [""]

        def fitting(texts):
            for text in texts:
                w = list(key(text))
                if len(w) >= len(tail) and w[:len(tail) - 1] == tail[:-1] and w[len(tail) - 1].startswith(tail[-1]):
                    return text
            return None

        category = reading["category"]
        if category is None:
            return self.suggest_category(tokens, done, reading, tail, general, exact, fitting, limit)
        m = self.kept(category, reading)
        if m is None:
            m, exact = np.ones(len(self.members[category]), bool), False
        total, ix, out = int(m.sum()), self.members[category], []
        if loose:
            return []  # with a category read, a suggestion would leave the word not understood hanging
        if not general and len("".join(tail)) >= BRAND_CHARS and reading["brand"] is None:
            for b in self.brands.values():
                shown = html.unescape(b)
                if "\ufffd" not in shown and fitting([shown]):
                    n = int((m & self.mask(category, "brand", b)).sum())
                    if n:
                        out.append(self.item(tokens + [shown], "brand", n, exact, self.parse(category, reading, brand=b),
                                             (0, n), "brand", ("brand", b)))
        negation = not general and negating(tail)
        for c in self.candidates(category) + (self.negatable(category) if negation else []):
            # after a space, a phrase that reads well after the product word; while a word is typed, the word finished
            text = self.after_product(c) if general else fitting(
                c["texts"] + ([self.for_form(c)] if "concept" in c and self.for_form(c) else []))
            if text is None or c["unique"] in reading["asks"] or names_product(text, self.product_keys[category]):
                continue
            if "column" in c and (("detail", c["column"]) in reading["asks"] or c["column"] in reading["negated"]):
                continue  # a detail asked for, or left out, already
            if general and key(text)[0] in {w for w, _ in done}:
                continue  # a second "for" or "with" ("jeans for winter for women")
            if "feature" in c:
                if c["feature"] in reading["filters"]:
                    continue
                n = int((m & self.mask(category, c["feature"], c["value"])).sum())
                if n < (GENERAL_MIN if general else 1) or n == total:
                    continue  # too few results, or a filter that keeps every result
                parse = self.parse(category, reading, c["feature"], c["value"])
            else:
                if text in reading["soft"]:
                    continue
                column = self.concept_raw[ix, c["concept"]] >= CONCEPT_SCORE if "concept" in c else \
                    self.details.W[ix, c["column"]] > 0
                n = int((m & column).sum())
                if c.get("negated"):
                    listed = not tail[-1] or len(tail) == 1  # nothing of the detail typed yet ("dress witho")
                    if not n or n == total or listed and not (
                            max(DETAIL_MIN, NEGATED_SHARE * total) <= n <= NEGATED_MAX * total):
                        continue  # leaving it out would change nothing or too little, or leave too few
                    out.append(self.item(tokens + [text], c["label"], total - n, exact,
                                         self.parse(category, reading, phrase=text), (c["asked"], c["positive"], n),
                                         c["group"], c["unique"]))
                    continue
                if n < ((CONCEPT_MIN if "concept" in c else DETAIL_MIN) if general else 1):
                    continue
                parse = self.parse(category, reading, phrase=text)
            out.append(self.item(tokens + [text], c["label"], n, exact, parse, (c["asked"], n), c["group"],
                                 c["unique"]))
        return self.pick(out, general, limit)

    def negatable(self, category):
        """The details of the category written after a negation word ("without pockets", "no pockets", "with no
        pockets"), built once."""
        k = ("negated", category)
        if k not in self._candidates:
            out, columns = [], set()
            for c in self.candidates(category):
                if c["group"] == "detail" and c["column"] not in columns:
                    columns.add(c["column"])
                    name = next((t for t in c["texts"] if not t.startswith("with ")), c["texts"][0])
                    texts = [f"without {name}", f"no {name}", f"with no {name}"]
                    # ordered by how often shoppers leave the detail out, then ask for it
                    out.append(dict(label="without", group="negation", texts=texts, column=c["column"],
                                    asked=self.popularity(category, texts), positive=c["asked"],
                                    unique=("negated", c["column"]), negated=True))
            self._candidates[k] = out
        return self._candidates[k]

    def after_product(self, c):
        """How a candidate is written after the product word, or None when it does not read well there: a colour or
        material with "in", who it is for with "for", sleeves, neckline and hood with "with", an occasion or season
        with "for" ("for wedding guest"), a detail with "with"; styles, lengths and the like only before it."""
        if "feature" in c:
            k = (c["feature"], c["value"])
            if k in AFTER_TEXTS:
                return AFTER_TEXTS[k]
            return AFTER_FORMS[c["feature"]].format(c["texts"][0]) if c["feature"] in AFTER_FORMS else None
        phrased = next((t for t in c["texts"] if key(t)[:1] in (("for",), ("with",))), None)
        if phrased or "concept" not in c:
            return phrased or f"with {c['texts'][0]}"
        return self.for_form(c)

    def for_form(self, c):
        """An occasion or season after "for" ("for winter"), when shoppers write "for" before its first word."""
        name = c["texts"][0]
        if c["label"] in ("occasion", "season") and (self.model is None or self.model.bi.get("for", {}).get(
                key(name)[0])):
            return f"for {name}"
        return None

    def suggest_category(self, tokens, done, reading, tail, general, exact, fitting, limit):
        """Before a category is read: the categories whose name the tail begins, the shortest names first, or after a
        space those that fit the words typed so far, by how often shoppers ask for those words in the category; and
        brands."""
        if general and not (reading["filters"] or reading["soft"] or reading["brand"]):
            return []
        asked = " ".join(w for (w, _), known in zip(done, reading["known"]) if known)
        out = []
        for category in self.members:
            name = CATEGORY_WORDS[category][0] if general else fitting(
                sorted(CATEGORY_WORDS[category], key=lambda x: len(key(x))))
            m = self.kept(category, reading) if name else None
            if m is None or m.sum() < (GENERAL_MIN if general else 1) or not self.answers(category, reading, m):
                continue
            n = int(m.sum())
            order = (-len(key(name)), self.popularity(category, [asked]) if asked else 0, n) if general else \
                (-len(key(name)), self.popularity(category, [asked]) if asked else 0, self.category_asked[category], n)
            out.append(self.item(tokens + [name], "category", n, exact, self.parse(category, reading), order,
                                 "category", category))
        brands = []
        if not general and len("".join(tail)) >= BRAND_CHARS and reading["brand"] is None:
            for b in self.brands.values():
                shown = html.unescape(b)
                if "\ufffd" in shown or not fitting([shown]):
                    continue
                for category in self.members:
                    m = self.kept(category, reading)
                    n = int((m & self.mask(category, "brand", b)).sum()) if m is not None else 0
                    if n:
                        brands.append(self.item(tokens + [shown, CATEGORY_WORDS[category][0]], "brand", n, exact,
                                                self.parse(category, reading, brand=b), (-9, 0, 0, n), "brand",
                                                ("brand", b, category)))
        out.sort(key=lambda x: tuple(-v for v in x["_order"]))
        brands.sort(key=lambda x: -x["_order"][-1])
        return [self.clean(x) for x in (out + brands[:MAX_BRANDS])[:limit]]

    def answers(self, category, reading, m):
        """Whether enough of the products kept in the category have what the phrases read ask for: CONCEPT_MIN that
        score high on each concept, DETAIL_MIN with each detail."""
        ix = self.members[category]
        for kind, ref in reading["asks"]:
            if kind == "concept":
                if self.concept_raw is None or ref not in self.scored.get(category, ()) or int(
                        (m & (self.concept_raw[ix, self.concept_ids.index(ref)] >= CONCEPT_SCORE)).sum()) < CONCEPT_MIN:
                    return False
            elif self.details is None or int((m & (self.details.W[ix, ref] > 0)).sum()) < DETAIL_MIN:
                return False
        return True

    @staticmethod
    def item(tokens, label, count, exact, parse, order, group, unique):
        """A suggestion; its count only when every word is understood and the query has no phrase that only reorders
        the results, so that the count is the number of products that match."""
        return dict(text=" ".join(tokens), label=label, count=count if exact and not parse["residual"] else None,
                    parse=parse if exact else None, _order=order, _group=group, _unique=unique)

    @staticmethod
    def clean(x):
        return {k: v for k, v in x.items() if not k.startswith("_")}

    def pick(self, out, general, limit):
        """The most asked for first, then the most products; one suggestion per value, concept or detail, at most
        MAX_BRANDS brands. After a space at most MAX_PER_KIND of one kind, and what shoppers never ask for only while
        fewer than half of the limit are chosen."""
        out.sort(key=lambda x: tuple(-v for v in x["_order"]))
        seen, chosen, kinds = set(), [], Counter()
        for x in out:
            if x["text"] in seen or x["_unique"] in seen:
                continue
            if x["_group"] == "brand" and kinds["brand"] >= MAX_BRANDS:
                continue
            if general and (kinds[x["_group"]] >= MAX_PER_KIND or not x["_order"][0] and len(chosen) >= limit // 2):
                continue
            seen.update({x["text"], x["_unique"]})
            kinds[x["_group"]] += 1
            chosen.append(x)
            if len(chosen) == limit:
                break
        return [self.clean(x) for x in chosen]
