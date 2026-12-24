"""Analysis of the study from the stream outputs (analysis plan of PROTOCOL.md).

Populations
  head        claims present at the analysed commit                                   (cross-section)
  D1          claims verified TRUE at the commit that introduced them                 (decay, repair, policy replay)
  born false  claims flagged FALSE at the commit that introduced them                 (secondary, reported apart)
Groups: "agent" = instruction files; "doc" = README and CONTRIBUTING of the same repositories over the same window.
Kinds:  path, command, version. Nothing is pooled across kinds.

Every interval comes from resampling repositories (cluster bootstrap), because claims of one repository are not
independent. Every table is repeated with each repository's contribution capped.

Run:  python -m ntr.study RUN [RUN ...]      writes data/stream/<first run>/study.json
      ... --held-out                         the repositories not seen before the protocol was fixed (confirmatory tests)
      ... --variants                         every population variant of section 8.6, one table: study_variants.json
"""

from __future__ import annotations

import gzip
import json
import random
import sys
from collections import Counter, defaultdict

import numpy as np

from . import bootstrap, labelerror, labels as label_sets, rates
from .extract import GRAMMAR_VERSION
from .head import sketch_jaccard
from .history import HISTORY_VERSION
from .lastday import LAST_DAY
from .paths import DATA_DIR
from .policy import POLICIES, SCHEMES, kind_of, replay_repo

HORIZONS = (30, 90, 180, 365)
B = 2000  # bootstrap replicates where they are still drawn: survival curves use the first B_CURVE, the correction with labels all of them
B_CURVE = 500  # bootstrap replicates for survival curves
DRAWS = bootstrap.DRAWS  # replicates for the rate of 2026, a mean of four ratios
CAP = 50  # sensitivity: at most this many claims of one kind from one repository
SEED = 20261224
REFERENCE_SIZE = {"calib": 500, "fresh215": 215}
REFERENCE = tuple(REFERENCE_SIZE)  # their files also count when copies are looked for, whichever run is analysed
MIN_EVENTS, MIN_SMALLER = 100, 30  # a comparison needs this many events in all, and this many in each group compared
KINDS = ("path", "command", "version")
GROUPS = ("agent", "doc")
FILE_TYPES = ("CLAUDE.md", "copilot", "other")  # indicator covariates of the Cox models; AGENTS.md is the reference
STRATA = ("elsewhere", "changed", "quiet")  # of the claims still in a note (ntr.labels.still_stratum)
MONTH = 30.44
FILE_AGE = (0.5, 90.0)  # days between the first commit of a file and the claim: written with the file, in its first 90 days, later
GRACE = (1, 7, 30, 60)  # days allowed for the correction; with "in the breaking commit" (0 days) the last three are always reported together
FOLLOW = 180  # H2c: only claims that could be followed for this many days


def stream_files(runs: list[str]):
    seen = set()
    for run in runs:
        for fn in sorted((DATA_DIR / "stream" / run / "repos").glob("*.json.gz")):
            if fn.name.lower() not in seen:
                seen.add(fn.name.lower())
                yield fn


def excluded_files(runs: list[str], copy_threshold: float = 0.8) -> tuple[dict, Counter]:
    """(repository, file) -> reason, for files left out of every analysis.

    mirror: the same note saved under a second tool's file name in the same repository.
    copy:   the text also appears (identical, or 80% of its word 5-grams) in another repository; such a file is
            boilerplate, not a description of its repository, and every copy is dropped.

    Copies are looked for among all repositories the study has collected, not only those analysed: a text is boilerplate
    or not whichever sample its twin is in. (Synthetic runs are compared with nothing but themselves.)
    """
    files, why, own = [], {}, set()
    extra = [] if any(r.startswith("planted-") for r in runs) else [r for r in REFERENCE if r not in runs]
    for r in extra:  # half a reference run would find fewer copies and say nothing
        if (n := sum(1 for _ in stream_files([r]))) != REFERENCE_SIZE[r]:
            raise SystemExit(f"the run {r}, in which copies are looked for, holds {n} repositories and not {REFERENCE_SIZE[r]}: finish it first")
    for fn in stream_files([*runs, *extra]):
        d = json.load(gzip.open(fn))
        if fn.parent.parent.name in runs:
            own.add(d["meta"]["full_name"])
        if d.get("gv") != GRAMMAR_VERSION:
            raise SystemExit(f"{fn.name} was produced with grammar {d.get('gv')}, this analysis is grammar {GRAMMAR_VERSION}: re-run it, versions are never mixed")
        if d.get("hv") != HISTORY_VERSION:
            raise SystemExit(f"{fn.name} was produced with history rules {d.get('hv')}, this analysis needs {HISTORY_VERSION}: re-run it, versions are never mixed")
        for f in (d.get("head") or {}).get("files", []):
            if f.get("mirror_of"):
                why[(f["repo"], f["path"])] = "mirror"
            else:
                files.append(f)
        hist = d.get("history")
        at_head = {f["path"] for f in (d.get("head") or {}).get("files", [])}
        for f in (hist or {}).get("files", []):  # comparison documents of a repository whose notes have all ended: not in the table of the latest commit
            if f.get("norm_hash") and f["fid"] not in at_head:
                files.append(dict(f, repo=d["meta"]["full_name"], path=f["fid"]))
        for f in (hist or {}).get("ended_files", []):  # files deleted before the clone: same rules, under their own identity
            if f.get("mirror_of"):
                why[(f["repo"], f["fid"])] = "mirror"
            else:
                files.append(dict(f, path=f["fid"]))
    by_hash, buckets = defaultdict(list), defaultdict(list)
    for i, f in enumerate(files):
        by_hash[f["norm_hash"]].append(i)
        for h in f.get("sketch", [])[:16]:
            buckets[h].append(i)
    for idxs in by_hash.values():
        if len({files[i]["repo"] for i in idxs}) > 1:
            for i in idxs:
                why[(files[i]["repo"], files[i]["path"])] = "copy"
    done = set()
    for idxs in buckets.values():
        if len(idxs) < 2 or len(idxs) > 400:
            continue
        for a in range(len(idxs)):
            for b in range(a + 1, len(idxs)):
                i, j = idxs[a], idxs[b]
                if files[i]["repo"] == files[j]["repo"] or (i, j) in done:
                    continue
                done.add((i, j))
                if sketch_jaccard(files[i]["sketch"], files[j]["sketch"]) >= copy_threshold:
                    why[(files[i]["repo"], files[i]["path"])] = why[(files[j]["repo"], files[j]["path"])] = "copy"
    return why, Counter(v for (repo, _), v in why.items() if repo in own)


class Curves:
    """Kaplan-Meier and Aalen-Johansen estimates at fixed horizons, re-evaluated quickly under new weights.

    cause: 0 = still under observation (censored), 1 = the event of interest, 2 = the competing event.
    """

    def __init__(self, dur: np.ndarray, cause: np.ndarray):
        self.o = np.argsort(dur, kind="stable")
        d = dur[self.o]
        self.c = cause[self.o]
        self.t, self.start = np.unique(d, return_index=True)
        self.h = np.searchsorted(self.t, HORIZONS, side="right") - 1

    def at(self, w: np.ndarray | None = None) -> dict:
        w = np.ones(len(self.o)) if w is None else w[self.o]
        if not len(w) or w.sum() == 0:
            return {}
        tot = np.add.reduceat(w, self.start)
        d1 = np.add.reduceat(w * (self.c == 1), self.start)
        d2 = np.add.reduceat(w * (self.c == 2), self.start)
        risk = w.sum() - np.concatenate([[0.0], np.cumsum(tot)[:-1]])
        h1 = np.divide(d1, risk, out=np.zeros_like(d1, dtype=float), where=risk > 0)
        h2 = np.divide(d2, risk, out=np.zeros_like(d2, dtype=float), where=risk > 0)
        s_all = np.cumprod(1 - h1 - h2)
        s_prev = np.concatenate([[1.0], s_all[:-1]])
        cif1, cif2, km = np.cumsum(s_prev * h1), np.cumsum(s_prev * h2), np.cumprod(1 - h1)
        pick = lambda a, zero: [float(a[i]) if i >= 0 else zero for i in self.h]
        after = risk - tot
        return {"km_event_free": pick(km, 1.0), "cif_event": pick(cif1, 0.0), "cif_competing": pick(cif2, 0.0), "at_risk_after": pick(after, float(w.sum()))}

    def median(self, w: np.ndarray | None = None, q: float = 0.5) -> float | None:
        w = np.ones(len(self.o)) if w is None else w[self.o]
        if not len(w) or w.sum() == 0:
            return None
        tot = np.add.reduceat(w, self.start)
        d1 = np.add.reduceat(w * (self.c == 1), self.start)
        risk = w.sum() - np.concatenate([[0.0], np.cumsum(tot)[:-1]])
        km = np.cumprod(1 - np.divide(d1, risk, out=np.zeros_like(d1, dtype=float), where=risk > 0))
        i = np.argmax(km <= 1 - q) if (km <= 1 - q).any() else None
        return float(self.t[i]) if i is not None else None


def pct(v, lo=2.5, hi=97.5):
    v = np.asarray([x for x in v if x is not None and not np.isnan(x)], dtype=float)
    return [round(float(np.percentile(v, lo)), 5), round(float(np.percentile(v, hi)), 5)] if len(v) else None


def ratio(num: np.ndarray, den: np.ndarray, W: np.ndarray, scale: float = 1.0) -> dict:
    """Pooled ratio sum(num)/sum(den) over repositories with a cluster-bootstrap percentile interval (exact, see ntr.bootstrap; W is not used)."""
    n, d = float(num.sum()), float(den.sum())
    if d == 0:
        return {"num": n, "den": d, "est": None, "ci": None, "repos": int((den > 0).sum())}
    return {"num": round(n, 3), "den": round(d, 3), "est": round(scale * n / d, 5), "ci": bootstrap.interval(num, den, scale), "repos": int((den > 0).sum())}


def corrected_false_share(pi: np.ndarray, flagged_false: dict, flagged_true: dict, seed: int = SEED) -> dict:
    """Share of real, checkable claims that are false, corrected for the checker's errors with hand labels.

    pi: bootstrap replicates of the flagged-false share among checkable claims (sampling uncertainty, by repository).
    flagged_false / flagged_true: hand-label counts in the two validated strata, keys "true", "false" and anything
    else (not a claim, cannot tell). Each stratum's label shares get a Dirichlet posterior with a Jeffreys prior
    (validation uncertainty). Every replicate pairs one draw of each, so the interval carries both.

        corrected = [pi * P(false | flagged false) + (1 - pi) * P(false | flagged true)]
                    / [pi * P(real | flagged false) + (1 - pi) * P(real | flagged true)]
    """
    pi = pi[np.isfinite(pi)]
    if not len(pi) or not sum(flagged_false.values()) or not sum(flagged_true.values()):
        return {"est": None, "ci": None}
    rng = np.random.default_rng(seed)

    def draws(c: dict) -> np.ndarray:
        other = sum(v for k, v in c.items() if k not in ("true", "false"))
        return rng.dirichlet([c.get("false", 0) + 0.5, c.get("true", 0) + 0.5, other + 0.5], size=len(pi))

    def point(c: dict) -> tuple[float, float]:
        n = sum(c.values())
        return c.get("false", 0) / n, (c.get("false", 0) + c.get("true", 0)) / n

    a, b = draws(flagged_false), draws(flagged_true)
    v = (pi * a[:, 0] + (1 - pi) * b[:, 0]) / (pi * (a[:, 0] + a[:, 1]) + (1 - pi) * (b[:, 0] + b[:, 1]))
    (af, ar), (bf, br), p0 = point(flagged_false), point(flagged_true), float(np.median(pi))
    den = p0 * ar + (1 - p0) * br
    return {"est": round((p0 * af + (1 - p0) * bf) / den, 5) if den else None, "ci": pct(v),
            "labels_flagged_false": dict(flagged_false), "labels_flagged_true": dict(flagged_true)}


def false_share(pi: float, ff: dict, ft: dict) -> float | None:
    """The point estimate of corrected_false_share at the flagged share itself."""
    part = lambda c, *keys: sum(c.get(x, 0) for x in keys) / sum(c.values())
    if not sum(ff.values()) or not sum(ft.values()):
        return None
    den = pi * part(ff, "false", "true") + (1 - pi) * part(ft, "false", "true")
    return (pi * part(ff, "false") + (1 - pi) * part(ft, "false")) / den if den else None


def _beta(rng, k: float, n: float, size: int) -> np.ndarray:
    return rng.beta(k + 0.5, n - k + 0.5, size=size)


def _missed_draws(rng, strata: dict, alive: dict, size: int, strict: bool = False) -> tuple[dict, dict]:
    """Per stratum: the share of the claims called still true that a labeller calls false, and draws of it. strict: from the claims matched at the named place when written."""
    n, k = ("labelled_strict", "false_strict") if strict else ("labelled", "false")
    use = {h: c for h, c in strata.items() if c[n] and h in alive}
    return {h: c[k] / c[n] for h, c in use.items()}, {h: _beta(rng, c[k], c[n], size) for h, c in use.items()}


def corrected_rate(ev: np.ndarray, months: np.ndarray, alive: dict, W: np.ndarray, real: tuple[int, int], strata: dict, strict: bool = True, seed: int = SEED) -> dict:
    """Events per 100 claim-months corrected in both directions: events that are not real leave, staleness the checker missed comes in.

        corrected events = events x P(real) + sum over the strata of (claims called still true at the latest commit x P(in fact false))

    alive: stratum -> per repository, the claims called still true at the latest commit that can be missed staleness (strict: those matched at
    the place the note names when they were written, `ntr.labels`). Every bootstrap replicate over repositories is
    paired with one draw of each labelled share, so the interval carries both uncertainties. The claim-months stay as observed."""
    rng = np.random.default_rng(seed)
    m0, m = _missed_draws(rng, strata, alive, len(W), strict)
    if not real[1] or any(a.sum() and h not in m0 for h, a in alive.items()):  # claims for which no label exists: no correction can be given
        return {"est": None, "ci": None}
    p = _beta(rng, *real, len(W))
    with np.errstate(divide="ignore", invalid="ignore"):
        bs = 100 * ((W @ ev) * p + sum((W @ alive[h]) * m[h] for h in m)) / (W @ months)
    add = sum(float(alive[h].sum()) * m0[h] for h in m0)
    return {"est": round(100 * float(ev.sum() * real[0] / real[1] + add) / float(months.sum()), 5), "ci": pct(bs), "events_seen": int(ev.sum()), "share_real": round(real[0] / real[1], 4), "events_missed_estimated": round(add, 1),
            "claims_that_could_be_missed_staleness": {h: int(a.sum()) for h, a in alive.items()}}


def corrected_cross_section(born_f: np.ndarray, later_f: np.ndarray, true: np.ndarray, alive: dict, W: np.ndarray, lab_born: dict, lab_event: dict, strata: dict, seed: int = SEED) -> dict:
    """RQ1 corrected: the share of real, checkable claims at the latest commit that are false.

    Claims flagged false since they were written use the labels of that stratum, claims that turned false later use the
    event labels, and claims called true use the labels of the still-true sample, each stratum weighted by its share of the claims still
    in a note (protocol, section 8.2). Here a claim that never was true at the named place counts as false, so all labels are used."""
    if not sum(lab_born.values()) or not sum(lab_event.values()) or not strata or not sum(a.sum() for a in alive.values()) or any(a.sum() and not (strata.get(h) or {}).get("labelled") for h, a in alive.items()):
        return {"est": None, "ci": None}
    rng, n = np.random.default_rng(seed), len(W)

    def dirichlet(c: dict, false_keys, true_keys) -> tuple[np.ndarray, np.ndarray, float, float]:
        a, b = sum(c.get(x, 0) for x in false_keys), sum(c.get(x, 0) for x in true_keys)
        o = sum(c.values()) - a - b
        d = rng.dirichlet([a + 0.5, b + 0.5, o + 0.5], size=n)
        return d[:, 0], d[:, 0] + d[:, 1], a / sum(c.values()), (a + b) / sum(c.values())

    bf, br, bf0, br0 = dirichlet(lab_born, ("false",), ("true",))
    ef, er, ef0, er0 = dirichlet(lab_event, ("real",), ("not_real",))
    s0, s_ = _missed_draws(rng, strata, alive, n)
    N = sum(alive[h].sum() for h in s0)
    m0, m = sum(alive[h].sum() * s0[h] for h in s0) / N, sum(alive[h].sum() * s_[h] for h in s0) / N
    B_, L_, T_ = W @ born_f, W @ later_f, W @ true
    with np.errstate(divide="ignore", invalid="ignore"):
        bs = (B_ * bf + L_ * ef + T_ * m) / (B_ * br + L_ * er + T_)
    b, l, t = born_f.sum(), later_f.sum(), true.sum()
    return {"est": round(float((b * bf0 + l * ef0 + t * m0) / (b * br0 + l * er0 + t)), 5), "ci": pct(bs), "flagged_since_written": int(b), "flagged_later": int(l), "called_true": int(t)}


def rmst(cv: Curves, w: np.ndarray | None = None, tau: float = 180.0) -> float | None:
    """Restricted mean time to the event: mean number of event-free days within the first tau days."""
    w = np.ones(len(cv.o)) if w is None else w[cv.o]
    if not len(w) or w.sum() == 0:
        return None
    tot = np.add.reduceat(w, cv.start)
    d1 = np.add.reduceat(w * (cv.c == 1), cv.start)
    risk = w.sum() - np.concatenate([[0.0], np.cumsum(tot)[:-1]])
    km = np.concatenate([[1.0], np.cumprod(1 - np.divide(d1, risk, out=np.zeros_like(d1, dtype=float), where=risk > 0))])
    t = np.concatenate([[0.0], cv.t])
    edges = np.append(np.minimum(t, tau), tau)
    return float((km * np.diff(edges)).sum())


def repo_mean(num: np.ndarray, den: np.ndarray, W: np.ndarray, scale: float = 1.0) -> dict:
    """The same quantity with every repository counted once: the mean of the repositories' own ratios (those with a denominator)."""
    has = den > 0
    if not has.any():
        return {"est": None, "ci": None, "repos": 0}
    v = np.where(has, num / np.where(has, den, 1), 0.0)
    return {"est": round(float(scale * v.sum() / has.sum()), 5), "ci": bootstrap.interval(v, has.astype(float), scale), "repos": int(has.sum())}


def concentration(x: np.ndarray) -> dict:
    """How many repositories a total really rests on: the largest share, the share of the ten largest, and Kish's effective number."""
    t = x.sum()
    if not t:
        return {"effective_repositories": 0, "largest_share": None, "top_10_share": None}
    o = np.sort(x)[::-1]
    return {"effective_repositories": round(float(t**2 / (x**2).sum()), 1), "largest_share": round(float(o[0] / t), 3), "top_10_share": round(float(o[:10].sum() / t), 3)}


def bca(num: np.ndarray, den: np.ndarray, W: np.ndarray, scale: float = 1.0) -> list | None:
    """Bias-corrected and accelerated interval of a pooled ratio (sensitivity S11); the acceleration comes from leaving out one repository."""
    from statistics import NormalDist

    N01, n, d = NormalDist(), num.sum(), den.sum()
    if not d or not n:
        return None
    with np.errstate(divide="ignore", invalid="ignore"):
        bs = scale * (W @ num) / (W @ den)
    bs = np.sort(bs[np.isfinite(bs)])
    est = scale * n / d
    part = den > 0
    jk = scale * (n - num[part]) / (d - den[part])
    u = jk.mean() - jk
    a = float((u**3).sum() / (6 * (u**2).sum() ** 1.5)) if (u**2).sum() else 0.0
    z0 = N01.inv_cdf(min(max(float((bs < est).mean()), 1 / len(bs)), 1 - 1 / len(bs)))
    out = []
    for q in (0.025, 0.975):
        z = z0 + N01.inv_cdf(q)
        out.append(round(float(np.quantile(bs, N01.cdf(z0 + z / (1 - a * z)))), 5))
    return out


def bare_name(c: dict) -> bool:
    """A file name without a folder ("config.py"). When it is first checked the program can only answer true or not checkable,
    so its "true" verdicts do not belong under a share of false claims (they do belong to decay: once true, it can become false)."""
    a = c.get("attrs") or {}
    if c["ctype"] != "path" or a.get("pre_nc"):
        return False
    return c["subtype"] == "bare" or bool(a.get("bare")) or ("/" not in c["target"] and not a.get("explicit") and c["subtype"] not in ("link", "import", "explicit", "tree"))


def to_time(s: str | None) -> float:
    import datetime as dt

    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() if s else float("nan")


def boot_p(v: np.ndarray, null: float = 0.0) -> float | None:
    """Two-sided p-value from a bootstrap distribution: twice the smaller share of replicates on either side of the null."""
    v = v[np.isfinite(v)]
    if len(v) < 100:
        return None
    lo, hi = float((v <= null).mean()), float((v >= null).mean())
    return round(min(1.0, 2 * min(lo, hi) + 1.0 / len(v)), 5)


def rate_by_repository(ev: np.ndarray, months: np.ndarray, claims: np.ndarray, W: np.ndarray) -> dict:
    """Events per 100 claim-months when every repository counts the same: each claim weighs one over the number of claims of
    its repository. (The plain mean of the repositories' own rates is useless here: one claim followed for a day decides it.)"""
    n = np.maximum(claims, 1)
    return ratio(ev / n, months / n, W, 100.0)


def periods(ri: np.ndarray, cause: np.ndarray, C: np.ndarray, R: int, W: np.ndarray) -> tuple[dict, dict]:
    """Rates and same-commit corrections by calendar quarter, and before and after the date the published cohort was scanned.

    A BREAKING CHANGE is a commit after which a claim that was true no longer holds. Either the same commit also changed
    the note (corrected at once), or it left the claim stale. Only the second kind is an event of RQ2. A note that ended in
    that very commit, as when a package is removed together with its own note, was neither: such claims are counted apart."""
    start, end = C[:, 0], np.maximum(C[:, 1], C[:, 0] + 864)
    stale, corrected, went_with, scan = cause == 1, C[:, 2] == 1, C[:, 2] == 2, C[:, 5]
    by = lambda w: np.bincount(ri, weights=w, minlength=R)
    # commits: one row per (repository, commit) that broke at least one claim
    brk = stale | corrected
    commits, cinv = np.unique(np.column_stack([ri[brk], C[brk, 3].astype(int)]), axis=0, return_inverse=True) if brk.any() else (np.zeros((0, 2), int), np.zeros(0, int))
    cinv = cinv.ravel()
    c_left = np.bincount(cinv, weights=stale[brk], minlength=len(commits)) > 0
    c_time = np.zeros(len(commits))
    c_time[cinv] = end[brk]

    def cell(lo, hi) -> tuple[dict, dict, np.ndarray, np.ndarray]:
        lo_, hi_ = np.broadcast_to(lo, start.shape), np.broadcast_to(hi, start.shape)
        ok = np.isfinite(lo_) & np.isfinite(hi_)
        inside = ok & (end > np.where(ok, lo_, 0)) & (end <= np.where(ok, hi_, 0))
        months = np.where(ok, rates.overlap(start, end, np.where(ok, lo_, 0), np.where(ok, hi_, 0)), 0.0)
        e, c, x = by(stale & inside), by(corrected & inside), by(months)
        clo, chi = np.zeros(len(commits)), np.zeros(len(commits))
        if len(commits):
            clo[cinv], chi[cinv] = np.where(ok, lo_, np.inf)[brk], np.where(ok, hi_, -np.inf)[brk]
        ci = (c_time > clo) & (c_time <= chi)
        cl = np.bincount(commits[ci, 0], weights=c_left[ci], minlength=R) if len(commits) else np.zeros(R)
        ct = np.bincount(commits[ci, 0], minlength=R).astype(float) if len(commits) else np.zeros(R)
        n = by((months > 0).astype(float))
        rate = {"repository_weighted": rate_by_repository(e, x, n, W), "claim_months": round(float(x.sum()), 1), "became_stale": int(e.sum()), "stale_per_100_claim_months": ratio(e, x, W, 100.0)}
        fix = {"breaking_changes": int((e + c).sum()), "corrected_in_the_same_commit": int(c.sum()), "not_counted_the_note_ended_in_that_commit": int((went_with & inside).sum()), "breaking_changes_per_100_claim_months": ratio(e + c, x, W, 100.0),
               "share_corrected_at_once": ratio(c, e + c, W), "share_corrected_at_once_repository_weighted": repo_mean(c, e + c, W),
               "commits": int(ct.sum()), "share_of_commits_that_left_a_claim_stale": ratio(cl, ct, W)}
        return rate, fix, (e, x, n), x

    big = 1e13
    per: dict = {"by_quarter": {}, "around_the_cohort_scan": {}}
    fixd: dict = {"by_quarter": {}, "around_the_cohort_scan": {}}
    _, fixd["all"], _, _ = cell(-big, big)
    vec = {}
    for name, lo, hi in rates.QUARTERS:
        r_, f_, parts, x = cell(lo, hi)
        if x.sum() > 0:
            per["by_quarter"][name], fixd["by_quarter"][name] = r_, f_
            vec[name] = parts
    if np.isfinite(scan).any():
        for name, lo, hi in (("before", np.where(np.isfinite(scan), -big, np.nan), scan), ("after", scan, np.where(np.isfinite(scan), big, np.nan))):
            per["around_the_cohort_scan"][name], fixd["around_the_cohort_scan"][name], *_ = cell(lo, hi)
    # the headline: every quarter of 2026 counts the same, so the number does not depend on how much follow-up happens to lie in each
    ok = [q for q in rates.YEAR if q in vec and vec[q][1].sum() > 0]
    if len(ok) == len(rates.YEAR):
        per["standardised_2026"] = {"est": round(float(np.mean([100 * vec[q][0].sum() / vec[q][1].sum() for q in ok])), 5), "ci": bootstrap.mean_of_ratios([vec[q][:2] for q in ok], 100.0, DRAWS), "quarters": list(ok)}
        eq = {q: (vec[q][0] / np.maximum(vec[q][2], 1), vec[q][1] / np.maximum(vec[q][2], 1)) for q in ok}
        per["standardised_2026_repository_weighted"] = {"est": round(float(np.mean([100 * a.sum() / b.sum() for a, b in eq.values()])), 5), "ci": bootstrap.mean_of_ratios(list(eq.values()), 100.0, DRAWS), "quarters": list(ok)}
    else:
        per["standardised_2026"] = {"est": None, "ci": None, "quarters": list(ok)}
    per["_vec"] = {q: vec[q] for q in ok}
    # is there a trend, and does it survive the claims' ages, the repositories, and a time allowed for the correction?
    age, tip = (end - start) / 86400, start + C[:, 4] * 86400
    fixd["trend_of_share_left_stale"] = {"not corrected in the breaking commit": rates.share_trend(stale[brk], end[brk], age[brk], ri[brk])}
    for days in GRACE:
        seen = brk & (end + days * 86400 <= tip)  # only breaks that could be followed that long
        fixd["trend_of_share_left_stale"][f"not corrected within {days} day{'s' * (days > 1)}"] = rates.share_trend((stale & (C[:, 6] > days))[seen], end[seen], age[seen], ri[seen])
    fixd["_vec"] = {"corrected": by(corrected), "all": by(stale | corrected)}
    fixd["_rows"] = {0: {"left": stale[brk], "when": end[brk], "age": age[brk], "repo": ri[brk], "commit": cinv}}
    for days in GRACE:
        seen = brk & (end + days * 86400 <= tip)
        fixd["_rows"][days] = {"left": (stale & (C[:, 6] > days))[seen], "when": end[seen], "age": age[seen], "repo": ri[seen]}
    return per, fixd


VARIANTS = {  # section 8.6: each changes the population or the event, then the whole analysis is repeated
    "S1": "at most 50 claims of a kind per repository, drawn at random",
    "S2c": "with the calibration slice and the pilot sample, which the main analysis leaves out",
    "S2a": "the published cohort alone", "S2b": "the fresh sample alone",
    "S3a": "copies across repositories: threshold 60%", "S3b": "copies across repositories: threshold 95%", "S3c": "copies across repositories kept",
    "S5a": "claims that became not checkable counted as events", "S5b": "claims that became not checkable counted as the competing event",
    "S6": "only claims matched exactly at the place the note names", "S7": "without tree-diagram entries",
    "S8": "claims of README and CONTRIBUTING that were there before the window opened are included",
    "S9": "only repositories followed for 90 days or more", "S10": "without notes that carry a generator marker",
    "S14": "only claims in files that exist at the latest commit", "S15": "the end of a note is not counted as a repair", "S16": "a claim found only at another place than the note names counts as stale",
    "S12a": "corrected shares from labelling pass A alone", "S12b": "corrected shares from labelling pass B alone", "S12c": "corrected shares from the items both passes agree on",
    "S12d": "corrected shares from the resolved labels without the audit of the events",
}
LABELS_OF = {"S12a": "pass_A", "S12b": "pass_B", "S12c": "both_agree_only", "S12d": "resolved"}


def reshape(r: dict, variant: str | None) -> dict | None:
    """One history row under a variant; None when the variant leaves it out."""
    if variant and variant[0] in "EI":
        return labelerror.apply(r, variant)
    if variant == "S6" and r["born_verdict"] == "true" and r["born_reason"] != "exact":
        return None
    if variant == "S7" and r["subtype"] == "tree":
        return None
    if variant == "S14" and r["last_file_ended"]:
        return None
    if variant == "S8" and r["group"] == "doc" and r["prevalent"]:
        return dict(r, prevalent=False)  # its clock starts when the window opens
    if variant == "S15" and r["event"] == "became_false" and r["repair"] == "removed" and r.get("removed_with_file"):
        return dict(r, repair="note_ended")
    if variant in ("S5a", "S5b") and r["event"] == "censored_nc" and r["born_verdict"] == "true":
        return dict(r, event="became_false", repair="unknown", repair_days=0.0) if variant == "S5a" else dict(r, event="removed_true")
    if variant == "S16" and r.get("loose_idx") is not None and r["born_verdict"] == "true":
        end = r["event_days"] if r["event_days"] is not None else r["observed_days"]
        if r["event"] == "became_false":
            rep, rd = r["repair"], (end - r["loose_days"]) + (r["repair_days"] or 0.0)
        else:
            rep, rd = ("merged" if r["moved"] else "removed") if r["event"] == "removed_true" else "still_false", end - r["loose_days"]
        return dict(r, event="became_false", event_days=r["loose_days"], false_idx=r["loose_idx"], false_reason="elsewhere", repair=rep, repair_days=rd)
    return r


def capped(items: list, key, seed: str) -> list:
    """At most CAP items of a kind, drawn at random with a seed of the repository's own (sensitivity S1)."""
    by = defaultdict(list)
    for j, x in enumerate(items):
        by[key(x)].append(j)
    keep: set[int] = set()
    for k, idx in sorted(by.items()):
        keep |= set(idx if len(idx) <= CAP else random.Random(f"{SEED}/{seed}/{k}").sample(idx, CAP))
    return [x for j, x in enumerate(items) if j in keep]


def run(runs: list[str], with_cox: bool | str = True, skip: set[str] | None = None, copy_threshold: float = 0.8, vectors: dict | None = None, variant: str | None = None) -> dict:
    """with_cox: True = all models, "main models" = without the Cox side check, False = none. variant: one of VARIANTS. vectors: when given, filled with the per-repository sums behind the estimates (used by ntr.power).
    skip: repositories left out (the held-out analysis skips those seen before the protocol was fixed).
    copy_threshold: the similarity above which a file is a copy of a file in another repository (sensitivity S3)."""
    copy_threshold = {"S3a": 0.6, "S3b": 0.95}.get(variant, copy_threshold)
    why, why_n = excluded_files(runs, copy_threshold)
    if variant == "S3c":
        why = {k: v for k, v in why.items() if v != "copy"}
    skip = {x.lower() for x in (skip or ())}
    repos: list[str] = []
    ridx: dict[str, int] = {}
    # (group, kind) -> repo -> [true, false, nc, true but never able to be false: a bare file name, which the checker calls true or not checkable]
    head = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))
    born = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))
    clock: list[tuple] = []  # per life: (time written, time of its end, corrected in the breaking commit (2: the note itself ended there), end commit, days it could be followed, scan time, 1 = in the held notes at the end)
    fixed_at_once = Counter()
    lives: list[tuple] = []  # (repo index, group, kind, days, cause, prevalent, stars, subtype)
    repairs: list[tuple] = []  # (repo index, group, kind, days, repaired)
    false_reasons, born_reasons = Counter(), Counter()
    replay: dict[int, dict] = {}
    n_meta = Counter()
    check_cost = defaultdict(lambda: [0.0, 0])  # kind -> [seconds, checks]
    fresh_of: dict[int, int] = {}  # repository index -> 1 for the fresh sample, 0 for the cohort
    at_tip: list[int] = []  # per life: 1 = in a note at the latest commit and called true, 2 = there and called false, 0 = no longer there
    broke: list[float] = []  # per stale claim: the time it became false
    covars: list[tuple] = []  # per life: (file type, days since the file was first committed when the claim was written)
    extra: list[tuple] = []  # per life: (matched exactly when written, first folder of the target)
    still_of: list[tuple] = []  # per life: (stratum of the still-true sample, matched at the named place when written)
    last_days = Counter()  # up to which day the repositories were read
    for fn in stream_files(runs):
        d = json.load(gzip.open(fn))
        name = d["meta"]["full_name"]
        if name.lower() in skip:
            n_meta["skipped (seen before the protocol was fixed)"] += 1
            continue
        if (variant == "S2a" and d["meta"].get("source") == "fresh") or (variant == "S2b" and d["meta"].get("source") != "fresh"):
            continue
        n_meta["repositories"] += 1
        last_days[d.get("last_day")] += 1
        if d.get("error"):
            n_meta["failed: " + d["error"].split(":")[0][:30]] += 1
            continue
        h = d.get("head") or {}
        ok_files = {f["path"] for f in h.get("files", []) if (name, f["path"]) not in why}
        hist = d.get("history") or {}
        if variant == "S9" and not hist.get("error"):
            fs_, ct_ = [f["first_time"] for f in hist.get("files", []) if f["group"] == "agent"], (hist.get("chain") or {}).get("times") or [0]
            if not fs_ or ct_[-1] - min(fs_) < 90 * 86400:
                n_meta["followed for less than 90 days (left out by the variant)"] += 1
                continue
        marked = {f["path"] for f in h.get("files", []) if f.get("generated_marker")}
        if variant == "S10":
            ok_files -= marked
        ok_ended = {f["fid"] for f in hist.get("ended_files", []) if (name, f["fid"]) not in why}
        has_head = any(f["group"] == "agent" and f["path"] in ok_files for f in h.get("files", []))
        if not has_head and not ok_ended:
            n_meta["no usable instruction file, now or earlier"] += 1
            continue
        if not has_head:
            n_meta["repositories whose instruction files were all deleted before the clone (kept)"] += 1
        n_meta["instruction files that ended before the clone and were followed"] += len(ok_ended)
        for f in hist.get("ended_files", []):
            if f["fid"] in ok_ended:
                n_meta["  ended because the file was " + {"deleted": "deleted", "link": "replaced by a link", "cut_to_pointer": "cut to a pointer (under 200 bytes)"}[f["end_kind"]]] += 1
        for key_, label_ in (("over_cap", "instruction files beyond the cap of 60 living"),):
            n_meta[label_] += (h.get("stats") or {}).get(key_, 0)
        en_ = (hist.get("stats") or {}).get("ended") or {}
        for key_, label_ in (("over_cap", "instruction files beyond the cap of 60 ended"), ("always_a_stub", "files with an instruction-file name that never held 200 bytes"),
                             ("renamed_into_a_file_not_followed", "files renamed into one that is not followed itself (not counted as deleted)")):
            n_meta[label_] += en_.get(key_, 0)
        n_meta["claims that moved to another instruction file in one commit (one life)"] += (hist.get("stats") or {}).get("moved_claims", 0)
        n_meta["ended instruction files left out as mirrors or copies"] += len(hist.get("ended_files", [])) - len(ok_ended)
        for l in (h.get("stats") or {}).get("links", []):
            n_meta["instruction-file names that are links: " + l["kind"]] += 1
        i = ridx[name] = len(repos)
        repos.append(name)
        here = [c for c in h.get("claims", []) if c["file"] in ok_files]
        for c in capped(here, lambda c: (c["group"], kind_of(c)), name) if variant == "S1" else here:
            if c["file"] in ok_files and not (variant == "S7" and c["subtype"] == "tree") and not (variant == "S6" and c["verdict"] == "true" and c["reason"] != "exact"):
                head[(c["group"], kind_of(c))][i][3 if c["verdict"] == "true" and bare_name(c) else ("true", "false", "nc").index(c["verdict"])] += 1
        if not hist or hist.get("error") or not hist.get("rows"):
            n_meta["no history"] += 1
            continue
        if (hist.get("stats") or {}).get("timeout"):
            n_meta["history time budget reached (excluded from history analyses)"] += 1
            continue
        def usable(x: dict) -> bool:
            if x.get("ended_sha") or x.get("file_ended"):
                return x["fid"] in ok_ended
            # a comparison document of a repository with no instruction file left is not in the HEAD table: judged by the copy rule alone
            return x["file"] in ok_files or (x["group"] == "doc" and not has_head and (name, x["file"]) not in why)

        rows = [x for r in hist["rows"] if usable(r) and (x := reshape(r, variant)) is not None]
        if variant == "S1":
            rows = capped(rows, lambda r: (r["group"], kind_of(r)), name)
        files = [f for f in hist["files"] if usable(f)]
        for k_, v_ in ((hist.get("stats") or {}).get("check_seconds") or {}).items():
            check_cost[k_][0] += v_
            check_cost[k_][1] += hist["stats"]["check_counts"][k_]
        stars = d["meta"].get("stars") or 0
        scan_t = to_time((d["meta"].get("gd") or {}).get("scanned_at"))
        tip_time = (hist.get("chain") or {}).get("times", [0])[-1]
        first_of = {(f["group"], f["fid"]): f["first_time"] for f in files}
        fresh_of[i] = int(d["meta"].get("source") == "fresh")
        for r in rows:
            g, k = r["group"], kind_of(r)
            if r["truncated"] or r["prevalent"]:
                n_meta[f"claims not followed from their first commit ({g})"] += 1
                if r["truncated"]:
                    continue
            if r["carried"]:
                n_meta[f"claims copied from a note that dropped them in the same commit ({g}; not counted as newly written)"] += 1
            if not r["prevalent"] and not r["carried"]:
                born[(g, k)][i][3 if r["born_verdict"] == "true" and bare_name(r) else ("true", "false", "nc").index(r["born_verdict"])] += 1
                if r["born_verdict"] != "true":
                    born_reasons[(g, k, r["born_verdict"], (r["born_reason"] or "").split(":")[0])] += 1
            if r["born_verdict"] != "true":
                continue
            merged = r["event"] == "removed_true" and r["moved"]  # another instruction file still says it: the observation of this copy ends, nothing was given up
            if merged:
                n_meta[f"claims dropped from one note while another still makes them ({g}; censored there)"] += 1
            cause = 0 if merged else {"became_false": 1, "removed_true": 2}.get(r["event"], 0)
            corrected = (2 if r.get("removed_with_file") else 1) if cause == 2 and r["removal_verdict"] == "false" else 0
            days = r["event_days"] if r["event_days"] is not None else r["observed_days"]
            lives.append((i, g, k, days or 0.0, cause, bool(r["prevalent"]), stars, r["subtype"] or "", bool(r["last_file_ended"]), bool(r.get("removed_with_file"))))
            clock.append((r["born_time"], r["born_time"] + (days or 0.0) * 86400, corrected, r["false_idx"] if cause == 1 and r["false_idx"] is not None else r["end_idx"], (tip_time - r["born_time"]) / 86400, scan_t,
                          r["repair_days"] if cause == 1 and r["repair"] in ("removed", "target_restored") and r["repair_days"] is not None else np.inf))
            ftype = file_type(r["file_type"])
            age = max(0.0, (r["born_time"] - first_of.get((g, r["fid"]), r["born_time"])) / 86400)
            covars.append((ftype, age))
            extra.append((r["born_reason"] == "exact", r["target"].strip("/").split("/")[0].lower()))
            still_of.append((STRATA.index(label_sets.still_stratum(r)), not label_sets.loose_from_the_start(r["born_reason"])))
            at_tip.append(0 if r["last_file_ended"] else 1 if r["event"] == "still_true" else 2 if r["repair"] == "still_false" else 0)
            if cause == 1:
                false_reasons[(g, k, (r["false_reason"] or "").split(":")[0])] += 1
                if not r["prevalent"] and r["repair"] != "unknown":  # S5a: a claim that became not checkable was not followed after that
                    repairs.append((i, g, k, r["repair_days"] or 0.0, int(r["repair"] in ("removed", "target_restored")), r["repair"], bool(r["cochange"]), bool(r.get("removed_with_file")), ftype, stars, age))
                    broke.append(r["born_time"] + (r["event_days"] or 0.0) * 86400)
        if hist.get("chain"):
            replay[i] = replay_repo([r for r in rows if not r["prevalent"]], files, hist["chain"])
    if skip and set(last_days) - {LAST_DAY}:  # the held-out analysis: every repository read up to the same day
        raise SystemExit(f"repositories read up to another day than {LAST_DAY}: {dict(last_days)}. Nothing was computed.")
    R = len(repos)
    rng = np.random.default_rng(SEED)
    W = rng.multinomial(R, np.full(R, 1.0 / R), size=B).astype(np.float32) if R else np.zeros((0, 0), dtype=np.float32)
    out: dict = {"grammar": GRAMMAR_VERSION, "history_rules": HISTORY_VERSION, "variant": variant and f"{variant}: {VARIANTS.get(variant, 'label error')}", "runs": runs, "repositories_analysed": R, "accounting": dict(n_meta), "files_excluded": dict(why_n),
                 "bootstrap": {"ratios": "exact", "rate_of_2026": DRAWS, "curves": B_CURVE, "unit": "repository"}, "horizons_days": list(HORIZONS)}

    def vec(dct, col):
        v = np.zeros(R)
        for i, x in dct.items():
            v[i] = x[col] if col is not None else x
        return v

    # 1. cross-section at HEAD
    out["head"] = {}
    for g in GROUPS:
        for k in KINDS:
            d = head.get((g, k), {})
            t, f, n, u = vec(d, 0), vec(d, 1), vec(d, 2), vec(d, 3)
            capw = np.minimum(1.0, CAP / np.maximum(1.0, t + f))
            if vectors is not None:
                vectors[("head", f"{g}/{k}")] = {"false": f, "checkable": t + f}
            out["head"][f"{g}/{k}"] = {"claims": int((t + f + n + u).sum()), "not_checkable": int(n.sum()), "not_checkable_share": ratio(n, t + f + n + u, W), "bare_names_that_cannot_be_false": int(u.sum()),
                                      "flagged_false_of_checkable": ratio(f, t + f, W), "flagged_false_bca": bca(f, t + f, W), "repository_weighted": repo_mean(f, t + f, W),
                                      "with_bare_names": ratio(f, t + f + u, W), "capped": ratio(f * capw, (t + f) * capw, W)}
    # 2. claims at the commit that introduced them (secondary analysis: born false)
    out["born"] = {}
    for g in GROUPS:
        for k in KINDS:
            d = born.get((g, k), {})
            t, f, n, u = vec(d, 0), vec(d, 1), vec(d, 2), vec(d, 3)
            out["born"][f"{g}/{k}"] = {"introduced": int((t + f + n + u).sum()), "true": int(t.sum()), "flagged_false": int(f.sum()), "not_checkable": int(n.sum()), "not_checkable_share": ratio(n, t + f + n + u, W),
                                      "bare_names_that_cannot_be_false": int(u.sum()), "flagged_false_of_checkable": ratio(f, t + f, W), "with_bare_names": ratio(f, t + f + u, W)}
    out["born_reasons"] = {f"{g}/{k}/{v}/{r}": n for (g, k, v, r), n in born_reasons.most_common(60)}
    # 2b. the same, corrected with the resolved labels (only once both labelling passes are in and resolved)
    scored = label_sets.pooled()  # every packet that has been labelled, added up
    labels = scored.get(LABELS_OF.get(variant, "resolved")) or {}
    if variant not in LABELS_OF and scored.get("audited"):
        labels = labels | {"events": scored["audited"]["events"]}  # events: the harder second look (validation/audit-events)
    out["one_label_out"] = {}
    resolved = labels.get("claims")
    if not resolved:
        out["born_corrected"] = {"status": "not computed: the resolved labels do not exist yet"}
    else:
        out["born_corrected"] = {}
        for k in KINDS:
            d = born.get(("agent", k), {})
            t, f = vec(d, 0), vec(d, 1)
            with np.errstate(divide="ignore", invalid="ignore"):
                pi = np.where(W @ (t + f) > 0, (W @ f) / (W @ (t + f)), np.nan)
            ff, ft = (resolved.get(f"{k}/false") or {}).get("labels") or {}, (resolved.get(f"{k}/true") or {}).get("labels") or {}
            out["born_corrected"][k] = corrected_false_share(pi, ff, ft)
            f0 = float(f.sum() / (t + f).sum()) if (t + f).sum() else None
            if f0 is not None and sum(ff.values()) and sum(ft.values()):
                out["one_label_out"].setdefault("share false when written", {})[k] = label_sets.one_out({"called false": ff, "called true": ft}, lambda c: false_share(f0, c["called false"], c["called true"]))
    out["cross_section_corrected"], out["decay_corrected"] = {}, {}
    # 3. decay of the D1 population
    L = np.array([(a, GROUPS.index(g), KINDS.index(k), dd, c, p, s) for a, g, k, dd, c, p, s, *_ in lives], dtype=float).reshape(-1, 7)
    ENDED = np.array([x[8] for x in lives], dtype=bool)
    WITH_FILE = np.array([x[9] for x in lives], dtype=bool)
    rs = random.Random(SEED)
    out["decay"], out["period"], out["breaking_changes"] = {}, {}, {}
    curves: dict = {}
    TIP, SO = np.array(at_tip, dtype=int), np.array(still_of, dtype=int).reshape(-1, 2)
    CL = np.array(clock, dtype=float).reshape(-1, 7)
    WC = W[:B_CURVE]
    for gi, g in enumerate(GROUPS):
        for ki, k in enumerate(KINDS):
            for label, keep_prev in (("", False), ("+prevalent", True)):
                if label and g == "agent":
                    continue
                m = (L[:, 1] == gi) & (L[:, 2] == ki) & ((L[:, 5] == 0) | keep_prev) if len(L) else np.zeros(0, bool)
                S = L[m]
                key = f"{g}/{k}{label}"
                if not len(S):
                    out["decay"][key] = {"claims": 0}
                    continue
                ri = S[:, 0].astype(int)
                ev = np.bincount(ri, weights=(S[:, 4] == 1), minlength=R)
                rm = np.bincount(ri, weights=(S[:, 4] == 2), minlength=R)
                expo = np.bincount(ri, weights=S[:, 3], minlength=R) / MONTH
                cnt = np.bincount(ri, minlength=R)
                cv = Curves(S[:, 3], S[:, 4])
                point = cv.at()
                bs = [cv.at(WC[b][ri]) for b in range(len(WC))]
                if not label:
                    j180 = HORIZONS.index(180)
                    curves[key] = {"rmst": (rmst(cv), [rmst(cv, WC[b][ri]) for b in range(len(WC))]), "cif": (point["cif_event"][j180], [x["cif_event"][j180] if x else None for x in bs])}
                curve = {name: [{"day": hz, "est": round(point[name][j], 5), "ci": pct([x[name][j] for x in bs if x])} for j, hz in enumerate(HORIZONS)]
                         for name in ("km_event_free", "cif_event", "cif_competing")}
                # sensitivity: no repository contributes more than CAP claims
                keep = np.ones(len(S), bool)
                for r_ in np.where(cnt > CAP)[0]:
                    idx = np.where(ri == r_)[0]
                    drop = rs.sample(list(idx), len(idx) - CAP)
                    keep[drop] = False
                Sc, ric = S[keep], ri[keep]
                evc = np.bincount(ric, weights=(Sc[:, 4] == 1), minlength=R)
                expc = np.bincount(ric, weights=Sc[:, 3], minlength=R) / MONTH
                bands = {}
                d_, c_ = S[:, 3], S[:, 4]
                for bname, lo, hi in (("day_0_30", 0.0, 30.0), ("day_31_180", 30.0, 180.0), ("day_181_plus", 180.0, 1e9)):
                    e_b = np.bincount(ri, weights=((c_ == 1) & (d_ > lo) & (d_ <= hi)) | ((c_ == 1) & (lo == 0) & (d_ == 0)), minlength=R)
                    x_b = np.bincount(ri, weights=np.clip(d_, lo, hi) - lo, minlength=R) / MONTH
                    bands[bname] = (e_b, x_b)
                    bands[bname + "_rate"] = ratio(e_b, x_b, W, 100.0)
                (e1, x1), (e2, x2) = bands.pop("day_0_30"), bands.pop("day_31_180")
                bands.pop("day_181_plus")
                with np.errstate(divide="ignore", invalid="ignore"):
                    rr = np.where((W @ e2 > 0) & (W @ x1 > 0), ((W @ e1) / (W @ x1)) / ((W @ e2) / (W @ x2)), np.nan)
                early_late = {"events_early": int(e1.sum()), "events_late": int(e2.sum()),
                              "rate_ratio_early_over_late": round(float((e1.sum() / x1.sum()) / (e2.sum() / x2.sum())), 4) if e2.sum() and x1.sum() else None,
                              "ci": pct(rr), "p": boot_p(np.log(rr[~np.isnan(rr) & (rr > 0)])) if np.isfinite(rr).sum() > 100 else None}
                # sensitivity: only files that still exist at the clone (what a study anchored at HEAD would see)
                sv = ~ENDED[m]
                ev_s = np.bincount(ri[sv], weights=(S[sv, 4] == 1), minlength=R)
                ex_s = np.bincount(ri[sv], weights=S[sv, 3], minlength=R) / MONTH
                top = np.sort(ev)[::-1]
                out["decay"][key] = {
                    "claims_in_files_deleted_before_the_clone": int(ENDED[m].sum()), "removed_because_the_whole_file_was_deleted": int((WITH_FILE[m] & (S[:, 4] == 2)).sum()),
                    "surviving_files_only_stale_per_100_claim_months": ratio(ev_s, ex_s, W, 100.0),
                    "claims": int(len(S)), "repositories": int((cnt > 0).sum()), "became_false": int(ev.sum()), "removed_while_true": int(rm.sum()),
                    "claim_months": round(float(expo.sum()), 1), "median_days_followed": round(float(np.median(S[:, 3])), 1),
                    "stale_per_100_claim_months": ratio(ev, expo, W, 100.0), "stale_bca": bca(ev, expo, W, 100.0), "repository_weighted": rate_by_repository(ev, expo, cnt, W),
                    "event_concentration": concentration(ev), "capped_stale_per_100_claim_months": ratio(evc, expc, W, 100.0),
                    "share_of_events_in_top_10_repositories": round(float(top[:10].sum() / ev.sum()), 3) if ev.sum() else None,
                    "rates_by_claim_age": bands, "early_vs_late": early_late,
                    "repositories_with_an_event": int((ev > 0).sum()), "at_risk_after": [round(x) for x in point["at_risk_after"]], **curve,
                }
                if not label and g == "agent" and labels.get("missed_staleness", {}).get(k) and (labels.get("events") or {}).get(k):
                    el, ms, sf = labels["events"][k]["labels"], labels["missed_staleness"][k]["strata"], resolved[f"{k}/false"]["labels"]
                    real, n_ev = el.get("real", 0), sum(el.values())
                    here_ = lambda strict: {h: np.bincount(ri, weights=(TIP[m] == 1) & (SO[m, 0] == j) & (SO[m, 1] | (not strict)), minlength=R) for j, h in enumerate(STRATA)}
                    alive_, loose_ = here_(True), here_(False)
                    out["decay_corrected"][k] = corrected_rate(ev, expo, alive_, W, (real, n_ev), ms) | {"all claims, also those never matched at the named place": corrected_rate(ev, expo, loose_, W, (real, n_ev), ms, strict=False)}
                    later_ = np.bincount(ri, weights=TIP[m] == 2, minlength=R)
                    h_ = head.get((g, k), {})
                    born_, called_ = np.maximum(0, vec(h_, 1) - later_), vec(h_, 0)
                    out["cross_section_corrected"][k] = corrected_cross_section(born_, later_, called_, loose_, W, sf, el, ms)
                    if out["decay_corrected"][k]["est"] is not None:
                        cells = {"events": el} | {f"still true, {h}": {"false": ms[h][b], "true": ms[h][a] - ms[h][b]} for h in ms for a, b in (("labelled_strict", "false_strict"),)}
                        add_ = lambda c, al: sum(al[h].sum() * c[f"still true, {h}"]["false"] / max(1, sum(c[f"still true, {h}"].values())) for h in ms)
                        out["one_label_out"].setdefault("gone stale per 100 claim-months, all follow-up", {})[k] = label_sets.one_out(cells, lambda c: 100 * (ev.sum() * c["events"].get("real", 0) / sum(c["events"].values()) + add_(c, alive_)) / expo.sum())
                    if out["cross_section_corrected"][k]["est"] is not None:
                        cells = {"events": el, "false since written": sf} | {f"still true, {h}": {"false": ms[h]["false"], "true": ms[h]["labelled"] - ms[h]["false"]} for h in ms}
                        b0, l0, t0, N0 = born_.sum(), later_.sum(), called_.sum(), sum(x.sum() for x in loose_.values())
                        P_ = lambda c, *keys: sum(c.get(x, 0) for x in keys) / sum(c.values())
                        out["one_label_out"].setdefault("share false at the latest commit", {})[k] = label_sets.one_out(cells, lambda c: (b0 * P_(c["false since written"], "false") + l0 * P_(c["events"], "real") + t0 * add_(c, loose_) / N0)
                                                                                                                       / (b0 * P_(c["false since written"], "false", "true") + l0 * P_(c["events"], "real", "not_real") + t0))
                if not label:
                    per, brk = periods(ri, S[:, 4], CL[m], R, W)
                    out["period"][key], out["breaking_changes"][key] = per, brk
                    if vectors is not None:
                        vectors[("period", key)] = per.pop("_vec")
                        vectors[("broken", key)] = brk.pop("_vec")
                        vectors[("breaking changes", key)] = brk.pop("_rows")
                    else:
                        per.pop("_vec"), brk.pop("_vec"), brk.pop("_rows")
                if vectors is not None:
                    vectors[("decay", key)] = {"events": ev, "months": expo, "early": (e1, x1), "late": (e2, x2)}
    # differences between groups in the same bootstrap replicates: mean event-free days within 180 days, and share that has gone stale by day 180
    out["contrasts_at_180_days"] = {}
    for a, b in (("agent/command", "agent/path"), ("agent/version", "agent/path"), *((f"doc/{k}", f"agent/{k}") for k in KINDS)):
        if a in curves and b in curves:
            out["contrasts_at_180_days"][f"{a} minus {b}"] = {
                name: {"est": round(curves[a][q][0] - curves[b][q][0], 4), "ci": pct([x - y for x, y in zip(curves[a][q][1], curves[b][q][1]) if x is not None and y is not None])}
                for name, q in (("event_free_days", "rmst"), ("share_gone_stale", "cif"))}
    out["became_false_reasons"] = {f"{g}/{k}/{r}": n for (g, k, r), n in false_reasons.most_common(40)}
    # 4. repair
    out["repair"] = {}
    for g in GROUPS:
        for k in KINDS:
            S = [x for x in repairs if x[1] == g and x[2] == k]
            if not S:
                out["repair"][f"{g}/{k}"] = {"events": 0}
                continue
            ri = np.array([x[0] for x in S])
            rep = np.bincount(ri, weights=[x[4] for x in S], minlength=R)
            n = np.bincount(ri, minlength=R)
            if vectors is not None:
                vectors[("repair", f"{g}/{k}")] = {"repaired": rep, "events": n}
            cv = Curves(np.array([x[3] for x in S]), np.array([x[4] for x in S]))
            meds = [cv.median(WC[b][ri]) for b in range(len(WC))]
            pt = cv.at()
            out["repair"][f"{g}/{k}"] = {
                "events": len(S), "repaired": ratio(rep, n, W), "how": dict(Counter(x[5] for x in S)),
                "repaired_only_because_the_whole_file_was_deleted": sum(1 for x in S if x[7]),
                "repaired_not_counting_whole_file_deletions": ratio(np.bincount(ri, weights=[x[4] and not x[7] for x in S], minlength=R), n, W),
                "repaired_in_the_commit_that_broke_it_or_same_day": round(sum(1 for x in S if x[4] and x[3] < 1) / len(S), 4),
                "median_days_to_repair": cv.median(), "median_ci": pct([x for x in meds if x is not None]) if sum(x is not None for x in meds) > 0.9 * len(meds) else None,
                "still_unrepaired_after": [{"day": hz, "est": round(pt["km_event_free"][j], 4)} for j, hz in enumerate(HORIZONS)],
            }
    out["check_cost"] = {k: {"checks": n, "mean_milliseconds": round(1000 * sec / n, 3) if n else None} for k, (sec, n) in sorted(check_cost.items())}
    # 5. policy replay
    out["replay"] = {}
    for s in SCHEMES:
        for g in GROUPS:
            for k in KINDS:
                U, ST = np.zeros(R), np.zeros(R)
                P = {p: np.zeros((3, R)) for p in POLICIES}
                for i, rep in replay.items():
                    for fkey, kinds in rep.get(s, {}).items():
                        if not fkey.startswith(g) or k not in kinds:
                            continue
                        cell = kinds[k]
                        U[i] += cell["uses"]
                        ST[i] += cell["stale"]
                        for p, x in cell["policies"].items():
                            P[p][:, i] += x
                if U.sum() == 0:
                    continue
                if vectors is not None:
                    vectors[("replay", f"{s}/{g}/{k}")] = {"uses": U, "stale": ST, "policies": P}
                cap_u = np.percentile(U[U > 0], 95)
                cw = np.minimum(1.0, cap_u / np.maximum(U, 1.0))
                cell = {"uses": int(U.sum()), "stale_uses": int(ST.sum()), "repositories": int((U > 0).sum()), "repositories_with_stale_uses": int((ST > 0).sum()),
                        "stale_per_1000_uses": ratio(ST, U, W, 1000.0), "stale_per_1000_uses_repository_weighted": repo_mean(ST, U, W, 1000.0),
                        "stale_use_concentration": concentration(ST), "policies": {}}
                for p in POLICIES:
                    c, fa, ch = P[p]
                    cell["policies"][p] = {
                        "recall_repository_weighted": repo_mean(c, ST, W), "false_alarm_rate_repository_weighted": repo_mean(fa, U - ST, W), "checks_per_use_repository_weighted": repo_mean(ch, U, W),
                        "missed_per_1000_uses_repository_weighted": repo_mean(ST - c, U, W, 1000.0),
                        "recall": ratio(c, ST, W), "false_alarm_rate": ratio(fa, U - ST, W), "checks_per_use": ratio(ch, U, W),
                        "missed_per_1000_uses": ratio(ST - c, U, W, 1000.0), "capped_recall": ratio(c * cw, ST * cw, W),
                        "capped_missed_per_1000_uses": ratio((ST - c) * cw, U * cw, W, 1000.0),
                    }
                def diff(numa, numb, den, null=0.0):  # two policies on the same uses
                    if not den.sum():
                        return {"est": None, "ci": None, "p": None}
                    return {"est": round(float((numa - numb).sum() / den.sum()), 5), "ci": bootstrap.interval(numa - numb, den), "p": bootstrap.p_value(numa - numb, den, null)}

                def diff_rw(numa, numb, den, null=0.0):  # the same, every repository counted once
                    has = den > 0
                    v = np.where(has, (numa - numb) / np.where(has, den, 1), 0.0)
                    return {**repo_mean(numa - numb, den, W), "p": bootstrap.p_value(v, has.astype(float), null)}

                both = lambda i, a, b, den, null=0.0: {"by_use": diff(P[a][i], P[b][i], den, null), "by_repository": diff_rw(P[a][i], P[b][i], den, null)}
                ts = P["touched-struct"]
                cell["tests"] = {
                    "H4 checks per use, structural trigger minus 7-day time-to-live": both(2, "trigger-struct+check", "ttl-7d", U, H4_MARGIN),  # p: against the margin
                    "stale uses missed by the 7-day time-to-live": {"by_use": ratio(ST - P["ttl-7d"][0], ST, W), "by_repository": repo_mean(ST - P["ttl-7d"][0], ST, W)},
                    "recall, every 50 commits minus combined": both(0, "every-50-commits", "trigger+check", ST),
                    "structural touch minus age limit": {a: {"false_alarm_rate": diff(ts[1], P[a][1], U - ST), "recall": diff(ts[0], P[a][0], ST),
                                                             "false_alarm_rate_by_repository": diff_rw(ts[1], P[a][1], U - ST), "recall_by_repository": diff_rw(ts[0], P[a][0], ST)}
                                                         for a in ("age>30d", "age>90d")},
                }
                out["replay"][f"{s}/{g}/{k}"] = cell
    if vectors is not None:
        vectors["repos"], vectors["lives"], vectors["repairs"], vectors["covars"], vectors["fresh_of"] = repos, L, repairs, covars, fresh_of
        vectors["model inputs"] = (L, CL, covars, extra, repairs, broke, fresh_of)
    # 6. hazard models with claim age and calendar quarter, and the confirmatory family
    if with_cox:
        out["models"] = models(L, CL, covars, extra, repairs, broke, fresh_of)
        if with_cox != "main models":
            out["cox_without_period"] = cox(L, repos, repairs, fresh_of, covars)
        out["confirmatory"] = confirm(out)
    return out


# The confirmatory tests: questions the pilot and the slice left open. What a p-value means for the answer is decided in one place, `ntr.verdict`.
OPEN = ("H2d hazard, comparison documents against instruction files (path)", "H3a repair, command against path", "H3b repair, version against path",
        "H4 structural trigger costs at most the margin more than a 7-day time-to-live (path)")
# Asked like the others and reported as estimates: 4,000 repositories cannot answer them (section 4.6)
ESTIMATES = ("H2b hazard, command against path", "H4 difference in checks per use, structural trigger minus 7-day time-to-live (command)")
RATIOS = {OPEN[0]: ("group/path", "doc"), OPEN[1]: ("repair_kinds", "command"), OPEN[2]: ("repair_kinds", "version"), ESTIMATES[0]: ("kinds", "command")}  # name -> (model, term)
DIFFERENCES = {OPEN[3]: "path", ESTIMATES[1]: "command"}  # name -> kind of claim
H4_MARGIN = 0.02  # checks per use: one check in fifty uses


def confirm(out: dict) -> dict:
    """The uncorrected p-values of the confirmatory tests, and the slice's findings to be repeated (estimates, no test). No conclusion."""
    M = out["models"]

    def hr(model, var):
        m = M.get(model) or {}
        return m["hazard_ratio"][var] if m.get("fitted") and var in m["hazard_ratio"] else None

    pv: dict = {name: (h := hr(*RATIOS[name])) and h["p"] for name in OPEN[:3]}
    cell = out["replay"].get(f"commits/agent/{DIFFERENCES[OPEN[3]]}")
    t = cell["tests"]["H4 checks per use, structural trigger minus 7-day time-to-live"] if cell else None
    ways = [t[w] for w in ("by_use", "by_repository")] if t and t["by_use"]["est"] is not None else None
    pv[OPEN[3]] = both_ways([(w["est"], w["p"]) for w in ways])[0] if ways else None
    rep = {"H2a version against path": hr("kinds", "version")}
    for k in KINDS:
        rep[f"H2c first 30 days against days 31 to 180, period in the model ({k})"] = hr(f"early/{k}", "early")
        b = out["breaking_changes"].get(f"agent/{k}") or {}
        rep[f"H3c share corrected in the breaking commit, last against first quarter of 2026 ({k})"] = {q: (b.get("by_quarter", {}).get(q) or {}).get("share_corrected_at_once") for q in ("2026Q1", "2026Q4")}
    return {"p_values": pv, "weightings_H4": ways and {w: x["est"] for w, x in zip(("by_use", "by_repository"), ways)}, "replications": rep}


def both_ways(ways: list[tuple[float, float]]) -> tuple[float, int]:
    """One p-value for H4 from its two weightings (estimate, two-sided p against the margin), and the side it speaks for: -1 below the margin, +1 above.

    Both below: the larger p, since both have to be shown. Otherwise the trigger may cost more in at least one weighting: twice the smallest p of those above."""
    above = [p for e, p in ways if e >= H4_MARGIN]
    return (min(1.0, 2 * min(above)), 1) if above else (max(p for _, p in ways), -1)


TOO_FEW = f"not enough events (fewer than {MIN_EVENTS} in total or fewer than {MIN_SMALLER} in the smallest group compared)"


def not_enough(events: np.ndarray, groups: list[np.ndarray]) -> dict | None:
    """The one rule for every comparison: enough events in all, and in each group compared, counted in the follow-up the model uses."""
    n, few = int(events.sum()), min(int(events[g].sum()) for g in groups)
    return {"fitted": False, "why": TOO_FEW, "events": n, "events_smallest_group": few} if n < MIN_EVENTS or few < MIN_SMALLER else None


def models(L: np.ndarray, C: np.ndarray, covars: list[tuple], extra: list[tuple], repairs: list[tuple], broke: list[float], fresh_of: dict, only: set[str] | None = None, drop: set[int] | None = None) -> dict:
    """Piecewise-exponential models: hazard ratios with claim age and calendar quarter in every model, errors clustered by repository.

    only: fit just these models. drop: leave these repositories (by index) out (both used by ntr.influence)."""
    res: dict = {}
    if not len(L):
        return res
    if drop:
        keep = ~np.isin(L[:, 0].astype(int), list(drop))
        L, C, covars, extra = L[keep], C[keep], [c for c, k in zip(covars, keep) if k], [c for c, k in zip(extra, keep) if k]
        left = [(x, t) for x, t in zip(repairs, broke) if x[0] not in drop]
        repairs, broke = [x for x, _ in left], [t for _, t in left]
    stars = {int(r): float(np.log10(s + 1)) for r, s in zip(L[:, 0], L[:, 6])}
    ft = np.array([(*FILE_TYPES, "AGENTS.md").index(c[0]) for c in covars])
    fage = np.digitize([c[1] for c in covars], FILE_AGE)  # written with the file, in its first 90 days, later
    exact = np.array([x[0] for x in extra], dtype=bool)
    own = L[:, 5] == 0  # the introduction was observed

    def fit(name, mask, code_cols, build, interest, small, event=None, max_age=None, start=None, end=None, within=False):
        """code_cols: integer columns after the repository; build(cells) -> (columns, names) of the terms of interest and the covariates;
        small(cells) -> the groups compared, for the rule on too few events (not applied again when repositories are left out)."""
        if only and name not in only:
            return
        e = (L[:, 4] == 1) if event is None else event
        st, en = (C[:, 0], C[:, 1]) if start is None else (start, end)
        if not mask.any():
            res[name] = {"fitted": False, "why": TOO_FEW, "events": 0}
            return
        codes = np.column_stack([L[mask, 0].astype(int)] + [c[mask] for c in code_cols])
        cl = rates.split(st[mask], en[mask], e[mask], codes, max_age=max_age)
        poor = None if drop else not_enough(cl["events"], small(cl))
        if poor:
            res[name] = poor
            return
        cols, names = build(cl)
        for lv, nm in ((cl["age"], "age"), (cl["quarter"], "quarter")):
            if nm == "age" and max_age == FOLLOW and "early" in interest:
                continue  # the two age bands are the question itself
            a, b = rates.dummies(lv, cl["events"], nm)
            cols, names = cols + a, names + b
        repo = cl["codes"][:, 0]
        if not within:
            cols, names = cols + [np.array([stars[int(r)] for r in repo])], names + ["log_stars"]
            fr = np.array([fresh_of.get(int(r), 0) for r in repo], dtype=float)
            if len(np.unique(fr[cl["events"] > 0])) > 1:
                cols, names = cols + [fr], names + ["fresh"]
        fn = rates.poisson_within if within else rates.poisson
        try:
            res[name] = fn(cl["events"], cl["months"], np.column_stack(cols), names, repo, interest)
        except np.linalg.LinAlgError:
            res[name] = {"fitted": False, "why": "singular"}

    kind = L[:, 2].astype(int)
    agent, doc = own & (L[:, 1] == 0), own & (L[:, 1] == 1)

    def kinds_terms(cl, with_file=True):
        k, t, a = cl["codes"][:, 1], cl["codes"][:, 2], cl["codes"][:, 3]
        cols, names = [(k == 1).astype(float), (k == 2).astype(float)], ["command", "version"]
        for lv, nm in ((t, "file"), (a, "file_age")) if with_file else ():
            x, y = rates.dummies(lv, cl["events"], nm)
            cols, names = cols + x, names + y
        return cols, names

    smaller = lambda cl: [cl["codes"][:, 1] == j for j in range(3)]
    two = lambda cl: [cl["codes"][:, 1] == j for j in range(2)]
    bands = lambda cl: [cl["age"] <= 1, cl["age"] > 1]
    fit("kinds", agent, [kind, ft, fage], kinds_terms, ["command", "version"], small=smaller)
    fit("kinds, exact matches only", agent & exact, [kind, ft, fage], kinds_terms, ["command", "version"], small=smaller)
    fit("kinds, inside repositories", agent, [kind, ft, fage], kinds_terms, ["command", "version"], within=True, small=smaller)

    def by_band(cl):  # one hazard ratio per age band, reported whether or not the ratio looks constant
        cols, names = kinds_terms(cl)
        cols, names = cols[2:], names[2:]
        for label, lo, hi in (("day 0-30", 0, 1), ("day 31-180", 2, 3), ("day 181+", 4, 5)):
            inb = (cl["age"] >= lo) & (cl["age"] <= hi)
            for j, k in ((1, "command"), (2, "version")):
                c = ((cl["codes"][:, 1] == j) & inb).astype(float)
                if cl["events"][c > 0].sum() >= 10:
                    cols, names = [c] + cols, [f"{k}, {label}"] + names
        return cols, names

    fit("kinds by claim age", agent, [kind, ft, fage], by_band, [f"{k}, {b}" for k in ("command", "version") for b in ("day 0-30", "day 31-180", "day 181+")], small=smaller)
    grp = L[:, 1].astype(int)
    one_doc = lambda cl: ([(cl["codes"][:, 1] == 1).astype(float)], ["doc"])
    for ki, k in enumerate(KINDS):
        m = own & (kind == ki)
        fit(f"group/{k}", m, [grp], one_doc, ["doc"], small=two)
        fit(f"group/{k}, inside repositories", m, [grp], one_doc, ["doc"], within=True, small=two)
        # does the rate itself change over calendar time, once the claims' ages are held constant? One term, in quarters
        for label, ages in (("", True), (", without claim age", False)):
            if only and f"trend/{k}{label}" not in only:
                continue
            tm = agent & (kind == ki) & (C[:, 1] >= rates.QUARTERS[1][1])
            if tm.any():
                cl = rates.split(np.maximum(C[tm, 0], rates.QUARTERS[1][1]), C[tm, 1], L[tm, 4] == 1, L[tm, 0].astype(int)[:, None]) if not ages else rates.split(C[tm, 0], C[tm, 1], L[tm, 4] == 1, L[tm, 0].astype(int)[:, None])
                keep = cl["quarter"] >= 1
                if cl["events"][keep].sum() < MIN_EVENTS and not drop:
                    res[f"trend/{k}{label}"] = {"fitted": False, "why": TOO_FEW, "events": int(cl["events"][keep].sum())}
                    continue
                cols, names = rates.dummies(cl["age"][keep], cl["events"][keep], "age") if ages else ([], [])
                res[f"trend/{k}{label}"] = rates.poisson(cl["events"][keep], cl["months"][keep], np.column_stack([cl["quarter"][keep].astype(float), *cols]), ["per quarter", *names], cl["codes"][keep, 0], ["per quarter"])
        # H2c: the first 30 days against days 31 to 180, among claims that could be followed for 180 days
        fit(f"early/{k}", agent & (kind == ki) & (C[:, 4] >= FOLLOW), [kind], lambda cl: ([(cl["age"] <= 1).astype(float)], ["early"]), ["early"], small=bands, max_age=FOLLOW)
        fit(f"early/{k}, inside repositories", agent & (kind == ki) & (C[:, 4] >= FOLLOW), [kind], lambda cl: ([(cl["age"] <= 1).astype(float)], ["early"]), ["early"], small=bands, max_age=FOLLOW, within=True)
    # repair: time since the claim broke; a second set of rows, so the same helper is called with its own arrays
    A = [(x, t) for x, t in zip(repairs, broke) if x[1] == "agent" and x[5] not in ("unknown",)]
    if A and (not only or any(x.startswith("repair_kinds") for x in only)):
        L2 = np.array([[x[0], 0, KINDS.index(x[2]), x[3], 1, 0, x[9]] for x, _ in A], dtype=float)
        st = np.array([t for _, t in A])
        ev = np.array([x[4] == 1 for x, _ in A])
        file_age = np.digitize([x[10] for x, _ in A], FILE_AGE)
        res.update(models_repair(L2, st, st + L2[:, 3] * 86400, ev, np.array([(*FILE_TYPES, "AGENTS.md").index(x[8]) for x, _ in A]), file_age, stars, fresh_of, bool(drop)))
    return res


def models_repair(L2, st, en, ev, ft, file_age, stars, fresh_of, dropped=False) -> dict:
    """Time from the break to the repair, with the covariates of the comparison of kinds; once without the age of the file (S18)."""
    kind = L2[:, 2].astype(int)
    cl = rates.split(st, en, ev, np.column_stack([L2[:, 0].astype(int), kind, ft, file_age]))
    k, repo = cl["codes"][:, 1], cl["codes"][:, 0]
    if not dropped and (poor := not_enough(cl["events"], [k == j for j in range(3)])):
        return {"repair_kinds": poor}
    res = {}
    for label, levels in (("", ((cl["codes"][:, 2], "file"), (cl["codes"][:, 3], "file_age"))), (", without the age of the file", ((cl["codes"][:, 2], "file"),))):
        cols, names = [(k == 1).astype(float), (k == 2).astype(float)], ["command", "version"]
        for lv, nm in (*levels, (cl["age"], "age"), (cl["quarter"], "quarter")):
            a, b = rates.dummies(lv, cl["events"], nm)
            cols, names = cols + a, names + b
        full, fn = cols + [np.array([stars.get(int(r), 0.0) for r in repo])], names + ["log_stars"]
        fr = np.array([fresh_of.get(int(r), 0) for r in repo], dtype=float)
        if len(np.unique(fr[cl["events"] > 0])) > 1:
            full, fn = full + [fr], fn + ["fresh"]
        res["repair_kinds" + label] = rates.poisson(cl["events"], cl["months"], np.column_stack(full), fn, repo, ["command", "version"])
        if not label:
            res["repair_kinds, inside repositories"] = rates.poisson_within(cl["events"], cl["months"], np.column_stack(cols), names, repo, ["command", "version"])
    return res


def file_type(t: str) -> str:
    return t if t in ("AGENTS.md", "CLAUDE.md") else "copilot" if "copilot" in t else "other"


def _fit(df, covs: list[str], interest: list[str]) -> dict:
    import warnings

    from lifelines import CoxPHFitter
    from lifelines.exceptions import ConvergenceError
    from lifelines.statistics import proportional_hazard_test

    cols = ["days", "event", "repo"] + covs
    df = df[cols]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for step in (0.95, 0.5, 0.2):  # smaller Newton steps when the full one overshoots; the maximum is the same
            try:
                m = CoxPHFitter().fit(df, "days", "event", cluster_col="repo", fit_options={"step_size": step})
                naive = CoxPHFitter().fit(df.drop(columns=["repo"]), "days", "event", fit_options={"step_size": step})
                break
            except ConvergenceError:
                if step == 0.2:
                    raise
        ph = proportional_hazard_test(m, df, time_transform="rank")
    sm = m.summary
    return {"fitted": True, "claims": len(df), "events": int(df["event"].sum()), "repositories": int(df["repo"].nunique()),
            "hazard_ratio": {v: {"hr": round(float(sm.loc[v, "exp(coef)"]), 4), "ci": [round(float(sm.loc[v, "exp(coef) lower 95%"]), 4), round(float(sm.loc[v, "exp(coef) upper 95%"]), 4)],
                                 "p": float(sm.loc[v, "p"]), "design_effect": round(float((sm.loc[v, "se(coef)"] / naive.summary.loc[v, "se(coef)"]) ** 2), 2),
                                 "proportional_hazards_p": float(ph.summary.loc[v, "p"])} for v in covs if v in interest or v in ("log_stars", "fresh")}}


def cox(L: np.ndarray, repos: list[str], repairs: list[tuple] | None = None, fresh_of: dict | None = None, covars: list[tuple] | None = None) -> dict:
    """The pre-registered Cox models (cause-specific hazards, errors clustered by repository)."""
    import pandas as pd

    res: dict = {}
    if not len(L):
        return res
    base = pd.DataFrame({"repo": L[:, 0].astype(int), "doc": L[:, 1], "kind": L[:, 2].astype(int), "days": np.maximum(L[:, 3], 0.01), "event": (L[:, 4] == 1).astype(int),
                         "prevalent": L[:, 5], "log_stars": np.log10(L[:, 6] + 1)})
    covars = covars or [("AGENTS.md", 0.0)] * len(L)
    for ft in FILE_TYPES:
        base[ft] = [int(c[0] == ft) for c in covars]
    base["log_file_age"] = [np.log10(c[1] + 1) for c in covars]
    base = base[base["prevalent"] == 0]

    def varying(df, cols):  # a covariate that never varies among the events or the rest cannot be estimated
        return [c for c in cols if df[c].nunique() > 1 and df.loc[df["event"] == 1, c].nunique() > 1]

    # the sample (cohort or fresh) is a covariate whenever both are present
    fresh_of = fresh_of or {}
    base["fresh"] = base["repo"].map(lambda r: fresh_of.get(r, 0))
    extra = ["fresh"] if base["fresh"].nunique() > 1 else []

    def guarded(name, df, covs, interest, groups_col=None):
        ev = int(df["event"].sum())
        small = min((int(df.loc[df[c] == 1, "event"].sum()) for c in interest), default=0)
        if ev < 100 or small < 30:
            res[name] = {"fitted": False, "why": "not enough events (fewer than 100 in total or fewer than 30 in the smaller group)", "events": ev, "events_smaller_group": small}
            return
        try:
            res[name] = _fit(df, covs, interest)
        except Exception as e:
            res[name] = {"fitted": False, "why": f"{type(e).__name__}: {str(e)[:120]}", "events": ev}

    # kinds (H2a, H2b): instruction files only
    df = base[base["doc"] == 0].copy()
    df["version"], df["command"] = (df["kind"] == 2).astype(int), (df["kind"] == 1).astype(int)
    guarded("kinds", df, ["version", "command", "log_stars"] + varying(df, [*FILE_TYPES, "log_file_age"]) + extra, ["version", "command"])
    # groups (H2d): one model per kind
    for ki, k in enumerate(KINDS):
        guarded(f"group/{k}", base[base["kind"] == ki].copy(), ["doc", "log_stars"] + extra, ["doc"])
    # repair (H3a, H3b): instruction files, time from becoming false to repair
    if repairs:
        rp = pd.DataFrame([{"repo": x[0], "version": int(x[2] == "version"), "command": int(x[2] == "command"), "days": max(x[3], 0.01), "event": x[4], "log_stars": np.log10(x[9] + 1), **{ft: int(x[8] == ft) for ft in FILE_TYPES}} for x in repairs if x[1] == "agent"])
        if len(rp):
            rp["fresh"] = rp["repo"].map(lambda r: fresh_of.get(r, 0))
        if len(rp):
            guarded("repair_kinds", rp, ["version", "command", "log_stars"] + varying(rp, FILE_TYPES) + (["fresh"] if rp["fresh"].nunique() > 1 else []), ["version", "command"])
    return res


def headline(out: dict) -> dict:
    """The numbers of RQ1 to RQ4 that every variant is compared on: name -> {kind: {est, ci}}."""
    M = out.get("models") or {}
    hr = lambda m, v: (lambda x: x and {"est": x["hr"], "ci": x["ci"]})(((M.get(m) or {}).get("hazard_ratio") or {}).get(v))
    h: dict = {"repositories": out["repositories_analysed"]}
    put = lambda name, k, x: h.setdefault(name, {}).__setitem__(k, {"est": x["est"], "ci": x["ci"]}) if x and x.get("est") is not None else None
    for k in KINDS:
        a = f"agent/{k}"
        put("RQ1 raw reading, share the checker flags false (not a result)", k, out["head"][a]["flagged_false_of_checkable"])  # what the checker says, not a result
        put("RQ1 share of claims that are false, corrected with the labels", k, out["cross_section_corrected"].get(k))
        put("RQ2 gone stale per 100 claim-months, all follow-up, corrected with the labels", k, out["decay_corrected"].get(k))
        if out["decay"][a].get("claims"):
            p, d, b = out["period"][a], out["decay"][a], out["breaking_changes"][a]
            put("RQ2 gone stale per 100 claim-months, 2026", k, p["standardised_2026"])
            put("RQ2 gone stale per 100 claim-months, 2026, by repository", k, p.get("standardised_2026_repository_weighted"))
            put("RQ2 gone stale per 100 claim-months, all follow-up", k, d["stale_per_100_claim_months"])
            put("RQ2 gone stale per 100 claim-months, all follow-up, capped", k, d["capped_stale_per_100_claim_months"])
            put("RQ2 hazard ratio, first 30 days against days 31 to 180", k, hr(f"early/{k}", "early"))
            put("RQ2 hazard ratio, README and CONTRIBUTING against instruction files", k, hr(f"group/{k}", "doc"))
            put("RQ2 hazard ratio, README and CONTRIBUTING against instruction files, inside repositories", k, hr(f"group/{k}, inside repositories", "doc"))
            put("RQ3 share corrected in the breaking commit", k, b["all"]["share_corrected_at_once"])
            put("RQ3 share corrected in the breaking commit, by repository", k, b["all"]["share_corrected_at_once_repository_weighted"])
            for after, v in b["trend_of_share_left_stale"].items():
                for how, tag in (("adjusted_for_claim_age", ""), ("crude", ", crude"), ("adjusted_for_claim_age, inside repositories", ", inside repositories")) if v.get("fitted") else ():
                    put(f"RQ3 trend of the share left stale, points per quarter ({after}{tag})", k, {"est": v[how]["points_per_quarter"], "ci": v[how]["ci"]})
        put("RQ3 share of stale claims repaired", k, out["repair"][a].get("repaired"))
        put("RQ3 share of stale claims repaired, the end of a note not counted", k, out["repair"][a].get("repaired_not_counting_whole_file_deletions"))
        for s, tag in [(s, "" if s == "commits" else f" [uses: {s}]") for s in SCHEMES] + [("doc", " [README and CONTRIBUTING]")]:
            c = out["replay"].get(f"commits/doc/{k}" if s == "doc" else f"{s}/{a}")
            if not c:
                continue
            put("RQ4 stale uses per 1,000" + tag, k, c["stale_per_1000_uses"])
            put("RQ4 stale uses per 1,000, by repository" + tag, k, c["stale_per_1000_uses_repository_weighted"])
            for p_, nm in (("age>30d", "file older than 30 days"), ("touched-struct", "structural touch"), ("every-50-commits", "check every 50 commits"), ("ttl-30d", "30-day time-to-live")):
                put(f"RQ4 recall, {nm}" + tag, k, c["policies"][p_]["recall"])
                put(f"RQ4 recall, {nm}, by repository" + tag, k, c["policies"][p_]["recall_repository_weighted"])
            for a_, x in c["tests"]["structural touch minus age limit"].items():
                put(f"RQ4 false-alarm rate, structural touch minus age limit of {a_[4:-1]} days" + tag, k, x["false_alarm_rate"])
                put(f"RQ4 false-alarm rate, structural touch minus age limit of {a_[4:-1]} days, by repository" + tag, k, x["false_alarm_rate_by_repository"])
            t = c["tests"]["H4 checks per use, structural trigger minus 7-day time-to-live"]
            put("RQ4 checks per use, structural trigger minus 7-day time-to-live" + tag, k, t["by_use"])
            put("RQ4 checks per use, structural trigger minus 7-day time-to-live, by repository" + tag, k, t["by_repository"])
    for k in ("command", "version"):
        put("RQ2 hazard ratio against path claims", k, hr("kinds", k))
        put("RQ2 hazard ratio against path claims, inside repositories", k, hr("kinds, inside repositories", k))
        put("RQ3 hazard ratio of repair against path claims", k, hr("repair_kinds", k))
        put("RQ3 hazard ratio of repair against path claims, without the age of the file", k, hr("repair_kinds, without the age of the file", k))
    return h


def seen_before() -> set[str]:
    """The repositories processed before the plan was fixed, in lower case: GitHub does not tell names apart by case, and the two lists do not always write them alike."""
    from .paths import SAMPLE_DIR

    return {json.loads(l)["full_name"].lower() for fn in ("calibration_slice.jsonl", "fresh_pilot.jsonl") for l in (SAMPLE_DIR / fn).read_text().splitlines() if l.strip()}


def one_variant(job: tuple) -> dict:
    runs, skip, v = job
    vec: dict = {}
    if v == "S2c":  # the repositories seen before lie in runs of their own
        runs, skip = [*runs, *(r for r in REFERENCE if r not in runs)], None
    h = headline(run(runs, with_cox="main models", skip=skip, variant=v, vectors=vec))
    if v is None:
        from .influence import bca_table

        h["bca"] = bca_table(vec)
    print(v or "main", "done", flush=True)
    return h


def main(argv: list[str]) -> None:
    runs = [a for a in argv if not a.startswith("--")]
    skip = seen_before() if "--held-out" in argv else None
    base = DATA_DIR / "stream" / runs[0]
    if "--variants" in argv:
        from concurrent.futures import ProcessPoolExecutor

        names = [None, *(v for v in VARIANTS if v != "S2c" or skip)]
        with ProcessPoolExecutor(3) as ex:  # three at a time: each holds the whole run in memory
            parts = list(ex.map(one_variant, [(runs, skip, v) for v in names]))
        bca_ = parts[0].pop("bca")
        table = {"main" if v is None else f"{v}: {VARIANTS[v]}": h for v, h in zip(names, parts)} | {"bca": bca_}
        dest = base / ("study_variants_held_out.json" if skip else "study_variants.json")
        dest.write_text(json.dumps(table, indent=1))
        print("written", dest)
        return
    out = run(runs, with_cox="--no-cox" not in argv, skip=skip)
    dest = base / (("study_held_out" if skip else "study") + ".json")
    dest.write_text(json.dumps(out, indent=1))
    print("written", dest)
    print(json.dumps({k: out[k] for k in ("repositories_analysed", "accounting", "files_excluded")}, indent=1))
    for key, d in out["decay"].items():
        if d.get("claims"):
            print(key, d["claims"], "claims", d["became_false"], "events", d["stale_per_100_claim_months"]["est"], d["stale_per_100_claim_months"]["ci"])


if __name__ == "__main__":
    main(sys.argv[1:])
