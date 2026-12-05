"""
Real shopper queries for the suggestions of the search bar (ranking_data/shopper_queries.parquet, built by
offline/amazonqac.py from AmazonQAC): clothing searches of Amazon US with how often each was searched. A typed text is
finished by the most searched queries that start with it (most popular completion), then by those that contain its
words in any order with its last word begun anywhere in them ("black dr" -> "midi black dress"). Words are compared
without plural endings, so "dress" also finds "dresses".
"""
from bisect import bisect_left

import numpy as np
import pandas as pd

import common

FILE = common.SEARCH_UI / "ranking_data/shopper_queries.parquet"
SCAN = 200  # most searched queries of each word looked at for a begun word without other words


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
        postings = {}
        for i, w in enumerate(self.words):
            for s in {stem(x) for x in w if x not in self.stopwords}:
                postings.setdefault(s, []).append(i)
        # the queries of each word, the most searched first
        self.postings = {s: np.array(sorted(ix, key=lambda i: -self.pop[i])) for s, ix in postings.items()}
        self.vocabulary = sorted(postings)
        self.stem_popularity = {s: int(self.pop[ix].sum()) for s, ix in self.postings.items()}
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

    def anywhere(self, done, begun, k):
        """The k most searched queries with every word of done, in any order, and a word that begins with begun (not
        one of the done words)."""
        stems = [stem(w) for w in done if w not in self.stopwords]
        if stems:
            lists = sorted((self.postings.get(s, np.array([], int)) for s in dict.fromkeys(stems)), key=len)
            ids = lists[0]
            for other in lists[1:]:
                ids = ids[np.isin(ids, other, assume_unique=True)]
        elif begun:
            # words that may begin with it, a plural ending aside; the most searched of them
            head = begun[:max(1, len(begun) - 2)]
            lo, hi = bisect_left(self.vocabulary, head), bisect_left(self.vocabulary, head + "\uffff")
            near = sorted(self.vocabulary[lo:hi], key=lambda s: -self.stem_popularity[s])[:SCAN]
            ids = np.unique(np.concatenate([self.postings[s][:SCAN] for s in near] or [np.array([], int)]))
        else:
            return []
        if begun:
            taken = set(stems)
            ids = [i for i in ids if any(x.startswith(begun) and stem(x) not in taken for x in self.words[i])]
        return self.top(ids, k)
