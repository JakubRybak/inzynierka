"""Metrics of a ranking over the judge's grades 0-3 of its first K results."""
import numpy as np

K = 10
RELEVANT = 2
BOOTSTRAP = 2000


def dcg(grades):
    return sum((2 ** g - 1) / np.log2(i + 2) for i, g in enumerate(grades))


def metrics(top, grades):
    """nDCG, MRR and P@1, where a product without a grade counts as 0, and the share of the shown products that are
    relevant (p10) or wrong (err10). None where the grades of the query cannot tell rankings apart."""
    shown = [grades.get(p) for p in top[:K]]
    got = [g or 0 for g in shown]
    ideal = dcg(sorted(grades.values(), reverse=True)[:K])
    relevant = any(g >= RELEVANT for g in grades.values())
    first = next((i for i, g in enumerate(got) if g >= RELEVANT), None)
    return dict(ndcg=dcg(got) / ideal if ideal else None,
                mrr=(0.0 if first is None else 1 / (first + 1)) if relevant else None,
                p1=float(first == 0) if relevant else None,
                p10=sum(g >= RELEVANT for g in got) / len(shown) if shown else 0.0,
                err10=sum(g == 0 for g in shown) / len(shown) if shown else None)


def bootstrap(values):
    """The mean and its 95% percentile interval over resampled queries."""
    v = np.asarray(values, dtype=float)
    means = v[np.random.default_rng(0).integers(0, len(v), (BOOTSTRAP, len(v)))].mean(axis=1)
    return v.mean(), np.percentile(means, 2.5), np.percentile(means, 97.5)
