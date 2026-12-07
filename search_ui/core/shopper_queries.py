"""
Real shopper queries for the suggestions of the search bar (ranking_data/shopper_queries.parquet, built by
offline/amazonqac.py from AmazonQAC): clothing searches of Amazon US with how often each was searched. A typed text is
finished by the most searched queries that start with it (most popular completion).
"""
from bisect import bisect_left
from collections import Counter, defaultdict
import heapq

import numpy as np
import pandas as pd

import common

FILE = common.SEARCH_UI / "suggestion_data/shopper_queries.parquet"
WORDS = common.SEARCH_UI / "suggestion_data/shopper_words.parquet"


def stem(word):
    """A word without its plural ending: "dresses" and "dress" -> "dress", "pants" -> "pant"."""
    if len(word) > 4 and word.endswith("es") and word[:-2].endswith(("ss", "x", "z", "ch", "sh")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def merge_key(words, stopwords):
    """The words of a query without stop words and plural endings, in their order: one key for "dresses for women"
    and "dress women"."""
    return tuple(stem(w) for w in words if w not in stopwords)


def load_words(path=WORDS):
    """{word: how many shopper searches have it} over every AmazonQAC clothing search, or None."""
    if not path.exists():
        return None
    d = pd.read_parquet(path)
    return dict(zip(d["word"], d["popularity"].astype(int)))


class QueryIndex:
    def __init__(self, queries, popularity, stopwords=()):
        order = sorted(range(len(queries)), key=lambda i: queries[i])
        self.text = [queries[i] for i in order]
        self.pop = np.asarray([popularity[i] for i in order], np.int64)
        self.words = [t.split() for t in self.text]
        self.stopwords = set(stopwords)
        self.word_popularity = {}
        for w, p in zip(self.words, self.pop):
            for x in set(w):
                self.word_popularity[x] = self.word_popularity.get(x, 0) + int(p)

    @classmethod
    def load(cls, path=FILE, stopwords=()):
        if not path.exists():
            return None
        d = pd.read_parquet(path)
        return cls(d["query"].tolist(), d["popularity"].tolist(), stopwords)

    def top(self, ids, k):
        ids = np.asarray(ids, int)
        if len(ids) > k:
            ids = ids[np.argpartition(-self.pop[ids], k)[:k]]
        return ids[np.argsort(-self.pop[ids], kind="stable")].tolist()

    def prefix(self, text, k):
        """The k most searched queries that start with text."""
        lo, hi = bisect_left(self.text, text), bisect_left(self.text, text + "\uffff")
        return self.top(range(lo, hi), k)


class WordModel:
    """Which word follows which in the shopper queries, weighted by how often each query was searched: after two words
    in queries of the same category, after one word in all queries, and on its own (an interpolated n-gram model). It
    finishes the word being typed, or gives the next word, so a text that no shopper query starts with still gets
    finished ("jeans for wint" -> "jeans for winter")."""

    WEIGHTS = (0.6, 0.3, 0.1)  # after two words of the category, after one word, on its own
    SCAN = 50  # words on their own looked at for a begun word
    EVIDENCE = 30  # searches with the word right after the last typed word, for the word to be suggested

    def __init__(self, queries, popularity, category_of):
        """category_of: words -> the category a query names, or None."""
        self.uni, self.bi, self.tri = Counter(), defaultdict(Counter), defaultdict(Counter)
        for q, n in zip(queries, popularity):
            w = q.split()
            category = category_of(w)
            for i, x in enumerate(w):
                self.uni[x] += n
                if i:
                    self.bi[w[i - 1]][x] += n
                if i > 1 and category:
                    self.tri[category, w[i - 2], w[i - 1]][x] += n
        self.words = sorted(self.uni)
        self.total = sum(self.uni.values())
        self.sums = {k: sum(v.values()) for k, v in self.bi.items()} | {k: sum(v.values()) for k, v in self.tri.items()}

    def next_words(self, context, begun, category, k):
        """The k likeliest words after the context words that begin with begun, among those that follow the last
        context word in at least EVIDENCE searches or the last two in a query of the category: [(word, probability)]."""
        scores, seen = defaultdict(float), set()
        a, b = ([""] + list(context))[-2:] if context else ("", "")
        for table, key, weight in ((self.tri, (category, a, b), self.WEIGHTS[0]), (self.bi, b, self.WEIGHTS[1])):
            for word, n in table.get(key, {}).items():
                if word.startswith(begun):
                    scores[word] += weight * n / self.sums[key]
                    if table is self.tri or n >= self.EVIDENCE:
                        seen.add(word)
        if begun:
            lo, hi = bisect_left(self.words, begun), bisect_left(self.words, begun + "\uffff")
            for word in heapq.nlargest(self.SCAN, self.words[lo:hi], key=self.uni.__getitem__):
                scores[word] += self.WEIGHTS[2] * self.uni[word] / self.total
        return heapq.nlargest(k, ((w, v) for w, v in scores.items() if w in seen), key=lambda x: x[1])

    def follower(self, word, share=0.6):
        """The word that follows word in at least this share and EVIDENCE of its searches ("polka" -> "dot"), or None."""
        table = self.bi.get(word)
        if not table:
            return None
        nxt, n = table.most_common(1)[0]
        return nxt if n >= self.EVIDENCE and n >= share * self.sums[word] else None
