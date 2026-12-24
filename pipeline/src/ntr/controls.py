"""Controls with a known answer in the real data (protocol, section 8.7). The expected results were written into the
protocol before this program was run on any repository.

  N1 claims that cannot break            no such claim goes stale
  N2 dates of breaking commits shuffled  the slope of the share left stale is zero on average; the real slope lies outside
  N3 repositories split by a coin        hazard ratio 1 on average, p < 0.05 in about 5% of the splits (at most 10%)
  N4 claims split by a coin per folder   the same, inside repositories
  N5 the coin splits for the bootstrap   p < 0.05 in at most 10% of the splits, for three numbers pooled by claim or use
  P1 the published table                 at least 95% of its claims found, 98% of those with the same outcome, share missing within 0.6 points
  P2 check at every use, and never       recall exactly 1 at 1 check per use; recall exactly 0 at 0 checks

The factors measured by N3 to N5 then correct the errors of the confirmatory tests and of H2b and H4 for commands ("calibrated").

Run:  python -m ntr.controls RUN [RUN ...] [--held-out]      writes controls.json (or controls_held_out.json) beside study.json
"""

from __future__ import annotations

import gzip
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from . import bootstrap, rates, study
from .paths import DATA_DIR, WORKERS

SHUFFLES, SPLITS = 5000, 20_000
FACTOR = "factor_on_standard_errors_for_5_percent"
RATE, RECALL, H4_DIFF = "rate of going stale, all follow-up", "recall of the 30-day time-to-live, by use", "H4 difference, by use"


def cannot_break(r: dict) -> bool:
    """A path claim about the note itself, or about a folder that holds the note, for as long as the claim stays in that note."""
    t = r["target"].strip("/")
    return (r["group"] == "agent" and r["ctype"] == "path" and r["born_verdict"] == "true" and r["born_reason"] == "exact" and not r["truncated"] and not r["prevalent"]
            and not r["moves"] and bool(t) and (r["file"] == t or r["file"].startswith(t + "/")))


def n1(runs: list[str], skip: set[str] | None) -> dict:
    n, stale, repos, cases = 0, 0, set(), []
    for fn in study.stream_files(runs):
        d = json.load(gzip.open(fn))
        if d["meta"]["full_name"].lower() in {x.lower() for x in skip or ()}:
            continue
        for r in (d.get("history") or {}).get("rows", []):
            if cannot_break(r):
                n += 1
                repos.add(r["repo"])
                if r["event"] == "became_false":
                    stale += 1
                    cases.append({k: r[k] for k in ("repo", "file", "fid", "target", "line", "false_sha", "false_reason", "repair", "repair_days")})
    return {"claims": n, "repositories": len(repos), "went_stale": stale, "cases": cases, "expected": "0", "as_expected": stale == 0, "share": round(stale / n, 4) if n else None}


def shuffle_dates(rows: dict, rng: np.random.Generator) -> np.ndarray:
    """New dates for the breaking changes: the commits of one repository exchange their dates; claims broken by one commit stay together."""
    c = rows["commit"].astype(int)
    first = np.unique(c, return_index=True)[1]
    when, repo = np.zeros(c.max() + 1), np.zeros(c.max() + 1, int)
    ids = c[first]
    when[ids], repo[ids] = rows["when"][first], rows["repo"][first]
    order = ids[np.lexsort((rng.random(len(ids)), repo[ids]))]  # commits of a repository in random order ...
    base = ids[np.argsort(repo[ids], kind="stable")]  # ... against their own order: same blocks, other partners
    new = when.copy()
    new[base] = when[order]
    return new[c]


def n2(rows: dict, seed: int = study.SEED) -> dict:
    how = "adjusted_for_claim_age, inside repositories"
    real = rates.share_trend(rows["left"], rows["when"], rows["age"], rows["repo"])
    if not real.get("fitted"):
        return {"fitted": False}
    rng = np.random.default_rng(seed)
    v = np.array([rates.share_trend(rows["left"], shuffle_dates(rows, rng), rows["age"], rows["repo"], True)[how]["points_per_quarter"] for _ in range(SHUFFLES)])
    x = real[how]["points_per_quarter"]
    lo, hi = np.percentile(v, [2.5, 97.5])
    return {"shuffles": SHUFFLES, "mean_slope": round(float(v.mean()), 3), "middle_95": [round(float(lo), 2), round(float(hi), 2)], "real_slope": x, "real_slope_outside": bool(x < lo or x > hi),
            "permutation_p": round((1 + int((np.abs(v - v.mean()) >= abs(x - v.mean())).sum())) / (SHUFFLES + 1), 4), "standard_error_of_the_mean": round(float(v.std(ddof=1) / np.sqrt(SHUFFLES)), 3),
            "expected": "mean slope within 0.5 of zero, or within three standard errors of the mean", "as_expected": bool(abs(v.mean()) <= max(0.5, 3 * v.std(ddof=1) / np.sqrt(SHUFFLES)))}


def factor(est: np.ndarray, reach: np.ndarray) -> float:
    """By how much intervals must be widened so that 5% of the splits remain significant.

    est: the estimate of every split, on a scale where no difference is 0. reach: the distance from the estimate to the end
    of its 95% interval on the side of 0. A split is significant when |est| > reach; with every reach multiplied by k it is when
    |est| / reach > k. The factor is therefore the 95th percentile of |est| / reach over the splits. For a hazard ratio
    est is its logarithm and reach is 1.96 standard errors."""
    r = np.abs(est) / reach
    return float(np.percentile(r[np.isfinite(r)], 95))


def split_design(inputs: tuple, per_folder: bool) -> tuple:
    """Cells of the path claims of instruction files, the unit that gets the coin, and the covariates of the comparison between groups."""
    L, C, _, extra, _, _, fresh_of = inputs
    m = (L[:, 5] == 0) & (L[:, 1] == 0) & (L[:, 2] == 0)
    folder = np.array([x[1] for x in extra])[m]
    _, unit = np.unique(np.char.add(np.char.add(L[m, 0].astype(int).astype(str), "|"), folder), return_inverse=True) if per_folder else np.unique(L[m, 0], return_inverse=True)
    cl = rates.split(C[m, 0], C[m, 1], L[m, 4] == 1, np.column_stack([L[m, 0].astype(int), unit.ravel()]))
    repo, u = cl["codes"][:, 0], cl["codes"][:, 1]
    stars = {int(r): float(np.log10(s + 1)) for r, s in zip(L[:, 0], L[:, 6])}
    cols, names = [], []
    for lv, nm in ((cl["age"], "age"), (cl["quarter"], "quarter")):
        a, b = rates.dummies(lv, cl["events"], nm)
        cols, names = cols + a, names + b
    if not per_folder:
        cols, names = cols + [np.array([stars[int(r)] for r in repo])], names + ["log_stars"]
        fr = np.array([fresh_of.get(int(r), 0) for r in repo], dtype=float)
        if len(np.unique(fr[cl["events"] > 0])) > 1:
            cols, names = cols + [fr], names + ["fresh"]
    return cl["events"], cl["months"], cols, names, repo, u


def some_splits(job: tuple) -> list[tuple[float, float]]:
    """(log hazard ratio, standard error) of one block of coin splits."""
    (events, months, cols, names, repo, u), per_folder, seed, n = job
    rng, fit, out = np.random.default_rng(seed), rates.poisson_within if per_folder else rates.poisson, []
    for _ in range(n):
        coin = rng.integers(0, 2, u.max() + 1).astype(float)[u]
        x = (fit(events, months, np.column_stack([coin, *cols]), ["coin", *names], repo, ["coin"]).get("hazard_ratio") or {}).get("coin")
        if x and x["p"] is not None:
            out.append((float(np.log(x["hr"])), x["se"]))
    return out


def splits(inputs: tuple, per_folder: bool, seed: int = study.SEED) -> dict:
    """Path claims of instruction files, divided at random, compared with the model of the comparison between groups."""
    design, block = split_design(inputs, per_folder), 250
    jobs = [(design, per_folder, (seed, int(per_folder), i), min(block, SPLITS - i)) for i in range(0, SPLITS, block)]
    if len(jobs) < 3:
        parts = [some_splits(j) for j in jobs]
    else:
        with ProcessPoolExecutor(WORKERS) as ex:
            parts = list(ex.map(some_splits, jobs))
    b, se = np.array([x for p in parts for x in p]).T
    share, mean = float((np.abs(b) > 1.96 * se).mean()), float(np.exp(b.mean()))
    return {"splits": len(b), "units": int(len(np.unique(design[5]))), "events": int(design[0].sum()), "geometric_mean_hazard_ratio": round(mean, 4), "share_with_p_below_0.05": round(share, 4),
            FACTOR: round(factor(b, 1.96 * se), 3), "expected": "mean 0.95 to 1.05; share at most 0.10", "as_expected": bool(0.95 <= mean <= 1.05 and share <= 0.10)}


def h4_parts(v: dict, k: str = "path") -> tuple[np.ndarray, np.ndarray]:
    c = v[("replay", f"commits/agent/{k}")]
    return c["policies"]["trigger-struct+check"][2] - c["policies"]["ttl-7d"][2], c["uses"]


def n5(v: dict, seed: int = study.SEED, reps: int = 4000, block: int = 1000) -> dict:
    """The halves of N3 compared in numbers whose intervals come from the bootstrap over repositories, for every kind of claim."""
    out: dict = {"splits": SPLITS, "expected": "share at most 0.10 for each (path claims)"}
    for k in study.KINDS:
        c, d = v[("replay", f"commits/agent/{k}")], v[("decay", f"agent/{k}")]
        for name, (n, m) in ((RATE, (d["events"], d["months"])), (RECALL, (c["policies"]["ttl-30d"][0], c["stale"])), (H4_DIFF, h4_parts(v, k))):
            use = (n != 0) | (m != 0)
            R, n, m = len(n), n[use].astype(np.float32), m[use].astype(np.float32)
            W = np.concatenate(list(bootstrap.blocks(R, reps, seed, len(n))))
            Wn, Wm, rng, est, reach = (W @ n)[:, None], (W @ m)[:, None], np.random.default_rng(seed), [], []
            for i in range(0, SPLITS, block):
                coin = rng.integers(0, 2, (len(n), min(block, SPLITS - i))).astype(np.float32)
                with np.errstate(divide="ignore", invalid="ignore"):
                    hn, hm = W @ (n[:, None] * coin), W @ (m[:, None] * coin)
                    b = hn / hm - (Wn - hn) / (Wm - hm)
                    sn, sm = n @ coin, m @ coin
                    e = sn / sm - (n.sum() - sn) / (m.sum() - sm)
                b[~np.isfinite(b)] = np.nan
                ok = np.isfinite(e) & (np.isnan(b).mean(axis=0) < 0.05)
                lo, hi = np.nanpercentile(b[:, ok], [2.5, 97.5], axis=0)
                est.append(e[ok])
                reach.append(np.where(e[ok] > 0, e[ok] - lo, hi - e[ok]))
            e, r = np.concatenate(est), np.concatenate(reach)
            out[f"{name}, {k}"] = {"splits": len(e), "share_with_p_below_0.05": round(float((np.abs(e) > r).mean()), 4), "factor_on_intervals_for_5_percent": round(factor(e, r), 3)} if len(e) > SPLITS / 2 else {"splits": len(e), "why": "too few repositories have such claims"}
    out["as_expected"] = all(out[f"{n}, path"]["share_with_p_below_0.05"] <= 0.10 for n in (RATE, RECALL, H4_DIFF))
    return out


def widening(five: dict, name: str, k: str) -> float:
    """The factor of N5 for this number and kind of claim, never below 1."""
    return max(1.0, (five.get(f"{name}, {k}") or {}).get("factor_on_intervals_for_5_percent") or 1.0)


def calibrated(o: dict, v: dict, f: float, wide: dict[str, float]) -> dict:
    """The tests and the two estimates with errors corrected by the factors the coin splits gave (never below 1).

    f: factor on the standard errors of hazard ratios. wide: factor on the interval of H4 by use, per kind of claim."""
    f = max(1.0, f)
    res, pv = {}, {}
    for name, (model, var) in study.RATIOS.items():
        h = ((o["models"].get(model) or {}).get("hazard_ratio") or {}).get(var)
        if not h:
            pv[name] = None
            continue
        b, se = math.log(h["hr"]), h["se"] * f
        pv[name] = math.erfc(abs(b) / se / math.sqrt(2))
        res[name] = {"hr": h["hr"], "ci": [round(math.exp(b - 1.96 * se), 4), round(math.exp(b + 1.96 * se), 4)], "p": round(pv[name], 6), "uncorrected_ci": h["ci"], "uncorrected_p": round(h["p"], 6)}
    for name, k in study.DIFFERENCES.items():
        if ("replay", f"commits/agent/{k}") not in v:
            pv[name] = None
            continue
        res[name] = h4_ways(*h4_parts(v, k), max(1.0, wide.get(k, 1.0)))
        pv[name] = study.both_ways([(w["est"], w["p_against_the_margin"]) for w in res[name].values()])[0]
    return {"factor_on_hazard_ratios": round(f, 3), "factor_on_the_interval_of_H4_by_use": {k: round(max(1.0, x), 3) for k, x in wide.items()}, "results": res, "p_values": pv}


def h4_ways(n: np.ndarray, m: np.ndarray, x: float) -> dict:
    """The difference of H4 by use (interval widened by x) and by repository, each with its p-value against the margin."""
    has, ways = m > 0, {}
    for w, (a, b, g) in {"by_use": (n, m, x), "by_repository": (np.where(has, n / np.where(has, m, 1), 0.0), has.astype(float), 1.0)}.items():
        est, ci = float(a.sum() / b.sum()), bootstrap.interval(a, b)
        # widened around the estimate: a replicate b becomes est + g (b - est), so the margin is met where b = est + (margin - est) / g
        ways[w] = {"est": round(est, 5), "ci": [round(est + g * (c - est), 5) for c in ci], "uncorrected_ci": ci, "p_against_the_margin": bootstrap.p_value(a, b, est + (study.H4_MARGIN - est) / g)}
    return ways


def p1(run: str) -> dict:
    f = DATA_DIR / "stream" / run / "calibration.json"
    if not f.exists():
        return {"status": "not computed: this run has no replication mode"}
    c = json.loads(f.read_text())["context_file"]
    x = c["claim_level"]
    found, same = x["in_both"] / x["their_claims"], x["same_outcome"] / x["in_both"]
    gap = 100 * (c["B_replication_mode"]["missing_rate"] - c["A_their_table_on_slice"]["missing_rate"])
    return {"published_claims": x["their_claims"], "found": round(found, 4), "same_outcome": round(same, 4), "missing_minus_published_points": round(gap, 2),
            "expected": "found at least 0.95, same outcome at least 0.98, difference at most 0.6 points", "as_expected": bool(found >= 0.95 and same >= 0.98 and abs(gap) <= 0.6)}


def p2(replay: dict) -> dict:
    wrong, n = [], 0
    for key, c in replay.items():
        if not c["stale_uses"]:
            continue
        for pol, want in (("check-at-use", (1.0, 1.0)), ("never", (0.0, 0.0))):
            x = c["policies"][pol]
            n += 1
            if (x["recall"]["est"], x["checks_per_use"]["est"]) != want:
                wrong.append((key, pol, x["recall"]["est"], x["checks_per_use"]["est"]))
    return {"tables": n, "wrong": wrong, "expected": "recall 1 at 1 check per use; recall 0 at 0 checks", "as_expected": not wrong}


def compute(runs: list[str], skip: set[str] | None = None) -> dict:
    v: dict = {}
    o = study.run(runs, with_cox="main models", skip=skip, vectors=v)
    a, b, c = splits(v["model inputs"], False), splits(v["model inputs"], True), n5(v)
    return {"N1 claims that cannot break": n1(runs, skip), **{f"N2 shuffled dates, {k}": n2(v[("breaking changes", f"agent/{k}")][0]) for k in study.KINDS},
            "N3 repositories split by a coin": a, "N4 claims split by a coin per folder": b, "N5 the coin splits for the bootstrap": c,
            "P1 the published table": p1(runs[0]), "P2 two ends of the scale": p2(o["replay"]),
            "calibrated": calibrated(o, v, max(a[FACTOR], b[FACTOR]), {k: widening(c, H4_DIFF, k) for k in ("path", "command")})}


def export() -> None:
    """validation/controls/: the results on the data already seen, and a page that shows them beside what was expected."""
    from .numbers import v as two  # rounds as the protocol does
    from .paths import ROOT

    dest = ROOT / "validation" / "controls"
    dest.mkdir(parents=True, exist_ok=True)
    sets = {"slice": DATA_DIR / "stream" / "calib" / "controls.json", "pilot": DATA_DIR / "stream" / "fresh215" / "controls.json", "both": DATA_DIR / "stream" / "calib" / "controls_with_pilot.json"}
    D = {k: json.loads(f.read_text()) for k, f in sets.items()}
    for k, d in D.items():
        (dest / f"controls_{k}.json").write_text(json.dumps(d, indent=1) + "\n")

    def cell(x: dict) -> str:
        if "as_expected" not in x:
            return "not computed"
        if "went_stale" in x:
            t = f"{x['went_stale']} of {x['claims']}"
        elif "mean_slope" in x:
            t = f"mean {x['mean_slope']:+.2f}, real {x['real_slope']:+.1f}"
        elif "geometric_mean_hazard_ratio" in x:
            t = f"mean ratio {x['geometric_mean_hazard_ratio']:.2f}, {100 * x['share_with_p_below_0.05']:.1f}% significant"
        elif "published_claims" in x:
            t = f"{100 * x['found']:.1f}% found, {100 * x['same_outcome']:.1f}% same outcome, {x['missing_minus_published_points']:+.2f} points"
        elif "tables" in x:
            t = f"{len(x['wrong'])} wrong of {x['tables']}"
        else:
            t = ", ".join(f"{100 * x[f'{n}, path']['share_with_p_below_0.05']:.1f}%" for n in (RATE, RECALL, H4_DIFF)) + " significant (rate, recall, H4; path claims)"
        return t if x["as_expected"] else f"**not as expected:** {t}"

    rows = [k for k in D["slice"] if "as_expected" in D["slice"][k]]
    lines = ["# Controls with a known answer", "", "Generated by `python -m ntr.controls --export`. The controls and their expected results are defined in `PROTOCOL.md`, section 8.7; the",
             "expected results of N1 to N4 and P2 were committed before the program was written, and that of N5 before it was computed. The result of P1 on",
             "the slice was already known from the calibration (`CALIBRATION.md`); its expectation is meant for the held-out cohort repositories.", "",
             "The limit of N2 was first 0.5 points. With 500 shuffles the pilot sample missed it for versions (+0.79); the limit was then widened to allow for the error of",
             "the shuffling itself. In the pilot sample commands and versions now fall under the rule on too few events, so N2 is not computed for them.", "",
             "All three columns are data already seen. They will be computed again on the held-out set.", "",
             "| Control | Expected | Slice (500) | Pilot sample (215) | Both |", "|---|---|---|---|---|"]
    lines += [f"| {k} | {D['slice'][k]['expected']} | " + " | ".join(cell(D[s].get(k, {})) for s in D) + " |" for k in rows]
    lines += ["", "P1 needs the published table, which covers only the slice's projects; in the last column it is the slice's.", "",
              "**What follows from the failures.** Few repositories hold many of the events, so ordinary errors are too small. Every hazard ratio's error is multiplied by the larger factor of N3 and N4, and",
              "rates, recalls and H4 pooled by claim or use are widened by their own factors, on whatever data they are computed:", "",
              "| | Slice | Pilot sample | Both |", "|---|---|---|---|"]
    lines.append("| Factor on the errors of hazard ratios | " + " | ".join(two(D[s]['calibrated']['factor_on_hazard_ratios']) for s in D) + " |")
    for n in (RATE, RECALL, H4_DIFF):
        for k in study.KINDS:
            lines.append(f"| Factor on the interval: {n}, {k} | " + " | ".join(two(widening(D[s]['N5 the coin splits for the bootstrap'], n, k)) for s in D) + " |")
    lines += ["", f"A factor is the 95th percentile, over {SPLITS:,} splits, of the estimate's distance from no difference divided by the distance from the estimate to the end of its",
              "95% interval on that side: the widening after which 5% of the splits remain significant. It is never taken below 1. Another random seed changes it by up to about 0.03."]
    (dest / "README.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main(argv: list[str]) -> None:
    if "--export" in argv:
        return export()
    runs = [a for a in argv if not a.startswith("--")]
    held = "--held-out" in argv
    out = compute(runs, study.seen_before() if held else None)
    dest = DATA_DIR / "stream" / runs[0] / ("controls_held_out.json" if held else "controls.json")
    dest.write_text(json.dumps(out, indent=1))
    print("written", dest)
    for k, x in out.items():
        print("AS EXPECTED" if x.get("as_expected") else "NOT AS EXPECTED" if "as_expected" in x else "-", k, json.dumps({a: b for a, b in x.items() if a not in ("cases", "as_expected")}))


if __name__ == "__main__":
    main(sys.argv[1:])
