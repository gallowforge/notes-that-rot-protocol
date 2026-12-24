"""How precise the study is at each sample size, from the repositories processed before the protocol was fixed.

    python -m ntr.power RUN [RUN ...]            writes data/stream/power.json and prints the tables

The repositories of the runs named are treated as the population. For every sample size N, N repositories are drawn
from them with replacement, 2,000 times, and every main estimate is recomputed: the spread of the estimates is the precision
a sample of N would have, with the clustering, the uneven repositories and the competing uses all kept as they are.
Hazard ratios come from the fitted models (ntr.rates): their robust standard error shrinks with the square root of N.

A spread measured on a few hundred repositories is itself uncertain, and rare very large repositories may be missing
from them, so every standard error is multiplied by MARGIN before it is used.

Power is for a two-sided test. The strict level 0.05 / 4 is the first level of Holm's procedure for the four confirmatory tests, so the power given is
the least the procedure has; the level 0.05 is the most.

A confirmatory result also has to survive the removal of any single repository (protocol, section 8.8). What that rule costs is
found by simulation (`established_*`): in every drawn sample the estimate, its error and both without each repository are
computed, the hazard ratios from every repository's pull on the coefficient.

It also has to survive the label error (section 8.2). `at_the_effects_seen` gives the power if the truth is what the runs show: without that rule and with
it. The spread that the label error adds is taken from robust.json of the first run and is NOT made smaller for larger samples: how large the wrong
share is, is known only from the labels, and more repositories do not add labels.
"""

from __future__ import annotations

import json
import math
import sys
from statistics import NormalDist

import numpy as np

from .paths import DATA_DIR

KINDS = ("path", "command", "version")
SIZES = (500, 1000, 1500, 2000, 2500, 3000, 4000, 6000, 9000)
FAMILY = 4  # the confirmatory tests of the protocol, section 3
MARGIN = 1.25
B = 2000
N01 = NormalDist()


def power(effect: float, se: float, alpha: float) -> float:
    """Two-sided power of a normal test for a true effect with this standard error."""
    z = N01.inv_cdf(1 - alpha / 2)
    return N01.cdf(abs(effect) / se - z) + N01.cdf(-abs(effect) / se - z)


def smallest(se: float, alpha: float, pw: float = 0.8) -> float:
    return (N01.inv_cdf(1 - alpha / 2) + N01.inv_cdf(pw)) * se


def at_effect(effect: float, se: float, label: float, alpha: float, draws: int = 400_000) -> dict:
    """If the log hazard ratio is `effect`: how often a sample shows it, how often it still does with the label error carried through (label: the spread that error
    adds), and how often the answer is "alike" (95% interval inside 0.67 to 1.50 around 1, and not significant)."""
    e = np.random.default_rng(5).normal(effect, se, draws)
    z, low, high = N01.inv_cdf(1 - alpha / 2), math.log(0.67), math.log(1.5)
    shown = np.abs(e) > z * se
    same = ~shown & (np.abs(e) < 1.96 * se) & (e - 1.96 * se > low) & (e + 1.96 * se < high)
    return {"shown": round(float(shown.mean()), 2), "shown_and_kept_under_E1": round(float((shown & (np.abs(e) > z * math.hypot(se, label))).mean()), 2), "alike": round(float(same.mean()), 2)}


def spread(fn, R: int, n: int, rng) -> np.ndarray:
    W = rng.multinomial(n, np.full(R, 1.0 / R), size=B).astype(np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        v = fn(W)
    return v[np.isfinite(v)]


def established_mean(n: np.ndarray, d: np.ndarray, null: float, size: int, rng, z: float, block: int = 100) -> tuple[float, float]:
    """Share of samples in which the ratio sum(n) / sum(d) is shown to differ from the null; and in which it still is without any one repository."""
    R, plain, robust = len(n), 0, 0
    c = n - null * d
    for _ in range(0, B, block):
        W = rng.multinomial(size, np.full(R, 1.0 / R), size=block).astype(np.float64)
        N, D = W @ n, W @ d
        e = N / D
        q = W @ n**2 - 2 * e * (W @ (n * d)) + e**2 * (W @ d**2)
        lead = lambda C, Q: np.abs(C) - z * MARGIN * np.sqrt(np.maximum(Q, 0))  # above zero: the interval does not reach the null
        C = W @ c
        one = np.where(W > 0, lead(C[:, None] - c, q[:, None] - (n - e[:, None] * d) ** 2), np.inf)
        same = np.where(W > 0, np.sign(C[:, None] - c) == np.sign(C)[:, None], True)
        ok = lead(C, q) > 0
        plain += int(ok.sum())
        robust += int((ok & (one > 0).all(1) & same.all(1)).sum())
    return plain / B, robust / B


def established_ratio(pull: np.ndarray, size: int, rng, z: float, block: int = 100) -> tuple[float, float]:
    """Smallest log hazard ratio shown in 80% of samples; and shown even without any one repository. pull: what each repository adds to the coefficient."""
    R, a, b = len(pull), [], []
    g = pull * R / size
    for _ in range(0, B, block):
        W = rng.multinomial(size, np.full(R, 1.0 / R), size=block).astype(np.float64)
        dev, q = W @ g - g.sum() * size / R, W @ g**2
        a.append(z * MARGIN * np.sqrt(q) - dev)
        b.append(np.maximum(a[-1], np.where(W > 0, g + z * MARGIN * np.sqrt(np.maximum(q[:, None] - g**2, 0)) - dev[:, None], -np.inf).max(1)))
    return tuple(float(np.percentile(np.concatenate(x), 80)) for x in (a, b))


def main(argv: list[str]) -> None:
    from . import rates, study

    rates.KEEP_INFLUENCE = True
    vec: dict = {}
    study.B_CURVE, study.DRAWS = 20, 1000  # only the per-repository sums are needed from this pass
    fitted = study.run(argv, with_cox=True, vectors=vec)["models"]
    R = len(vec["repos"])
    ratio = lambda a, b: (lambda W: (W @ a) / (W @ b))

    def by_repo(a, b):  # the mean of the repositories' own ratios
        has = b > 0
        v = np.where(has, a / np.where(has, b, 1), 0.0)
        return lambda W: (W @ v) / (W @ has.astype(float))

    q: dict = {}  # name -> (function of the weights, null or None, "relative" or "absolute")
    one = np.ones(R)
    for k in KINDS:
        d = vec[("decay", f"agent/{k}")]
        q[f"rate over all follow-up, {k}"] = (ratio(d["events"], d["months"]), None, "relative")
        p = vec[("period", f"agent/{k}")]
        q[f"rate in 2026, quarters weighted equally, {k}"] = ((lambda p: lambda W: np.mean([(W @ e) / (W @ x) for e, x, _ in p.values()], axis=0))(p), None, "relative")
        b = vec[("broken", f"agent/{k}")]
        q[f"share corrected in the breaking commit, {k}"] = (ratio(b["corrected"], b["all"]), None, "absolute")
        r = vec[("repair", f"agent/{k}")]
        q[f"share of stale claims repaired, {k}"] = (ratio(r["repaired"], r["events"]), None, "absolute")
        c = vec[("replay", f"commits/agent/{k}")]
        P, ST, U = c["policies"], c["stale"], c["uses"]
        for name, fn in (("by use", ratio), ("by repository", by_repo)):
            for p in ("age>30d", "touched-struct", "ttl-7d", "ttl-30d", "every-50-commits"):
                q[f"recall of {p} {name}, {k}"] = (fn(P[p][0], ST), None, "absolute")
            q[f"checks per use, structural trigger, {name}, {k}"] = (fn(P["trigger-struct+check"][2], U), None, "relative")
            q[f"H4 checks per use, structural trigger minus 7-day time-to-live, {name}, {k}"] = (fn(P["trigger-struct+check"][2] - P["ttl-7d"][2], U), study.H4_MARGIN, "absolute")
    rule4 = {}
    for k in ("path", "command"):
        c = vec[("replay", f"commits/agent/{k}")]
        x, U = c["policies"]["trigger-struct+check"][2] - c["policies"]["ttl-7d"][2], c["uses"]
        has = U > 0
        for name, a, b in (("by use", x, U), ("by repository", np.where(has, x / np.where(has, U, 1), 0.0), has.astype(float))):
            rule4[f"{k}, {name}"] = {n: dict(zip(("simulated_strict", "simulated_strict_without_any_one_repository"), established_mean(a, b, study.H4_MARGIN, n, np.random.default_rng(8), N01.inv_cdf(1 - 0.05 / FAMILY / 2)))) for n in SIZES}
    f = DATA_DIR / "stream" / argv[0] / "robust.json"
    table = {(r["result"], r["kind"]): r for r in json.loads(f.read_text())["results"]} if f.exists() else {}

    def label_part(key: tuple[str, str]) -> float:
        """The spread that E1 adds on the logarithmic scale: that of the interval with it less that of the interval without it."""
        r = table.get(key)
        width = lambda c: (math.log(c[1]) - math.log(c[0])) / 3.92
        return math.sqrt(max(0.0, width(r["under"]["E1"]["ci"]) ** 2 - width(r["ci"]) ** 2)) if r and "E1" in r["under"] else 0.0

    E1_ROW = {"H2b command against path": ("RQ2 hazard ratio against path claims", "command"), "H2d comparison documents against instruction files, path": ("RQ2 hazard ratio, README and CONTRIBUTING against instruction files", "path"),
              "H3a repair, command against path": ("RQ3 hazard ratio of repair against path claims", "command"), "H3b repair, version against path": ("RQ3 hazard ratio of repair against path claims", "version")}
    out: dict = {"H4_with_the_rule_on_single_repositories": rule4, "runs": argv, "repositories": R, "margin_on_standard_errors": MARGIN, "sizes": list(SIZES), "estimates": {}, "hazard_ratios": {}, "events": {}}
    for i, (name, (fn, null, how)) in enumerate(q.items()):
        est = float(fn(one[None, :])[0])
        rows = {}
        for n in SIZES:
            v = spread(fn, R, n, np.random.default_rng(1000 + i))
            sd = float(v.std()) * MARGIN
            rows[n] = {"half_width": round(1.96 * sd / (est if how == "relative" else 1.0), 4)}
            if null is not None and sd > 0:
                rows[n] |= {"power_strict": round(power(est - null, sd, 0.05 / FAMILY), 3), "power_05": round(power(est - null, sd, 0.05), 3)}
        out["estimates"][name] = {"estimate": round(est, 5), "half_width_is": how, "null": null, "by_size": rows}
    # hazard ratios
    n0 = R
    ev = {(g, k): float(vec[("decay", f"{g}/{k}")]["events"].sum()) for g in ("agent", "doc") for k in KINDS}
    rp = {k: float(vec[("repair", f"agent/{k}")]["repaired"].sum()) for k in KINDS}
    for name, model, var, d1, d2 in (
        ("H2a version against path", "kinds", "version", ev["agent", "version"], ev["agent", "path"]), ("H2b command against path", "kinds", "command", ev["agent", "command"], ev["agent", "path"]),
        *((f"H2d comparison documents against instruction files, {k}", f"group/{k}", "doc", ev["doc", k], ev["agent", k]) for k in KINDS),
        ("H3a repair, command against path", "repair_kinds", "command", rp["command"], rp["path"]), ("H3b repair, version against path", "repair_kinds", "version", rp["version"], rp["path"]),
    ):
        m = fitted.get(model, {})
        if m.get("fitted"):
            h = m["hazard_ratio"][var]
            se0, how, hr = h["se"], "robust standard error of the fitted model", h["hr"]
        else:  # too few events for a model: Schoenfeld's formula with a design effect of 4, the largest measured in the other models rounded up
            d1, d2 = max(d1, 1.0), max(d2, 1.0)
            p = d1 / (d1 + d2)
            se0, how, hr = math.sqrt(4 / ((d1 + d2) * p * (1 - p))), "Schoenfeld formula, design effect 4", None
        rows = {}
        for n in SIZES:
            se = se0 * math.sqrt(n0 / n) * MARGIN
            if m.get("fitted"):
                t = [established_ratio(np.array([s * x for x in h["_pull"].values()] + [0.0] * (R - len(h["_pull"]))), n, np.random.default_rng(7), N01.inv_cdf(1 - 0.05 / FAMILY / 2)) for s in (1, -1)]
                rule = {"simulated_strict": round(math.exp(max(x[0] for x in t)), 2), "simulated_strict_without_any_one_repository": round(math.exp(max(x[1] for x in t)), 2)}
            else:
                rule = {}
            rows[n] = rule | {"events_smaller_group": round(min(d1, d2) * n / n0), "detectable_strict": round(math.exp(smallest(se, 0.05 / FAMILY)), 2),
                       "detectable_05": round(math.exp(smallest(se, 0.05)), 2), "interval_factor": round(math.exp(1.96 * se), 3)}
            if name in E1_ROW and hr:
                lab = label_part(E1_ROW[name])
                z = N01.inv_cdf(1 - 0.05 / FAMILY / 2)
                rows[n] |= {"detectable_strict_with_label_error": round(math.exp(z * math.hypot(se, lab) + N01.inv_cdf(0.8) * se), 2), "interval_factor_with_label_error": round(math.exp(1.96 * math.hypot(se, lab)), 3),
                            "label_error_alone": round(math.exp(z * lab), 2), "at_the_effect_seen": at_effect(math.log(hr), se, lab, 0.05 / FAMILY)}
        out["hazard_ratios"][name] = {"estimate_so_far": hr, "standard_error_from": how, "by_size": rows}
    for (g, k), e in ev.items():
        out["events"][f"{g}/{k}"] = {"seen": e, "by_size": {n: round(e * n / n0) for n in SIZES}}
    (DATA_DIR / "stream" / "power.json").write_text(json.dumps(out, indent=1))
    # the table of the protocol, section 4.6
    E, H = out["estimates"], out["hazard_ratios"]
    pc = lambda x: f"{100 * x:.0f}%"
    pts = lambda x: f"{100 * x:.1f}"
    each = lambda fmt: (lambda n: " / ".join(fmt(k, n) for k in KINDS))
    lines = [("Claims gone stale in instruction files", each(lambda k, n: f"{out['events'][f'agent/{k}']['by_size'][n]:,}")),
             ("Rate of going stale, all follow-up: half-width, relative", each(lambda k, n: pc(E[f"rate over all follow-up, {k}"]["by_size"][n]["half_width"]))),
             ("Rate of going stale in 2026: half-width, relative", each(lambda k, n: pc(E[f"rate in 2026, quarters weighted equally, {k}"]["by_size"][n]["half_width"]))),
             ("Share corrected in the breaking commit: half-width, points", each(lambda k, n: pts(E[f"share corrected in the breaking commit, {k}"]["by_size"][n]["half_width"]))),
             ("Share of stale claims repaired: half-width, points", each(lambda k, n: pts(E[f"share of stale claims repaired, {k}"]["by_size"][n]["half_width"]))),
             ("Recall of the 30-day time-to-live, by use: half-width, points", each(lambda k, n: pts(E[f"recall of ttl-30d by use, {k}"]["by_size"][n]["half_width"]))),
             ("Recall of the 30-day time-to-live, by repository: half-width, points", each(lambda k, n: pts(E[f"recall of ttl-30d by repository, {k}"]["by_size"][n]["half_width"]))),
             ("H2b, command against path: smallest hazard ratio detected", lambda n: f"{H['H2b command against path']['by_size'][n]['detectable_strict']:.2f}"),
             ("H2d, documents against notes, path: factor of the interval", lambda n: f"{H['H2d comparison documents against instruction files, path']['by_size'][n]['interval_factor']:.2f}"),
             ("H3a, H3b, repair of commands, versions against paths: smallest ratio detected", lambda n: f"{H['H3a repair, command against path']['by_size'][n]['detectable_strict']:.2f} / {H['H3b repair, version against path']['by_size'][n]['detectable_strict']:.2f}"),
             *((f"H4, {k}, power to tell the difference from the margin, by use / by repository (strict level)", (lambda k: lambda n: " / ".join(f"{E[f'H4 checks per use, structural trigger minus 7-day time-to-live, by {w}, {k}']['by_size'][n]['power_strict']:.2f}" for w in ("use", "repository")))(k)) for k in ("path", "command")),
             ("The same, path / command by use, if no single repository may change it", lambda n: " / ".join(f"{rule4[f'{k}, by use'][n]['simulated_strict_without_any_one_repository']:.2f}" for k in ("path", "command"))),
             ("H2b, H3a, H3b: smallest ratio detected, if no single repository may change it", lambda n: " / ".join(f"{H[h]['by_size'][n].get('simulated_strict_without_any_one_repository', float('nan')):.2f}" for h in ("H2b command against path", "H3a repair, command against path", "H3b repair, version against path")))]
    sz = [n for n in SIZES if n in (500, 1000, 2000, 2500, 3000, 4000, 6000, 9000)]
    md = "| Repositories | " + " | ".join(f"{n:,}" for n in sz) + " |\n|---|" + "---|" * len(sz) + "\n" + "".join(f"| {name} | " + " | ".join(f(n) for n in sz) + " |\n" for name, f in lines)
    (DATA_DIR / "stream" / "power_table.md").write_text(md)
    print(md)
    print(f"{R} repositories\n{'half-width of the 95% interval':58}{'estimate':>10}" + "".join(f"{n:>8}" for n in SIZES))
    for name, e in out["estimates"].items():
        print(f"{name:58}{e['estimate']:>10.3f}" + "".join(f"{r['half_width']:>8.3f}" for r in e["by_size"].values()) + ("  (relative)" if e["half_width_is"] == "relative" else ""))
        if e["null"] is not None:
            print(f"{'     power at 0.05/4':58}{'':>10}" + "".join(f"{r['power_strict']:>8.2f}" for r in e["by_size"].values()))
    print("\nsmallest hazard ratio detected with 80% power at 0.05/4")
    for name, e in out["hazard_ratios"].items():
        print(f"{name:58}{e['estimate_so_far'] or 0:>10.3f}" + "".join(f"{r['detectable_strict']:>8.2f}" for r in e["by_size"].values()))
        print(f"{'     factor of the 95% interval; events in smaller group':58}{'':>10}" + "".join(f"{r['interval_factor']:>8.2f}" for r in e["by_size"].values()) + "  " + str([r["events_smaller_group"] for r in e["by_size"].values()]))
    print({k: v["by_size"] for k, v in out["events"].items()})


if __name__ == "__main__":
    main(sys.argv[1:])
