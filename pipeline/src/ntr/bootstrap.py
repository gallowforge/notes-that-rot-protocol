"""The repository bootstrap without random draws: what the percentiles converge to when the number of draws grows without limit.

Repositories are drawn with replacement, as many as there are. For a ratio of two sums over repositories, N / D, the
event "the ratio of a replicate is at most t" is the same as "the sum of n_i - t d_i over the drawn repositories is at
most 0". That sum is a sum of R independent draws from the R values n_i - t d_i, so its distribution is the R-fold
convolution of a known discrete distribution. It is computed with a Fourier transform on a fine grid, and the percentile is
the t at which the probability reaches 2.5% or 97.5%. The result has no seed. Replicates without any denominator are left out,
as they are when one draws.

A mean of several ratios (the rate of 2026, four quarters) is not of that form; for those `mean_of_ratios` draws 200,000 replicates.
"""

from __future__ import annotations

import numpy as np

GRID = 2**14
DRAWS = 200_000
BLOCK = 5_000
SEED = 20261224

_neg = np.zeros(GRID)  # indicator of a sum at or below zero, on the circular grid
_neg[0] = 1.0
_neg[GRID // 2:] = 1.0
_NEG = np.conj(np.fft.rfft(_neg))
_WEIGHT = 2 * _NEG / GRID
_WEIGHT[[0, -1]] /= 2


def at_most_zero(c: np.ndarray) -> float:
    """P(sum <= 0) for the sum of len(c) draws with replacement from c."""
    R = len(c)
    c = c[c != 0]
    if not len(c):
        return 1.0
    mean, var = c.sum() / R, (c**2).sum() / R - (c.sum() / R) ** 2
    sd = np.sqrt(R * max(var, 0.0))
    if sd == 0:
        return float(mean <= 0)
    h = 2 * (abs(R * mean) + 14 * sd) / GRID
    x = c / h
    lo = np.floor(x)
    f = x - lo  # each value is shared between its two neighbours on the grid: the mean stays exact
    lo = lo.astype(np.int64)
    p = np.bincount(lo % GRID, weights=(1 - f) / R, minlength=GRID) + np.bincount((lo + 1) % GRID, weights=f / R, minlength=GRID)
    p[0] += 1 - len(c) / R
    z = np.fft.rfft(p)
    size = z.real**2 + z.imag**2
    k = size > np.exp(-2 * 36.0 / R)  # the rest is below 1e-15 after the power
    z = np.exp(R * (0.5 * np.log(size[k]) + 1j * np.arctan2(z.imag[k], z.real[k])))
    return float(min(1.0, max(0.0, (_WEIGHT[k] * z).real.sum())))


def below(num: np.ndarray, den: np.ndarray, t: float) -> float:
    """P(ratio of a replicate <= t), among the replicates that have a denominator."""
    R = len(den)
    empty = (1 - np.count_nonzero(den > 0) / R) ** R
    return (at_most_zero(num - t * den) - empty) / (1 - empty) if empty < 1 else float("nan")


def quantile(num: np.ndarray, den: np.ndarray, q: float) -> float:
    has = den > 0
    r = num[has] / den[has]
    lo, hi = float(r.min()), float(r.max())
    if lo == hi:
        return lo
    R, est = len(den), num.sum() / den.sum()
    se = np.sqrt(((num - est * den) ** 2).sum()) / den.sum()
    F = lambda t: below(num, den, t) - q
    if F(lo) >= 0:
        return lo
    # a bracket around the normal approximation, widened until it holds the answer
    z = 1.96 if q > 0.5 else -1.96
    a, b = max(lo, est + (z - 0.6) * se), min(hi, est + (z + 0.6) * se)
    fa, fb = F(a), F(b)
    w = 1.0
    while fa >= 0 and a > lo:
        b, fb = a, fa
        a = max(lo, a - w * se)
        fa, w = F(a), w * 2
    w = 1.0
    while fb < 0 and b < hi:
        a, fa = b, fb
        b = min(hi, b + w * se)
        fb, w = F(b), w * 2
    side = 0
    for _ in range(60):  # false position with halving, bisection when it stalls (the distribution has steps)
        if b - a <= 2e-4 * se:
            break
        m = b - fb * (b - a) / (fb - fa) if fb != fa and _ % 3 != 2 else (a + b) / 2
        m = min(max(m, a + 1e-3 * (b - a)), b - 1e-3 * (b - a))
        fm = F(m)
        if fm >= 0:
            b, fb = m, fm
            if side == 1:
                fa /= 2
            side = 1
        else:
            a, fa = m, fm
            if side == -1:
                fb /= 2
            side = -1
    return float(b)


def interval(num: np.ndarray, den: np.ndarray, scale: float = 1.0) -> list[float] | None:
    """95% percentile interval of scale * sum(num) / sum(den); den must be above zero wherever num is not zero."""
    num, den = np.asarray(num, float), np.asarray(den, float)
    if not (den > 0).any():
        return None
    return [round(scale * quantile(num, den, q), 5) for q in (0.025, 0.975)]


def p_value(num: np.ndarray, den: np.ndarray, null: float = 0.0) -> float | None:
    """Two-sided: twice the smaller probability of a replicate on either side of the null value (a replicate on it counts for both)."""
    num, den = np.asarray(num, float), np.asarray(den, float)
    if not (den > 0).any():
        return None
    return round(min(1.0, 2 * max(0.0, min(below(num, den, null), below(-num, den, -null)))), 5)


def blocks(R: int, draws: int = DRAWS, seed: int = SEED, wanted: int | None = None):
    """How often each repository is drawn, block by block. wanted: only the first so many matter; the others share one last column."""
    k = R if wanted is None or wanted >= R else wanted
    p = np.append(np.full(k, 1.0 / R), (R - k) / R) if k < R else np.full(R, 1.0 / R)
    rng = np.random.default_rng(seed)
    for i in range(0, draws, BLOCK):
        yield rng.multinomial(R, p, size=min(BLOCK, draws - i))[:, :k].astype(np.float32)


def mean_of_ratios(parts: list[tuple[np.ndarray, np.ndarray]], scale: float = 1.0, draws: int = DRAWS, seed: int = SEED) -> list[float] | None:
    """95% percentile interval of the mean of several ratios of sums over the same repositories, by drawing."""
    N, D = (np.column_stack([np.asarray(p[i], np.float32) for p in parts]) for i in (0, 1))
    keep = (N != 0).any(1) | (D != 0).any(1)
    v = []
    for W in blocks(len(N), draws, seed, int(keep.sum())):
        with np.errstate(divide="ignore", invalid="ignore"):
            v.append(((W @ N[keep]) / (W @ D[keep])).mean(axis=1))
    v = np.concatenate(v).astype(float)
    v = v[np.isfinite(v)]
    return [round(scale * float(np.percentile(v, q)), 5) for q in (2.5, 97.5)] if len(v) else None
