"""
Real shopper queries for the suggestions of the search bar (ranking_data/shopper_queries.parquet, built by
offline/amazonqac.py from AmazonQAC): clothing searches of Amazon US with how often each was searched. A typed text is
finished by the most searched queries that start with it (most popular completion).
"""
from bisect import bisect_left

import numpy as np
import pandas as pd

import common

FILE = common.SEARCH_UI / "ranking_data/shopper_queries.parquet"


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
