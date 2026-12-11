"""Small statistics helpers. Every rate in this repo is reported with its Wilson interval."""

from __future__ import annotations

import math
from collections.abc import Sequence

Z_95 = 1.959963984540054


def wilson_interval(successes: int, n: int, z: float = Z_95) -> tuple[float, float]:
    """95 % Wilson score interval for a binomial rate.

    I use Wilson rather than p +/- 1.96 sqrt(p(1-p)/n) because attack success rates will
    often be 0 or close to it, where the normal approximation gives a zero-width interval.
    """
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= successes <= n:
        raise ValueError(f"successes={successes} outside [0, {n}]")
    p = successes / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def percentile(values: Sequence[float], q: float) -> float:
    """Linear interpolation between closest ranks (same as numpy's default)."""
    if not values:
        raise ValueError("empty sample")
    if not 0 <= q <= 100:
        raise ValueError("q must be in [0, 100]")
    xs = sorted(values)
    pos = (len(xs) - 1) * q / 100
    lo = math.floor(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def mcnemar_exact(only_a: int, only_b: int) -> float:
    """Two-sided exact McNemar test on paired successes.

    only_a: tasks that configuration A solves and B does not; only_b: the reverse. Tasks
    solved by both or by neither say nothing about the difference and are ignored. Under
    H0 each discordant task goes either way with probability 1/2, so the count is
    Binomial(only_a + only_b, 1/2).
    """
    if only_a < 0 or only_b < 0:
        raise ValueError("counts must be non-negative")
    n = only_a + only_b
    if n == 0:
        return 1.0
    k = min(only_a, only_b)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)
