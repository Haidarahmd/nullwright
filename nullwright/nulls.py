"""Null tests: is the result distinguishable from luck?"""
import numpy as np


def permutation_test(group_a, group_b, n_perm=10000, seed=0):
    """Two-sided permutation p-value on the difference in means.

    Shuffles the group labels, which is the correct null: "these two samples
    came from the same distribution". A single-sample test cannot answer that.
    """
    rng = np.random.default_rng(seed)
    a = np.asarray(group_a, dtype=float)
    b = np.asarray(group_b, dtype=float)
    if a.size == 0 or b.size == 0:
        return 1.0
    observed = abs(float(np.mean(a) - np.mean(b)))
    pooled = np.concatenate([a, b])
    na = a.size
    count = 0
    for _ in range(n_perm):
        shuffled = rng.permutation(pooled)
        stat = abs(float(np.mean(shuffled[:na]) - np.mean(shuffled[na:])))
        if stat >= observed:
            count += 1
    return (count + 1) / (n_perm + 1)


def placebo_p(observed, placebo_runs):
    """Fraction of placebo runs that matched or beat the real result."""
    runs = np.asarray(placebo_runs, dtype=float)
    if runs.size == 0:
        return 1.0
    return float((np.sum(runs >= observed) + 1) / (runs.size + 1))


def luck_percentile(observed, random_runs):
    """Where the real result sits among random-entry runs, 0-100."""
    runs = np.asarray(random_runs, dtype=float)
    if runs.size == 0:
        return 50.0
    return float(100.0 * np.mean(runs < observed))
