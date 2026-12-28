"""Agreement and uncertainty. Everything is a few lines of numpy so that it can be explained and re-derived."""

from collections.abc import Callable, Sequence

import numpy as np

SAMPLES = 10_000


def kappa(labels: Sequence[int], predictions: Sequence[int]) -> float:
    """Cohen's kappa for two binary raters: agreement beyond what their base rates would give by chance."""
    a, b = np.asarray(labels), np.asarray(predictions)
    observed = float((a == b).mean())
    expected = float(a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean()))
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def interval(values: Sequence[float], seed: int = 0) -> dict[str, float]:
    """Mean with a 95% percentile bootstrap interval over independent cases."""
    data = np.asarray(values, dtype=float)
    draws = np.random.default_rng(seed).integers(0, len(data), size=(SAMPLES, len(data)))
    low, high = np.percentile(data[draws].mean(axis=1), [2.5, 97.5])
    return {"mean": round(float(data.mean()), 3), "low": round(float(low), 3), "high": round(float(high), 3)}


def cluster_interval(
    groups: Sequence[int], statistic: Callable[[np.ndarray], float], seed: int = 0
) -> dict[str, float]:
    """Bootstrap whole groups (a paragraph and its edited copy are not independent). `statistic` receives row numbers."""
    groups = np.asarray(groups)
    rows = [np.flatnonzero(groups == g) for g in np.unique(groups)]
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(2_000):
        chosen = rng.integers(0, len(rows), size=len(rows))
        values.append(statistic(np.concatenate([rows[i] for i in chosen])))
    low, high = np.percentile(values, [2.5, 97.5])
    value = statistic(np.arange(len(groups)))
    return {"mean": round(float(value), 3), "low": round(float(low), 3), "high": round(float(high), 3)}


def wilson(successes: int, total: int) -> dict[str, float]:
    """95% interval for a proportion. Unlike the bootstrap, it is not reduced to a point at 0% or 100%."""
    if total == 0:
        return {"mean": 0.0, "low": 0.0, "high": 1.0, "n": 0}
    z, p = 1.96, successes / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * np.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    low, high = max(0.0, centre - half), min(1.0, centre + half)
    return {"mean": round(p, 3), "low": round(float(low), 3), "high": round(float(high), 3), "n": total}


def mcnemar(before: Sequence[bool], after: Sequence[bool]) -> dict[str, float]:
    """Exact test on paired yes/no results: only the cases that changed carry information."""
    from math import comb

    fixed = sum(b and not a for b, a in zip(before, after, strict=True))
    broken = sum(a and not b for b, a in zip(before, after, strict=True))
    n = fixed + broken
    p = min(1.0, 2 * sum(comb(n, k) for k in range(min(fixed, broken) + 1)) / 2**n) if n else 1.0
    return {"only_before": fixed, "only_after": broken, "p": round(p, 4)}
