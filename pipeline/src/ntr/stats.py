"""Small statistics helpers used by the pilot analysis."""

from __future__ import annotations

import math
import random
from collections import defaultdict


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float, float]:
    """(point, low, high) of a binomial proportion with the Wilson score interval."""
    if n == 0:
        return (float("nan"), float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (p, max(0.0, centre - half), min(1.0, centre + half))


def cluster_bootstrap_share(rows: list[tuple[str, int, int]], reps: int = 2000, seed: int = 7) -> tuple[float, float, float]:
    """Pooled share sum(k)/sum(n) with a percentile interval from resampling clusters.

    rows: (cluster id, k, n) per unit; clusters (repositories) are resampled with replacement,
    because claims in one repository are not independent.
    """
    by: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for cid, k, n in rows:
        by[cid][0] += k
        by[cid][1] += n
    units = list(by.values())
    tot_k, tot_n = sum(u[0] for u in units), sum(u[1] for u in units)
    if tot_n == 0:
        return (float("nan"),) * 3
    rng = random.Random(seed)
    stats = []
    m = len(units)
    for _ in range(reps):
        k = n = 0
        for _ in range(m):
            u = units[rng.randrange(m)]
            k += u[0]
            n += u[1]
        if n:
            stats.append(k / n)
    stats.sort()
    return (tot_k / tot_n, stats[int(0.025 * len(stats))], stats[min(len(stats) - 1, int(0.975 * len(stats)))])


def quantiles(xs: list[float], qs=(0.25, 0.5, 0.75)) -> list[float]:
    xs = sorted(xs)
    if not xs:
        return [float("nan")] * len(qs)
    out = []
    for q in qs:
        pos = q * (len(xs) - 1)
        lo, hi = int(math.floor(pos)), int(math.ceil(pos))
        out.append(xs[lo] + (xs[hi] - xs[lo]) * (pos - lo))
    return out
