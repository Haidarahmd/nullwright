"""Null tests: is the result distinguishable from luck?

Bad input raises ValueError. It must never turn into a small p-value.
"""
import math

import numpy as np

ALTERNATIVES = ("greater", "less", "two-sided")


def _vector(values, name):
    raw = np.asarray(values)
    if raw.size and raw.dtype.kind not in "iufb":
        raise ValueError(f"{name} must be numeric")
    a = raw.astype(float)
    if a.ndim != 1:
        raise ValueError(f"{name} must be one-dimensional")
    if not np.all(np.isfinite(a)):
        raise ValueError(f"{name} contains NaN or infinity")
    if a.size and float(np.max(np.abs(a))) > 1e150:
        raise ValueError(f"{name} is too large to average safely")
    return a


def _scalar(value, name):
    return float(_vector([value], name)[0])


def _integer(value, name, low):
    if (isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer))
            or value < low):
        raise ValueError(f"{name} must be an integer >= {low}")
    return int(value)


def permutation_test(group_a, group_b, n_perm=10000, seed=0, alternative="greater",
                     block_size=1):
    """Permutation p-value on mean(a) - mean(b).

    alternative="greater" asks whether a BEATS b. A two-sided test would also reward a
    system that is reliably worse than random, so it has to be asked for.

    block_size > 1 shuffles whole contiguous blocks, for serially correlated data. Both
    lengths must be multiples of it: partial blocks are neither dropped nor mixed in.
    """
    if alternative not in ALTERNATIVES:
        raise ValueError(f"alternative must be one of {ALTERNATIVES}")
    n_perm = _integer(n_perm, "n_perm", 1)
    block_size = _integer(block_size, "block_size", 1)
    a, b = _vector(group_a, "group_a"), _vector(group_b, "group_b")
    if a.size == 0 or b.size == 0:
        return 1.0
    if a.size % block_size or b.size % block_size:
        raise ValueError("group lengths must be multiples of block_size")
    blocks = np.concatenate([a, b]).reshape(-1, block_size).mean(axis=1)
    ka, rng = a.size // block_size, np.random.default_rng(seed)

    def stat(x):
        d = float(x[:ka].mean() - x[ka:].mean())
        return d if alternative == "greater" else -d if alternative == "less" else abs(d)

    # Ties must count against the claim even when summation order changes the last bit.
    cutoff = stat(blocks) - 1e-12 * float(np.max(np.abs(blocks)))
    hits = sum(stat(rng.permutation(blocks)) >= cutoff for _ in range(n_perm))
    return (hits + 1) / (n_perm + 1)


def placebo_p(observed, placebo_runs):
    """Share of placebo runs that matched or beat the real result.

    Each run must be the same statistic as observed, over as many observations. Comparing
    a mean of 500 trades with single trades is meaningless; run_metrics() avoids that.
    """
    obs, runs = _scalar(observed, "observed"), _vector(placebo_runs, "placebo_runs")
    if runs.size == 0:
        return 1.0
    cutoff = obs - 1e-12 * max(abs(obs), float(np.max(np.abs(runs))))
    return float((np.sum(runs >= cutoff) + 1) / (runs.size + 1))


def luck_percentile(observed, random_runs):
    """Where the real result sits among random runs, 0-100.

    The same comparison as placebo_p, for reading. It is not independent evidence.
    """
    obs, runs = _scalar(observed, "observed"), _vector(random_runs, "random_runs")
    if runs.size == 0:
        return 50.0
    return float(100.0 * np.mean(runs < obs))


def run_metrics(runs, n):
    """Mean of each raw run, after checking every run has exactly n observations."""
    means = []
    for i, run in enumerate(runs):
        v = _vector(run, f"run {i}")
        if v.size != n:
            raise ValueError(f"run {i} has {v.size} observations, expected {n}")
        means.append(float(v.mean()))
    return means


def holm_bonferroni(p_values):
    """Holm step-down adjusted p-values. Pass every p-value computed, not just the best."""
    p = _vector(list(p_values), "p_values")
    if np.any((p < 0) | (p > 1)):
        raise ValueError("p-values must be between 0 and 1")
    adjusted, running = [0.0] * p.size, 0.0
    for rank, i in enumerate(np.argsort(p, kind="stable")):
        running = max(running, min(1.0, (p.size - rank) * float(p[i])))
        adjusted[i] = running
    return adjusted


def binomial_tail(k, n, p, alternative="less"):
    """Exact binomial p-value for k events in n trials under H0: event rate = p.

    The two-sided value doubles the smaller tail.
    """
    if alternative not in ALTERNATIVES:
        raise ValueError(f"alternative must be one of {ALTERNATIVES}")
    n, k, p = _integer(n, "n", 1), _integer(k, "k", 0), _scalar(p, "p")
    if k > n:
        raise ValueError("k cannot exceed n")
    if not 0.0 < p < 1.0:
        raise ValueError("p must be strictly between 0 and 1")

    def pmf(i):
        return math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
                        + i * math.log(p) + (n - i) * math.log1p(-p))

    lower = min(1.0, math.fsum(pmf(i) for i in range(0, k + 1)))
    upper = min(1.0, math.fsum(pmf(i) for i in range(k, n + 1)))
    if alternative == "two-sided":
        return min(1.0, 2.0 * min(lower, upper))
    return lower if alternative == "less" else upper
