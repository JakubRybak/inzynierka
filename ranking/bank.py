"""Phrase bank: routes every residual phrase to what it asks for (concepts, a shade, details, a negation)."""
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import re

import numpy as np
from scipy.stats import rankdata
from sklearn.feature_extraction.text import TfidfVectorizer

import common
from concepts import PREFIX

BANK = common.RANKING_DATA / "phrase_bank.jsonl"
VECTORS = "bank_embeddings.npz"
NEAREST = 0.86  # chosen in the bank: from 0.86 up, the nearest other phrase shares a concept and a kind in 80% of cases
CONCEPT_MATCH = 0.80
NEGATED_WORDS = 3
SHADE_IMAGE_WEIGHT = 2.0
ABSTRACT = {"occasion", "style", "season"}
DETAIL_KINDS = {"detail", "other"}
UNSATISFIABLE = re.compile(r"\b(plus[- ]?size|plus|petite|tall|big and tall|maternity|pregnan\w*|nursing|\d*x+l|xxs"
                           r"|sizes?|kids?|child(ren)?|toddlers?|boys?|girls?(?! night)|juniors?|teens?|youth|baby)\b")
NEGATION = re.compile(r"^(with\s+no|without|not|no|non|bez|nie|sin)\b[\s-]*")
PREFETCH = 30  # spans of the query embedded while the parser parses
NEGATION_VARIANTS = 6  # queries without a span that could be a negated phrase, embedded while the parser parses
SPAN_WORDS = 3  # 92% of the residual phrases of the parser benchmark have at most 3 words, 97% are spans of the query
LONE_WORDS = {"a", "an", "the", "with", "for", "and", "or", "in", "on", "of", "to", "z", "w", "na", "i", "do", "dla"}
SHADE_WORDS = {"light", "dark", "pale", "bright", "deep", "soft", "dusty", "pastel", "neon", "hot", "baby", "ice",
               "muted", "vivid", "rich"}
COLOUR = (r"(?:black|white|gr[ae]y|blue|red|green|pink|beige|brown|yellow|orange|purple|navy|burgundy|olive|khaki|"
          r"cream|ivory|tan|camel|teal|turquoise|coral|mint|lilac|lavender|maroon|rose|wash|denim)")


def percentiles(x):
    """Rank within the candidates in (0, 1]; ties share their mean rank; a constant column is neutral (0.5)."""
    x = np.asarray(x, dtype=float)
    if x.size == 0:
        return x
    if np.ptp(x) == 0:
        return np.full(x.size, 0.5)
    return rankdata(x, method="average") / x.size


def zscore(x):
    x = np.asarray(x, dtype=float)
    s = x.std()
    return (x - x.mean()) / s if s > 0 else np.zeros_like(x)


def shade_phrase(text, query):
    """"light pink" when the phrase is a lightness word ("light") that stands right before a colour ("pink") in the
    query, otherwise None."""
    if not query or text not in SHADE_WORDS:
        return None
    m = re.search(rf"\b{re.escape(text)}[\s-]+({COLOUR})\b", " ".join(query.lower().split()))
    return f"{text} {m.group(1)}" if m else None


def colour_word_before(text, query):
    """True when the phrase is a lightness word that stands right before a colour in the query."""
    return shade_phrase(text, query) is not None


def negated_text(text):
    m = NEGATION.match(text)
    return bool(m) and 0 < len(text[m.end():].split()) <= NEGATED_WORDS


def bare_phrase(text):
    """A normalized phrase without a leading negation word, when anything is left."""
    m = NEGATION.match(text)
    return text[m.end():] if m and text[m.end():].strip() else text


def without_phrases(query, phrases):
    """The query without the phrases, each matched as whole words in any case, or None when none of them is in it or
    no word would be left."""
    text, found = query, False
    for phrase in phrases:
        words = normalize_phrase(phrase).split()
        if words:
            pattern = r"(?<!\w)" + r"[\s-]+".join(map(re.escape, words)) + r"(?!\w)"
            text, n = re.subn(pattern, " ", text, flags=re.IGNORECASE)
            found = found or n > 0
    text = " ".join(text.split()).strip(" ,;:.!?-")
    return text if found and re.search(r"\w", text) else None


def negation_variants(query):
    """The query without each span that a negated residual phrase could be: a negation word followed by one to
    NEGATED_WORDS words ("bez pufiastych", "bez pufiastych rekawow"); at most NEGATION_VARIANTS."""
    words = [w for w in (w.strip(".,;:!?()\"") for w in normalize_phrase(query).split()) if w]
    spans = [" ".join(words[k:e]) for k in range(len(words))
             for e in range(k + 1, min(len(words), k + 2 + NEGATED_WORDS) + 1)]
    variants = (without_phrases(query, [s]) for s in spans if negated_text(s))
    return list(dict.fromkeys(v for v in variants if v))[:NEGATION_VARIANTS]


def product_text(p):
    return f"{p['name']}. {p.get('description') or ''}"


def normalize_phrase(phrase):
    return " ".join(phrase.lower().split())


def load_rows(path=BANK):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def embed_bank(rows, embed, folder, workers=8):
    """Embeddings of the bank phrases (query format) in folder/VECTORS, aligned with rows; only phrases missing
    there are embedded (one API call each). -> (vectors, number of new calls)."""
    path = folder / VECTORS
    known = {}
    if path.exists():
        stored = np.load(path)
        known = dict(zip(stored["phrases"].tolist(), stored["vectors"]))
    missing = [r["phrase"] for r in rows if r["phrase"] not in known]
    with ThreadPoolExecutor(workers) as pool:
        known.update(zip(missing, pool.map(lambda p: embed(common.query_text(p)), missing)))
    phrases = [r["phrase"] for r in rows]
    vectors = common.normalize(np.stack([np.asarray(known[p], np.float32) for p in phrases]))
    np.savez(path, phrases=np.array(phrases), vectors=vectors)
    return vectors, len(missing)


class BankRanker:
    def __init__(self, products, T, I, dataset, rows, vectors, embedder, concept_categories=(), concept_ids=(),
                 concept_vectors=None, colours=None, details=None, sentences=None):
        self.colours, self.details, self.sentences = colours, details, sentences
        self.rows, self.matrix = rows, common.normalize(np.asarray(vectors, np.float32))
        self.exact = {r["phrase"]: r for r in rows}
        self.stored = {r["phrase"]: i for i, r in enumerate(rows)}
        self.embedder, self.pool, self.prefetch_pool = embedder, ThreadPoolExecutor(8), ThreadPoolExecutor(PREFETCH)
        self.T, self.I = T, I
        self.has_image = np.linalg.norm(I, axis=1) > 0
        corpus = []
        for split in ("train", "validation"):
            with (dataset / f"products_{split}.csv").open(newline="", encoding="utf-8") as f:
                corpus += [product_text(r) for r in csv.DictReader(f)]
        self.tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, stop_words="english").fit(corpus)
        self.tfidf_matrix = self.tfidf.transform([product_text(p) for p in products])
        self.concept_ids = list(concept_ids)
        if not isinstance(concept_categories, dict):
            concept_categories = {c: None for c in concept_categories}
        self.scored = {c: set(self.concept_ids) if v is None else set(v) for c, v in concept_categories.items()}
        self.concept_column = {c: j for j, c in enumerate(self.concept_ids)}
        self.concepts = np.array([[p.get(PREFIX + c, np.nan) for c in self.concept_ids] for p in products],
                                 dtype=float) if self.concept_ids else np.zeros((len(products), 0))
        self.concept_E = common.normalize(np.asarray(concept_vectors, np.float32)) \
            if concept_vectors is not None and len(self.concept_ids) else None

    def english(self, text):
        """The text the text signals score: the bank's English version of a known phrase, otherwise the phrase
        without its negation."""
        if text in self.exact:
            return self.exact[text]["english"]
        return text[NEGATION.match(text).end():] if negated_text(text) else text

    def detail_text(self, text):
        """The text a phrase is matched with detail names: its English version without a negation."""
        english = self.english(text)
        m = NEGATION.match(english)
        return english[m.end():] if m and english[m.end():].strip() else english

    def bank_colour(self, row):
        """Target colour of a bank shade phrase: its hex, or only its lightness."""
        if row.get("hex"):
            return dict(name=row["phrase"], hex=row["hex"], family=row.get("family"), similarity=None)
        if row.get("lightness") in ("light", "dark"):
            return dict(name=row["phrase"], lightness=row["lightness"], family=None, similarity=None)
        return None

    @staticmethod
    def bank_lightness(row):
        """Only the lightness of a bank shade phrase, when it has one."""
        if row.get("lightness") in ("light", "dark"):
            return dict(name=row["phrase"], lightness=row["lightness"], family=None, similarity=None)
        return None

    def colour_target(self, text, vectors):
        """Target colour of a shade text: a bank shade, a dictionary name, or the nearest dictionary name."""
        if self.colours is None:
            return None
        row = self.exact.get(text)
        if row is not None and row["kind"] == "shade" and self.bank_colour(row):
            return self.bank_colour(row)
        return self.colours.target(text, (vectors or {}).get(common.query_text(text)))

    def route(self, phrase, category, vector, query=None, vectors=None, lean=False):
        """How a phrase is scored; lean leaves out the product colours and details (the sentence ranking)."""
        colours, details = (None, None) if lean else (self.colours, self.details)
        text = normalize_phrase(phrase)
        shade = shade_phrase(text, query)
        if shade:
            return dict(phrase=phrase, match="colour", similarity=None, neighbour=None, kind="shade", concepts=[],
                        concepts_unavailable=[], skipped=False, negated=False, english=text,
                        colour=self.colour_target(shade, vectors) if colours is not None else None)
        if text not in self.exact and negated_text(text):
            # the negation is read from the phrase: the rest is routed as a phrase of its own and counts with a minus
            # ("bez koronki" -> "koronki" -> lace)
            bare = bare_phrase(text)
            vector = self.matrix[self.stored[bare]] if bare in self.stored else (vectors or {}).get(common.query_text(bare))
            if vector is None:  # a detail name: its embedding is stored, so it was not fetched ("without padding")
                vector = self.stored_vector(bare)
            r = self.route(bare, category, vector, query, vectors, lean)
            return r | dict(phrase=phrase, negated=True, bare=bare)
        row, match, similarity, matched, colour = self.exact.get(text), "exact", None, [], None
        if row is None:
            sims = self.matrix @ vector
            j = int(np.argmax(sims))
            similarity = round(float(sims[j]), 3)
            row, match = (self.rows[j], "nearest") if sims[j] >= NEAREST else (None, "none")
        if row is not None and row["kind"] == "shade" and colours is not None:
            # a neighbour tells that the phrase is a shade and its lightness, not its colour ("jasnoczerwona" is
            # nearest to "jasnoniebieski")
            colour = self.bank_colour(row) if match == "exact" else \
                self.colour_target(self.english(text), vectors) or self.bank_lightness(row)
        if row is None and colours is not None:
            colour = self.colour_target(self.english(text), vectors)
            if colour:
                match, similarity = "colour name", colour["similarity"]
        detail = None
        if colour is None and details is not None and (row is None or row["kind"] in DETAIL_KINDS):
            detail = details.target((vectors or {}).get(common.query_text(self.detail_text(text))))
            if detail is None and match == "nearest":
                # a neighbour of the bank names the detail ("z haftami" -> "z haftem" -> embroidery)
                detail = details.target_of_name(bare_phrase(row["english"]))
            if row is None and detail:
                match, similarity = "detail name", detail["similarity"]
        scored = self.scored.get(category, set())
        if row is None and colour is None and detail is None and self.concept_E is not None and scored:
            sims = np.where([c in scored for c in self.concept_ids], self.concept_E @ vector, -np.inf)
            k = int(np.argmax(sims))
            if sims[k] >= CONCEPT_MATCH:
                matched, match, similarity = [self.concept_ids[k]], "concept", round(float(sims[k]), 3)
        asked = list(row["concepts"]) if row else matched
        available = bool(asked) and all(c in scored for c in asked)
        negated = (row["negated"] if match == "exact" else negated_text(text) and row["negated"] if match == "nearest"
                   else negated_text(text))
        return dict(phrase=phrase, match=match, similarity=similarity,
                    neighbour=row["phrase"] if row and match == "nearest" else None,
                    kind=row["kind"] if row else "shade" if colour else "detail" if detail else None,
                    concepts=asked if available else [],
                    concepts_unavailable=asked if asked and not available else [],
                    skipped=bool(row and row["kind"] == "size_or_audience")
                    or (row is None and bool(UNSATISFIABLE.search(text))),
                    negated=bool(negated),
                    english=self.english(text),
                    colour=colour, detail=detail)

    def colour_score(self, r, cand):
        """Percentiles of the closeness of the candidates' colours to the phrase's target colour, or None."""
        if not r.get("colour") or self.colours is None:
            return None
        return percentiles(self.colours.score(r["colour"], cand))

    def detail_raw(self, r, cand):
        """The candidates' details the phrase asks for (extent times name weight, 0 without one), or None."""
        if not r.get("detail") or self.details is None:
            return None
        return self.details.score(r["detail"], cand)

    def text_score(self, english, cand, vectors, image_weight=1.0):
        """Weighted mean of the percentiles of TF-IDF and of the similarity to the description and image embeddings;
        the image weighs image_weight against 1 for the others."""
        self.fetch([common.query_text(english), english], vectors)
        out = []
        v = self.tfidf.transform([english])
        if v.nnz:
            out.append((1.0, percentiles((self.tfidf_matrix[cand] @ v.T).toarray().ravel())))
        out.append((1.0, percentiles(self.T[cand] @ vectors[common.query_text(english)])))
        mask = self.has_image[cand]
        if mask.any():
            out.append((image_weight, percentiles(np.where(mask, self.I[cand] @ vectors[english], -1.0))))
        return sum(w * s for w, s in out) / sum(w for w, _ in out)

    def image_weight(self, r):
        """A shade is judged mainly from the image."""
        return SHADE_IMAGE_WEIGHT if r["kind"] == "shade" else 1.0

    def prefetch(self, query, lean=False):
        """Starts the embeddings the residual will probably need before the parser returns. -> {text: future}"""
        words = [w.strip(".,;:!?()\"") for w in normalize_phrase(query).split()]
        words = [w for w in words if w]
        texts = []
        for n in range(1, SPAN_WORDS + 1):
            for k in range(len(words) - n + 1):
                span = " ".join(words[k:k + n])
                if n == 1 and span in LONE_WORDS:
                    continue
                row = self.exact.get(span)
                if row is None:
                    texts.append(common.query_text(span))
                elif lean and self.stored_vector(self.sentence_text(span)) is None:
                    texts.append(common.query_text(self.sentence_text(span)))
                elif not lean and self.details is not None and row["kind"] in DETAIL_KINDS:
                    texts.append(common.query_text(self.detail_text(span)))
        texts = list(dict.fromkeys(texts))[:PREFETCH]
        return {t: self.prefetch_pool.submit(self.embedder, t) for t in texts}

    def embed(self, residual, query=None, prefetched=None, stats=None):
        """The embeddings the phrases need, in parallel."""
        texts = set()
        for phrase in residual:
            text = normalize_phrase(phrase)
            if text not in self.exact and negated_text(text):
                text = bare_phrase(text)  # routed without its negation (route)
            shade = shade_phrase(text, query)
            if shade and self.colours is not None:
                texts.add(common.query_text(shade))
            row = self.exact.get(text)
            if row is None:
                texts |= {common.query_text(text), common.query_text(self.english(text))}
            if self.details is not None and (row is None or row["kind"] in DETAIL_KINDS):
                texts.add(common.query_text(self.detail_text(text)))
        return self.fetch(texts, {}, prefetched, stats)

    def fetch(self, texts, vectors, prefetched=None, stats=None):
        """Adds the embeddings missing from vectors, taken from prefetched when started there."""
        prefetched = prefetched or {}
        missing = sorted(set(texts) - set(vectors))
        late = {t: self.pool.submit(self.embedder, t) for t in missing if t not in prefetched}
        early = [t for t in missing if t in prefetched]
        for t in early:
            try:
                vectors[t] = common.normalize(np.asarray(prefetched[t].result(), np.float32))
            except Exception:
                late[t] = self.pool.submit(self.embedder, t)
        for t, f in late.items():
            vectors[t] = common.normalize(np.asarray(f.result(), np.float32))
        if stats is not None:
            stats["phrase_embeddings_early"] = stats.get("phrase_embeddings_early", 0) + len(missing) - len(late)
            stats["phrase_embeddings_late"] = stats.get("phrase_embeddings_late", 0) + len(late)
        return vectors

    def adjustments(self, residual, cand, category, query=None, prefetched=None, stats=None):
        """Terms hybrid adds to the similarity of the whole query, as z-scores. -> (terms, routes)"""
        residual = [p for p in residual if normalize_phrase(p)]
        vectors = self.embed(residual, query, prefetched=prefetched, stats=stats)
        routes = [self.route(p, category, vectors.get(common.query_text(normalize_phrase(p))), query, vectors)
                  for p in residual]
        terms = dict(concept=[], negation=[], colour=[], detail=[])
        for r in routes:
            r["term"] = None
            if r["skipped"]:
                continue
            colour, detail = self.colour_score(r, cand), self.detail_raw(r, cand)
            conceptual = bool(r["concepts"]) and (r["kind"] in ABSTRACT or r["match"] == "concept")
            if colour is not None or detail is not None:
                r["term"] = "negation" if r["negated"] else "colour" if colour is not None else "detail"
                column = zscore(colour if colour is not None else detail)
            elif conceptual:
                r["term"], r["concepts_used"] = "negation" if r["negated"] else "concept", True
                column = zscore(self.concepts[cand][:, [self.concept_column[c] for c in r["concepts"]]].mean(axis=1))
            elif r["negated"]:
                r["term"] = "negation"
                column = zscore(self.text_score(r["english"], cand, vectors, self.image_weight(r)))
            else:
                continue
            terms[r["term"]].append(column)
        return terms, routes

    def sentence_terms(self, residual, cand, category, query=None, prefetched=None, stats=None):
        """Terms of the sentence ranking for every phrase. -> ([(term, phrase, column)], routes)"""
        residual = [p for p in residual if normalize_phrase(p)]
        texts = set()
        for phrase in residual:
            text = normalize_phrase(phrase)
            texts |= {common.query_text(t) for t in (text, bare_phrase(text), self.sentence_text(text))
                      if self.stored_vector(t) is None}
        vectors = self.fetch(texts, {}, prefetched, stats)

        def vector(text):
            stored = self.stored_vector(text)
            return stored if stored is not None else vectors[common.query_text(text)]

        terms, routes = [], []
        for phrase in residual:
            text = normalize_phrase(phrase)
            r = self.route(phrase, category, None if text in self.exact else vector(text), query, vectors, lean=True)
            r["term"] = None
            routes.append(r)
            if r["skipped"]:
                continue
            sign = -1 if r["negated"] else 1
            if r["concepts"] and (r["kind"] in ABSTRACT or r["match"] == "concept"):
                scores = self.concepts[cand][:, [self.concept_column[c] for c in r["concepts"]]].mean(axis=1)
                terms.append(("concept", phrase, sign * zscore(scores)))
                r["term"], r["concepts_used"] = "concept", True
            if self.sentences is not None:
                r["sentence_text"] = self.sentence_text(text)
                terms.append(("sentence", phrase, sign * self.sentences.phrase(vector(r["sentence_text"]), cand)))
                r["sentence"] = True
        return terms, routes

    def sentence_text(self, text):
        """The English text of a phrase, without its negation, to compare with the sentences."""
        if text not in self.exact and negated_text(text):
            text = bare_phrase(text)
        row = self.exact.get(text)
        if row is None:
            return text
        return bare_phrase(row["english"]) if row["negated"] else row["english"]

    def stored_vector(self, text):
        """The stored query-format embedding of a bank phrase or a detail name, or None."""
        if text in self.stored:
            return self.matrix[self.stored[text]]
        if self.details is not None and text in self.details.column:
            return self.details.E[self.details.column[text]]
        return None

    @staticmethod
    def base_query(query, routes):
        """The query without its negated phrases, or None: an embedding does not read a negation."""
        return without_phrases(query, [r["phrase"] for r in routes if r["negated"] and not r["skipped"]])

    @staticmethod
    def negation_variants(query):
        return negation_variants(query)
