"""Rates by claim age and calendar period: the regression model of the study and the period tables.

The hazard is taken as constant inside every combination of claim age and calendar quarter (a piecewise-exponential
model). Then events and claim-months can be added up per repository and combination, and the hazard ratios come from a
Poisson regression with log(claim-months) as offset. Claim age and calendar time are both in the model, so neither can
pass for the other. Standard errors are clustered by repository (sandwich estimator).
"""

from __future__ import annotations

import datetime as dt
from statistics import NormalDist

import math

import numpy as np

DAY = 86400.0
MONTH = 30.44
AGE_EDGES = (0.0, 7.0, 30.0, 90.0, 180.0, 365.0, 1e6)  # days since the claim was written (or, for repair, since it broke)
MIN_LEVEL_EVENTS = 5  # a period or age band with fewer events is merged with its neighbour
_N = NormalDist()
KEEP_INFLUENCE = False  # when true, every model also returns how much each repository pulls on its coefficients (used by ntr.influence)


def _q(y: int, m: int) -> float:
    return dt.datetime(y, m, 1, tzinfo=dt.timezone.utc).timestamp()


QUARTERS = [("2025Q3 and earlier", -1e12, _q(2025, 10)), ("2025Q4", _q(2025, 10), _q(2026, 1)), ("2026Q1", _q(2026, 1), _q(2026, 4)),
            ("2026Q2", _q(2026, 4), _q(2026, 7)), ("2026Q3", _q(2026, 7), _q(2026, 10)), ("2026Q4", _q(2026, 10), 1e12)]  # the last one ends with the data (ntr.lastday)
YEAR = ("2026Q1", "2026Q2", "2026Q3", "2026Q4")  # the quarters of the standardised headline rate, each with the same weight


def overlap(start: np.ndarray, end: np.ndarray, lo, hi) -> np.ndarray:
    """Months of [start, end] that fall into [lo, hi] (times in seconds)."""
    return np.clip(np.minimum(end, hi) - np.maximum(start, lo), 0.0, None) / DAY / MONTH


def split(start: np.ndarray, end: np.ndarray, event: np.ndarray, codes: np.ndarray, edges=AGE_EDGES, max_age: float | None = None) -> dict:
    """Events and claim-months per distinct row of `codes`, age band and quarter.

    start, end: seconds; event: 0/1; codes: integer matrix (first column: the repository). max_age: follow no longer than this many days."""
    end = np.maximum(end, start + 0.01 * DAY)
    event = event.astype(float)
    if max_age is not None:
        cut = start + max_age * DAY
        event = np.where(end > cut, 0.0, event)
        end = np.minimum(end, cut)
    rows, y, x = [], [], []
    for a in range(len(edges) - 1):
        lo_a, hi_a = start + edges[a] * DAY, start + edges[a + 1] * DAY
        for q, (_, lo_q, hi_q) in enumerate(QUARTERS):
            lo, hi = np.maximum(lo_a, lo_q), np.minimum(hi_a, hi_q)
            m = overlap(start, end, lo, hi)
            e = event * ((end > lo) & (end <= hi))
            keep = (m > 0) | (e > 0)
            if keep.any():
                rows.append(np.column_stack([codes[keep], np.full(keep.sum(), a), np.full(keep.sum(), q)]))
                y.append(e[keep])
                x.append(np.maximum(m[keep], 1e-5))
    R = np.concatenate(rows)
    u, inv = np.unique(R, axis=0, return_inverse=True)
    inv = inv.ravel()
    return {"codes": u[:, :-2], "age": u[:, -2], "quarter": u[:, -1], "events": np.bincount(inv, np.concatenate(y), len(u)), "months": np.bincount(inv, np.concatenate(x), len(u))}


def merged_levels(level: np.ndarray, events: np.ndarray) -> np.ndarray:
    """Merge a level with fewer than MIN_LEVEL_EVENTS events into its neighbour, so that every coefficient can be estimated."""
    lv = level.copy()
    while True:
        names = np.unique(lv)
        if len(names) < 2:
            return lv
        n = {a: events[lv == a].sum() for a in names}
        poor = [a for a in names if n[a] < MIN_LEVEL_EVENTS]
        if not poor:
            return lv
        a = min(poor, key=lambda t: n[t])
        i = list(names).index(a)
        lv[lv == a] = names[i - 1] if i else names[i + 1]


def dummies(level: np.ndarray, events: np.ndarray, name: str) -> tuple[list[np.ndarray], list[str]]:
    """Indicator columns for every level but the one with most events."""
    lv = merged_levels(level, events)
    names = np.unique(lv)
    ref = max(names, key=lambda a: events[lv == a].sum())
    return [(lv == a).astype(float) for a in names if a != ref], [f"{name}={a}" for a in names if a != ref]


def _table(b: np.ndarray, V: np.ndarray, names: list[str], interest: list[str]) -> dict:
    out = {}
    for j, n in enumerate(names):
        if n in interest:
            se = float(np.sqrt(V[j, j]))
            out[n] = {"hr": round(float(np.exp(b[j])), 4), "ci": [round(float(np.exp(b[j] - 1.96 * se)), 4), round(float(np.exp(b[j] + 1.96 * se)), 4)],
                      "p": 2 * (1 - _N.cdf(abs(b[j]) / se)) if se > 0 else None, "se": round(se, 5)}
    return out


def poisson(y: np.ndarray, months: np.ndarray, X: np.ndarray, names: list[str], repo: np.ndarray, interest: list[str]) -> dict:
    """Poisson regression with offset log(months); sandwich errors clustered by repository."""
    X = np.column_stack([np.ones(len(y)), X])
    off = np.log(months)
    b = np.zeros(X.shape[1])
    b[0] = np.log(y.sum() / months.sum())
    ll = -np.inf
    for it in range(100):
        eta = X @ b
        mu = np.exp(np.clip(eta + off, -50, 30))
        g, H = X.T @ (y - mu), (X * mu[:, None]).T @ X
        step = np.linalg.solve(H, g)
        t = 1.0
        while t > 1e-6:  # step halving: the likelihood never goes down
            b2 = b + t * step
            e2 = X @ b2 + off
            l2 = float(y @ e2 - np.exp(np.clip(e2, -50, 30)).sum())
            if l2 >= ll - 1e-9:
                break
            t /= 2
        done = abs(l2 - ll) < 1e-8 * (1 + abs(l2))
        b, ll = b2, l2
        if done:
            break
    else:
        return {"fitted": False, "why": "no convergence"}
    mu = np.exp(X @ b + off)
    A = np.linalg.inv((X * mu[:, None]).T @ X)
    u, inv = np.unique(repo, return_inverse=True)
    S = np.zeros((len(u), X.shape[1]))
    np.add.at(S, inv, X * (y - mu)[:, None])
    k = len(u)
    V = A @ (S.T @ S) @ A * (k / max(1, k - 1))
    res = {"fitted": True, "events": int(y.sum()), "claim_months": round(float(months.sum()), 1), "repositories": int(k), "hazard_ratio": _table(b, V, ["1"] + names, interest)}
    for n in interest:
        if n in names:
            j = names.index(n) + 1
            res["hazard_ratio"][n]["design_effect"] = round(float(V[j, j] / A[j, j]), 2)
            if KEEP_INFLUENCE:  # one-step change of the log hazard ratio when the repository is in the data
                res["hazard_ratio"][n]["_pull"] = dict(zip(u.tolist(), (S @ A[:, j]).tolist()))
    return res


def poisson_within(y: np.ndarray, months: np.ndarray, X: np.ndarray, names: list[str], repo: np.ndarray, interest: list[str]) -> dict:
    """The same regression with one baseline per repository (conditional likelihood): only comparisons inside a repository count."""
    u, inv = np.unique(repo, return_inverse=True)
    tot = np.bincount(inv, y)
    keep = tot[inv] > 0
    y, months, X, inv = y[keep], months[keep], X[keep], inv[keep]
    left_in, inv = np.unique(inv, return_inverse=True)
    if not len(y):
        return {"fitted": False, "why": "no events"}
    var = np.array([np.ptp(X[:, j]) > 0 for j in range(X.shape[1])])
    X, names = X[:, var], [n for n, v in zip(names, var) if v]
    n = inv.max() + 1
    Y = np.bincount(inv, y)
    b = np.zeros(X.shape[1])
    off = np.log(months)

    def parts(b):
        e = X @ b + off
        m = np.full(n, -np.inf)
        np.maximum.at(m, inv, e)
        w = np.exp(e - m[inv])
        s = np.bincount(inv, w)
        p = w / s[inv]
        return float(y @ e - Y @ (np.log(s) + m)), p

    ll, p = parts(b)
    for it in range(100):
        xb = np.zeros((n, X.shape[1]))
        np.add.at(xb, inv, X * p[:, None])
        D = X - xb[inv]
        g = D.T @ y
        H = (D * (Y[inv] * p)[:, None]).T @ D
        try:
            step = np.linalg.solve(H + 1e-9 * np.eye(len(H)), g)
        except np.linalg.LinAlgError:
            return {"fitted": False, "why": "singular"}
        t = 1.0
        while True:
            l2, p2 = parts(b + t * step)
            if l2 >= ll - 1e-9 or t < 1e-6:
                break
            t /= 2
        done = abs(l2 - ll) < 1e-8 * (1 + abs(l2))
        b, ll, p = b + t * step, l2, p2
        if done:
            break
    else:
        return {"fitted": False, "why": "no convergence"}
    S = np.zeros((n, X.shape[1]))
    np.add.at(S, inv, D * (y - Y[inv] * p)[:, None])
    A = np.linalg.pinv(H)
    V = A @ (S.T @ S) @ A * (n / max(1, n - 1))
    j_ok = [i for i in interest if i in names]
    informative = {}
    for i in j_ok:
        col = X[:, names.index(i)]
        both = np.bincount(inv, col > 0) * np.bincount(inv, col <= 0) > 0
        informative[i] = int(both.sum())
    table = _table(b, V, names, j_ok)
    if KEEP_INFLUENCE:
        for i in j_ok:
            table[i]["_pull"] = dict(zip(u[left_in].tolist(), (S @ A[:, names.index(i)]).tolist()))
    return {"fitted": True, "events": int(y.sum()), "repositories_with_events": int(n), "repositories_with_both_groups": informative, "hazard_ratio": table}


def share_trend(left: np.ndarray, when: np.ndarray, age_days: np.ndarray, repo: np.ndarray, always: bool = False) -> dict:
    """Did the share of breaking changes that leave a note stale change over calendar time?

    Linear probability models of "left stale" on the calendar quarter of the break, errors clustered by repository, in
    percentage points per quarter: crude; with the claim's age at the break (claims at risk late in the data are of other
    ages than early ones, so an age effect alone could look like a trend); and with one level per repository as well.
    The adjusted share of a quarter is the model's mean over the ages of all breaking changes in the table.
    The rule on too few events is that of every comparison: 100 breaking changes, 30 of them left stale and 30 corrected
    (always: not asked again, for a fit without some repositories)."""
    names = [q for q, _, _ in QUARTERS if q >= "2025Q4"]
    lohi = {q: (lo, hi) for q, lo, hi in QUARTERS}
    q = np.full(len(when), -1)
    for i, n in enumerate(names):
        q[(when > lohi[n][0]) & (when <= lohi[n][1])] = i
    ok = q >= 0
    y, q, repo, band = left[ok].astype(float), q[ok], repo[ok], np.digitize(age_days[ok], [7, 30, 90, 180])
    if len(np.unique(q)) < 3 or (not always and (len(y) < 100 or min(y.sum(), len(y) - y.sum()) < 30)):
        return {"fitted": False, "why": "fewer than 100 breaking changes, or fewer than 30 left stale or 30 corrected, or fewer than 3 quarters", "breaking_changes": int(len(y)), "left_stale": int(y.sum())}
    ages = [(band == b).astype(float) for b in np.unique(band)[1:]]
    _, inv = np.unique(repo, return_inverse=True)

    def fit(cols, within=False):
        X = np.column_stack(cols if within else [np.ones(len(y)), *cols])
        z = y
        if within:
            n = np.bincount(inv)
            X = X - np.column_stack([np.bincount(inv, X[:, j])[inv] / n[inv] for j in range(X.shape[1])])
            z = y - (np.bincount(inv, y) / n)[inv]
        A = np.linalg.pinv(X.T @ X)
        b = A @ (X.T @ z)
        S = np.zeros((inv.max() + 1, X.shape[1]))
        np.add.at(S, inv, X * (z - X @ b)[:, None])
        g = len(S)
        return b, A @ (S.T @ S) @ A * g / max(1, g - 1), X

    def slope(cols, within=False):
        b, V, _ = fit([q.astype(float), *cols], within)
        j = 0 if within else 1
        se = float(np.sqrt(max(V[j, j], 0)))
        z = b[j] / se if se else 0.0
        return {"points_per_quarter": round(100 * float(b[j]), 2), "ci": [round(100 * float(b[j] - 1.96 * se), 2), round(100 * float(b[j] + 1.96 * se), 2)], "p": round(math.erfc(abs(z) / math.sqrt(2)), 5)}

    d = [(q == i).astype(float) for i in np.unique(q)[1:]]
    b, _, X = fit([*d, *ages])
    adjusted = {}
    for i in np.unique(q):
        Z = X.copy()
        for j, k in enumerate(np.unique(q)[1:]):
            Z[:, 1 + j] = k == i
        adjusted[names[i]] = {"breaking_changes": int((q == i).sum()), "crude": round(float(y[q == i].mean()), 4), "adjusted_for_claim_age": round(float((Z @ b).mean()), 4)}
    return {"fitted": True, "breaking_changes": int(len(y)), "repositories": int(inv.max() + 1), "crude": slope([]), "adjusted_for_claim_age": slope(ages),
            "adjusted_for_claim_age, inside repositories": slope(ages, True), "share_left_stale": adjusted}
