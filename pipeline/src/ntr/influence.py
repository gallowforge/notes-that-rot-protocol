"""Every headline number again without each repository (protocol, section 8.8).

Shares, rates, recalls, checks per use and the slope of the share left stale are recomputed exactly with every single
repository left out. Hazard ratios use the one-step change every repository makes to the coefficient; the ten that pull
hardest, and every other one whose one-step change would alter the conclusion, are then really left out and the model is
fitted again. Finally the five strongest are left out together. Intervals are the ones the conclusions rest on: widened by the
factors of the controls (controls.json has to exist).

    turns on one repository     leaving out a single repository changes on which side of the null value (or the margin) the
                                interval lies, or whether it contains it
    turns on five               only leaving out the five strongest together does so

What this means for a result is decided in `ntr.verdict`, which reads the estimates, intervals and p-values without each repository from here.

Run:  python -m ntr.influence RUN [RUN ...] [--held-out]      writes influence.json (or influence_held_out.json) beside study.json
"""

from __future__ import annotations

import json
import math
import sys

import numpy as np

from . import bootstrap, controls, rates, study
from .paths import DATA_DIR

EXACT = 10  # hazard ratios: this many repositories are really left out
FEW = 5
GRACE = tuple(d for d in study.GRACE if d > 1)
STRICT = tuple(z / 1.959964 for z in (1.959964, 2.241403, 2.393980, 2.497705))  # intervals at the levels of Holm's procedure for four tests, as multiples of the 95% interval
DRAWS = 20_000  # replicates for the intervals without a repository of a mean of ratios; all other intervals are exact


def side(ci, null) -> int | None:
    """Which side of the null value an interval lies on: -1, +1, or 0 when it contains it."""
    if ci is None or null is None:
        return None
    return -1 if ci[1] < null else 1 if ci[0] > null else 0


def stability(ci, null, one: dict[str, tuple], few: tuple | None) -> str:
    """one: repository -> (estimate, interval) without it; few: the same without the five strongest."""
    if null is None:
        return "no null value"
    main = side(ci, null)
    word = {0: "null value inside", 1: "above", -1: "below"}
    other = [r for r, x in one.items() if side(x[1], null) not in (main, None)]
    if other:
        return f"turns on one repository ({word[main]}; without {other[0]} {word[side(one[other[0]][1], null)]}" + (f"; {len(other)} repositories do this" if len(other) > 1 else "") + ")"
    if any(x[1] is None for x in one.values()) or (few and few[1] is None):
        return f"too few events to tell ({word[main]})"
    if few and side(few[1], null) != main:
        return f"turns on five ({word[main]}; without five {word[side(few[1], null)]})"
    return f"holds without any one and without the five strongest ({word[main]})"


def report(what: str, est: float, ci, null, loo: dict[int, float], repos: list[str], interval, log: bool = False) -> dict:
    """loo: repository -> estimate without it. interval(drop) -> (estimate, interval, p-value or None) without those repositories."""
    order = sorted(loo, key=lambda i: -abs(loo[i] - est))
    strongest = order[:FEW]
    look = list(order[:EXACT])
    if null is not None and ci is not None:  # any other repository whose change of the estimate would carry the interval across the null value
        f, g = (math.log, math.exp) if log else (float, float)
        at = lambda i, z: side([g(f(loo[i]) + z * (f(c) - f(est))) for c in ci], null)  # moved with the estimate, at every level a test can get
        whole = {z: side([g(f(est) + z * (f(c) - f(est))) for c in ci], null) for z in STRICT}
        look += [i for i in order[EXACT:] if any(at(i, z) != whole[z] for z in STRICT)]
    one = {i: interval({i}) for i in look}
    few = interval(set(strongest)) if len(strongest) == FEW else None
    top = order[0]
    v = [loo[i] for i in order] + [x[0] for x in one.values() if np.isfinite(x[0])]
    num = lambda x: round(x, 5) if np.isfinite(x) else None
    return {"what": what, "estimate": round(est, 5), "ci": ci, "null": null, "p": interval(set())[2] if null is not None else None,
            "without": {repos[i]: {"est": num(x[0]), "ci": x[1], "p": x[2]} for i, x in one.items()} if null is not None else {}, "repositories": len(loo), "lowest": round(min(v), 5), "highest": round(max(v), 5),
            "strongest": {"repository": repos[top], "without_it": num(one[top][0]), "ci_without_it": one[top][1]},
            "changes_the_conclusion": {repos[i]: [num(x[0]), x[1]] for i, x in one.items() if null is not None and side(x[1], null) not in (side(ci, null), None)},
            "without_the_five_strongest": None if few is None else {"repositories": [repos[i] for i in strongest], "estimate": num(few[0]), "ci": few[1]},
            "conclusion": stability(ci, null, {repos[i]: x for i, x in one.items()}, few)}


def of_sum(what: str, parts: list[tuple[np.ndarray, np.ndarray]], repos: list[str], scale: float = 1.0, null: float | None = None, wide: float = 1.0) -> dict | None:
    """The mean of one or several pooled ratios sum(num) / sum(den) (several: the four quarters of the standardised rate). wide: factor on the interval."""
    has = np.any([(n != 0) | (d != 0) for n, d in parts], axis=0)
    idx = np.where(has)[0]
    if not len(idx) or any(d.sum() == 0 for _, d in parts):
        return None
    f = lambda drop: scale * np.mean([(n.sum() - sum(n[i] for i in drop)) / (d.sum() - sum(d[i] for i in drop)) for n, d in parts])

    def interval(drop):
        keep = np.ones(len(repos))
        keep[list(drop)] = 0
        e, Q = float(f(drop)), [(n * keep, d * keep) for n, d in parts]
        c = bootstrap.interval(*Q[0], scale) if len(Q) == 1 else bootstrap.mean_of_ratios(Q, scale, DRAWS)
        p = bootstrap.p_value(*Q[0], e + (null - e) / wide) if null is not None and len(Q) == 1 and c else None
        return e, c and [round(e + wide * (x - e), 5) for x in c], p

    with np.errstate(divide="ignore", invalid="ignore"):
        loo = scale * np.mean([(n.sum() - n[idx]) / (d.sum() - d[idx]) for n, d in parts], axis=0)
    e, ci, _ = interval(set())
    return report(what, e, ci, null, {int(i): float(x) for i, x in zip(idx, loo) if np.isfinite(x)}, repos, interval)


def bca_of(parts: list[tuple[np.ndarray, np.ndarray]], W: np.ndarray, scale: float = 1.0) -> dict | None:
    """Bias-corrected and accelerated interval of the same quantity (sensitivity S11)."""
    from statistics import NormalDist

    N = NormalDist()
    if any(d.sum() == 0 for _, d in parts):
        return None
    has = np.any([d != 0 for _, d in parts], axis=0)
    with np.errstate(divide="ignore", invalid="ignore"):
        est = scale * float(np.mean([n.sum() / d.sum() for n, d in parts]))
        jk = scale * np.mean([(n.sum() - n[has]) / (d.sum() - d[has]) for n, d in parts], axis=0)
        bs = scale * np.mean([(W @ n) / (W @ d) for n, d in parts], axis=0)
    jk, bs = jk[np.isfinite(jk)], np.sort(bs[np.isfinite(bs)])
    if len(jk) < 3 or np.ptp(bs) == 0:
        return {"est": round(est, 5), "ci": [round(est, 5)] * 2}
    u = jk.mean() - jk
    a = float((u**3).sum() / (6 * (u**2).sum() ** 1.5)) if (u**2).sum() else 0.0
    z0 = N.inv_cdf(min(max(float((bs < est).mean()), 1 / len(bs)), 1 - 1 / len(bs)))
    ci = [round(float(np.quantile(bs, N.cdf(z0 + (z0 + N.inv_cdf(q)) / (1 - a * (z0 + N.inv_cdf(q)))))), 5) for q in (0.025, 0.975)]
    return {"est": round(est, 5), "ci": ci}


def bca_table(v: dict) -> dict:
    """The headline shares, rates, recalls and the H4 difference with intervals of the other method: name -> kind -> {est, ci}."""
    R = len(v["repos"])
    W = np.random.default_rng(study.SEED).multinomial(R, np.full(R, 1.0 / R), size=study.B).astype(np.float32)
    out: dict = {}
    for k in study.KINDS:
        a = f"agent/{k}"
        put = lambda name, parts, scale=1.0: (x := bca_of(parts, W, scale)) and out.setdefault(name, {}).__setitem__(k, x)
        put("RQ1 raw reading, share the checker flags false (not a result)", [(v[("head", a)]["false"], v[("head", a)]["checkable"])])
        q = list((v.get(("period", a)) or {}).values())
        if len(q) == len(rates.YEAR):
            put("RQ2 gone stale per 100 claim-months, 2026", [(e, x) for e, x, _ in q], 100.0)
        if ("broken", a) in v:
            put("RQ3 share corrected in the breaking commit", [(v[("broken", a)]["corrected"], v[("broken", a)]["all"])])
        if ("repair", a) in v:
            put("RQ3 share of stale claims repaired", [(v[("repair", a)]["repaired"], v[("repair", a)]["events"].astype(float))])
        c = v.get(("replay", f"commits/{a}"))
        if c:
            P = c["policies"]
            for p, nm in (("age>30d", "file older than 30 days"), ("touched-struct", "structural touch"), ("every-50-commits", "check every 50 commits"), ("ttl-30d", "30-day time-to-live")):
                put(f"RQ4 recall, {nm}", [(P[p][0], c["stale"])])
            put("RQ4 checks per use, structural trigger minus 7-day time-to-live", [(P["trigger-struct+check"][2] - P["ttl-7d"][2], c["uses"])])
    return out


def of_trend(names: dict[str, str], rows: dict, repos: list[str]) -> list[dict]:
    """names: way of measuring the slope -> what to call it. All ways come from the same fits."""
    def fit(drop):
        k = ~np.isin(rows["repo"], list(drop))
        return rates.share_trend(rows["left"][k], rows["when"][k], rows["age"][k], rows["repo"][k], always=bool(len(drop)))

    full = fit(())
    if not full.get("fitted"):
        return []
    fits, out = {int(i): fit((i,)) for i in np.unique(rows["repo"])}, []
    for how, what in names.items():
        get = lambda r: (r[how]["points_per_quarter"], r[how]["ci"], None) if r.get("fitted") else (float("nan"), None, None)
        cache = {i: get(r) for i, r in fits.items()}
        e, ci, _ = get(full)
        out.append(report(what, e, ci, 0.0, {i: x[0] for i, x in cache.items() if np.isfinite(x[0])}, repos, lambda d: (e, ci, None) if not d else cache[next(iter(d))] if len(d) == 1 else get(fit(tuple(d)))))
    return out


def of_model(what: str, M: dict, model: str, var: str, inputs: tuple, repos: list[str], factor: float = 1.0) -> dict | None:
    """factor: on the standard errors, from the controls."""
    h = ((M.get(model) or {}).get("hazard_ratio") or {}).get(var)
    if not h or "_pull" not in h:
        return None
    wide = lambda x: [round(float(x["hr"] * np.exp(z * 1.96 * factor * x["se"])), 4) for z in (-1, 1)]

    def interval(drop):
        m = study.models(*inputs, only={model}, drop=set(drop)).get(model) or {}
        x = (m.get("hazard_ratio") or {}).get(var)
        return (x["hr"], wide(x), math.erfc(abs(math.log(x["hr"])) / (factor * x["se"]) / math.sqrt(2))) if x else (float("nan"), None, None)

    out = report(what, h["hr"], wide(h), 1.0, {int(i): float(h["hr"] * np.exp(-p)) for i, p in h["_pull"].items()}, repos, interval, log=True)
    out["one_step"] = True
    return out


def table(runs: list[str], skip: set[str] | None = None, checked: dict | None = None) -> list[dict]:
    """checked: the result of ntr.controls on the same data, for the factors on the intervals (none: factors of 1)."""
    five = (checked or {}).get("N5 the coin splits for the bootstrap") or {}
    factor = checked["calibrated"]["factor_on_hazard_ratios"] if checked else 1.0
    rates.KEEP_INFLUENCE = True
    v: dict = {}
    o = study.run(runs, with_cox="main models", skip=skip, vectors=v)
    repos = v["repos"]
    each = lambda n, d: (np.where(d > 0, n / np.where(d > 0, d, 1), 0.0), (d > 0).astype(float))  # every repository counted once
    out: list = []
    for k in study.KINDS:
        a = f"agent/{k}"
        h = v[("head", a)]
        out.append(of_sum(f"RQ1 raw reading, share the checker flags false (not a result), {k}", [(h["false"], h["checkable"])], repos))
        q = list(v[("period", a)].values())
        if len(q) == len(rates.YEAR):
            out.append(of_sum(f"RQ2 gone stale per 100 claim-months, 2026, {k}", [(e, x) for e, x, _ in q], repos, 100.0, wide=controls.widening(five, controls.RATE, k)))
            out.append(of_sum(f"RQ2 gone stale per 100 claim-months, 2026, by repository, {k}", [(e / np.maximum(n, 1), x / np.maximum(n, 1)) for e, x, n in q], repos, 100.0))
        b = v[("broken", a)]
        out.append(of_sum(f"RQ3 share corrected in the breaking commit, {k}", [(b["corrected"], b["all"])], repos))
        out.append(of_sum(f"RQ3 share corrected in the breaking commit, by repository, {k}", [each(b["corrected"], b["all"])], repos))
        for days, tag in ((0, ""), *((d, f", {d} days allowed") for d in GRACE)):  # the grace periods that are always reported together
            out += of_trend({how: f"RQ3 slope of the share left stale, points per quarter{tag}, {k}" + how.removeprefix("adjusted_for_claim_age") for how in ("adjusted_for_claim_age", "adjusted_for_claim_age, inside repositories")}, v[("breaking changes", a)][days], repos)
        r = v.get(("repair", a))
        if r:
            out.append(of_sum(f"RQ3 share of stale claims repaired, {k}", [(r["repaired"], r["events"].astype(float))], repos))
        c = v.get(("replay", f"commits/{a}"))
        if c:
            P, ST, U = c["policies"], c["stale"], c["uses"]
            out.append(of_sum(f"RQ4 stale uses per 1,000, {k}", [(ST, U)], repos, 1000.0))
            for p, nm in (("age>30d", "file older than 30 days"), ("touched-struct", "structural touch"), ("every-50-commits", "check every 50 commits"), ("ttl-30d", "30-day time-to-live")):
                null = 0.95 if p == "ttl-30d" else None  # a replication of the protocol, section 3: it misses more than 5%
                out.append(of_sum(f"RQ4 recall, {nm}, {k}", [(P[p][0], ST)], repos, null=null, wide=controls.widening(five, controls.RECALL, k)))
                out.append(of_sum(f"RQ4 recall, {nm}, by repository, {k}", [each(P[p][0], ST)], repos, null=null))
            for p in ("age>30d", "age>90d"):  # a replication for paths
                d = P["touched-struct"][1] - P[p][1]
                nm = f"RQ4 false-alarm rate, structural touch minus age limit of {p[4:-1]} days"
                out.append(of_sum(f"{nm}, {k}", [(d, U - ST)], repos, null=0.0))
                out.append(of_sum(f"{nm}, by repository, {k}", [each(d, U - ST)], repos, null=0.0))
            d = P["trigger-struct+check"][2] - P["ttl-7d"][2]
            out.append(of_sum(f"H4 checks per use, structural trigger minus 7-day time-to-live, {k}", [(d, U)], repos, null=study.H4_MARGIN, wide=controls.widening(five, controls.H4_DIFF, k)))
            out.append(of_sum(f"H4 checks per use, structural trigger minus 7-day time-to-live, by repository, {k}", [each(d, U)], repos, null=study.H4_MARGIN))
    M, inp = o["models"], v["model inputs"]
    for what, model, var in (("H2b hazard ratio, command against path", "kinds", "command"), ("H2a hazard ratio, version against path", "kinds", "version"),
                             ("H2d hazard ratio, comparison documents against instruction files, path", "group/path", "doc"),
                             *((f"RQ2 hazard ratio, first 30 days against days 31 to 180, {k}", f"early/{k}", "early") for k in study.KINDS), *((f"H2d (descriptive) hazard ratio, comparison documents against instruction files, {k}", f"group/{k}", "doc") for k in study.KINDS[1:]),
                             ("H3a hazard ratio of repair, command against path", "repair_kinds", "command"), ("H3b hazard ratio of repair, version against path", "repair_kinds", "version")):
        out.append(of_model(what, M, model, var, inp, repos, factor))
    return [x for x in out if x]


def main(argv: list[str]) -> None:
    runs = [a for a in argv if not a.startswith("--")]
    held = "--held-out" in argv
    base = DATA_DIR / "stream" / runs[0]
    T = table(runs, study.seen_before() if held else None, json.loads((base / ("controls_held_out.json" if held else "controls.json")).read_text()))
    dest = base / ("influence_held_out.json" if held else "influence.json")
    dest.write_text(json.dumps(T, indent=1))
    print("written", dest)
    for t in T:
        f = t["without_the_five_strongest"] or {}
        print(f"{t['what']}: {t['estimate']} {t['ci']}; without one: {t['lowest']} to {t['highest']}; without five: {f.get('estimate')} {f.get('ci')}; {t['conclusion']}")


if __name__ == "__main__":
    main(sys.argv[1:])
