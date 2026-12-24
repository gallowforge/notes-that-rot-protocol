"""Planted truth, judged: many synthetic data sets per plan, the final tables against the planted answer.

The rules were written before the data sets were made. The command fails (exit status 3) if one is broken.

 R1 Every planted claim is found once, with its outcome and its times; every replay number equals the count made by
    walking over every use; the totals in the final table equal the sums of those counts.
 R2 Planted ratios and rates are recovered: the mean estimate over the data sets is within 10% of the planted value or
    within three of its own standard errors (with a single data set: its interval contains the planted value), and at least 85% of the 95% intervals contain the planted value.
 R3 Where nothing was planted, nothing is reported: of all tests of a true null hypothesis at most 10% have p < 0.05,
    and in at most 10% of the data sets a test is significant after Holm's correction.
 R4 No trend is made out of nothing: with a constant share left stale, claims that keep being added, repositories that
    enter at all times, notes that end and a hazard that falls with claim age, the mean slope of the share left stale is
    within 1 percentage point per quarter of zero, and no data set shows half the slope seen in the real slice (-6 points).
 R5 A planted fall is recovered: every quarter's share within 5 points of the planted one on average.
 R6 An effect of claim age alone is not taken for a calendar trend by the age-adjusted model (within 1.5 points of zero).
"""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

import numpy as np

from .paths import DATA_DIR, ROOT, WORKERS
from .planted import PLANS, TRUTH, compare, compare_replay, make
from .verdict import holm

SETS = {"effects": 12, "nothing": 18, "flat share": 18, "falling share": 12, "age effect only": 12}
REPOS = 100
OUT = ROOT / "validation" / "planted-truth"
KINDS = ("path", "command", "version")
QS = ("2025Q4", "2026Q1", "2026Q2", "2026Q3", "2026Q4")
SLICE_SLOPE = -12.0  # the real slice, path claims, in points per quarter; half of it is the limit of R4


# everything a number of the study passes through, and the synthetic data themselves
SOURCES = ("bootstrap", "check", "extract", "gitrepo", "head", "history", "ifiles", "labelerror", "labels", "lastday", "manifests", "planted", "planted_report", "policy", "rates", "stats", "stream", "study", "verdict", "versions")


def code_version() -> str:
    """One hash over the program files the result depends on: a recorded result belongs to exactly this code."""
    h = hashlib.sha256()
    for m in SOURCES:
        h.update(m.encode() + b"\0" + (Path(__file__).parent / f"{m}.py").read_bytes() + b"\0")
    return h.hexdigest()


def remove(run: str) -> None:
    """Delete one synthetic data set, and only that."""
    assert run.startswith("planted-") and "/" not in run and ".." not in run
    for p in (DATA_DIR / "stream" / run, DATA_DIR / "scratch" / "planted-src" / run):
        if p.exists():
            shutil.rmtree(p)
    (TRUTH / f"{run}.json").unlink(missing_ok=True)


def one_set(job: tuple) -> dict:
    name, seed = job
    from . import study

    study.B_CURVE, study.DRAWS = 10, 2000
    run = f"planted-{name.replace(' ', '-')}-{seed}"
    plan = PLANS[name]
    try:
        T = make(plan, run, seed, REPOS, workers=1)
        a, b = compare(run), compare_replay(run)
        o = study.run([run], with_cox="main models")  # the Cox models are a side check of the protocol and are left out here
        res = {"plan": name, "seed": seed, "claims": a["counts"], "claim_differences": a["differences"][:5], "replay": {k: v for k, v in b.items() if k != "differences"}, "replay_differences": b["differences"][:5],
               "copies_excluded": sum(o["files_excluded"].values()), "estimates": estimates(o, plan), "p": nulls(o, plan), "significant": [n for n, x in holm(o["confirmatory"]["p_values"]).items() if x["significant"]],
               "trend": {k: {kk: {m: v[m] for m in v if m != "share_left_stale"} for kk, v in o["breaking_changes"][f"agent/{k}"]["trend_of_share_left_stale"].items() if v.get("fitted")} for k in KINDS},
               "share_left_stale": {k: (o["breaking_changes"][f"agent/{k}"]["trend_of_share_left_stale"]["not corrected in the breaking commit"].get("share_left_stale")) for k in KINDS},
               "slope_with_injected_errors": {v: slope(study.run([run], with_cox=False, variant=v)) for v in INJECTED} if name == "flat share" else {},
               "rate_trend": {k: {n: (o["models"].get(f"trend/{k}{n}") or {}).get("hazard_ratio", {}).get("per quarter") for n in ("", ", without claim age")} for k in KINDS},
               "table_totals": totals(o, T) if plan.cut_clones == 0 else None}
        return res
    finally:
        remove(run)


INJECTED = ("I10", "I20", "I30", "I40", "I50")  # percent of the stale claims reported in the first quarter that are wrong, falling to none in the last


def slope(o: dict) -> dict:
    """Path claims: slope of the share left stale, plain, with claim age, and inside repositories."""
    v = o["breaking_changes"]["agent/path"]["trend_of_share_left_stale"]["not corrected in the breaking commit"]
    return {m: v[m]["points_per_quarter"] for m in ("crude", "adjusted_for_claim_age", "adjusted_for_claim_age, inside repositories") if v.get("fitted") and m in v}


def estimates(o: dict, plan) -> list[dict]:
    """[(what, planted, estimate, interval)] for everything whose planted value is a single number."""
    M = o["models"]
    hr = lambda model, var: ((M.get(model) or {}).get("hazard_ratio") or {}).get(var)
    rows = []

    def add(what, planted, x, est="hr"):
        if x and x.get(est) is not None and x.get("ci"):
            rows.append({"what": what, "planted": round(planted, 4), "est": x[est], "ci": x["ci"]})

    b = plan.breaking
    trendless = not plan.left_by_quarter and plan.left_young is None
    if trendless:
        add("hazard ratio, version against path", b["version"] / b["path"], hr("kinds", "version"))
        add("hazard ratio, command against path", b["command"] / b["path"], hr("kinds", "command"))
        add("hazard ratio, README against note, path", plan.doc, hr("group/path", "doc"))
        for k in KINDS:
            add(f"hazard ratio, first 30 days against days 31 to 180, {k}", plan.early, hr(f"early/{k}", "early"))
            r = o["decay"][f"agent/{k}"]["rates_by_claim_age"]
            add(f"gone stale per 100 claim-months, days 0 to 30, {k}", b[k] * plan.left * plan.early, r["day_0_30_rate"], "est")
            add(f"gone stale per 100 claim-months, days 31 to 180, {k}", b[k] * plan.left, r["day_31_180_rate"], "est")
            x = o["breaking_changes"][f"agent/{k}"]["all"]["share_corrected_at_once"]
            add(f"share corrected in the breaking commit, {k}", 1 - plan.left, x, "est")
    add("hazard ratio of repair, command against path", plan.repair["command"] / plan.repair["path"], hr("repair_kinds", "command"))
    add("hazard ratio of repair, version against path", plan.repair["version"] / plan.repair["path"], hr("repair_kinds", "version"))
    return rows


def nulls(o: dict, plan) -> list[tuple[str, float]]:
    """p-values of every test whose null hypothesis is true under this plan."""
    out = []
    M = o["models"]
    p = lambda model, var: (((M.get(model) or {}).get("hazard_ratio") or {}).get(var) or {}).get("p")
    if not plan.left_by_quarter and plan.left_young is None:
        for what, model, var, null in (("command against path", "kinds", "command", plan.breaking["command"] == plan.breaking["path"]), ("version against path", "kinds", "version", plan.breaking["version"] == plan.breaking["path"]),
                                       ("README against note", "group/path", "doc", plan.doc == 1), *((f"early, {k}", f"early/{k}", "early", plan.early == 1) for k in KINDS),
                                       *((f"trend of the rate, {k}", f"trend/{k}", "per quarter", True) for k in KINDS),
                                       ("repair, command against path", "repair_kinds", "command", plan.repair["command"] == plan.repair["path"]), ("repair, version against path", "repair_kinds", "version", plan.repair["version"] == plan.repair["path"])):
            if null and p(model, var) is not None:
                out.append((what, p(model, var)))
        for k in KINDS:
            v = o["breaking_changes"][f"agent/{k}"]["trend_of_share_left_stale"]["not corrected in the breaking commit"]
            if v.get("fitted"):
                out.append((f"trend of the share left stale, {k}", v["adjusted_for_claim_age"]["p"]))
    return out


def totals(o: dict, T: dict) -> dict:
    """The final replay table against the sums of the use-by-use counts (no repository or note is excluded in these sets)."""
    from .policy import POLICIES

    n = same = 0
    diffs = []
    for g in ("agent", "doc"):
        for k in KINDS:
            cell = o["replay"].get(f"commits/{g}/{k}")
            U = [r["replay"].get(f"{g}/{k}") or {"uses": 0, "stale": 0, "policies": {}} for r in T["repositories"]]
            uses, stale = sum(u["uses"] for u in U), sum(u["stale"] for u in U)
            want = {"uses": (cell["uses"], uses), "stale": (cell["stale_uses"], stale)}
            for p in POLICIES:
                c, f, x = (sum(u["policies"].get(p, [0, 0, 0])[i] for u in U) for i in range(3))
                v = cell["policies"][p]
                want |= {f"{p} caught": (v["recall"]["num"], c), f"{p} false alarms": (v["false_alarm_rate"]["num"], f), f"{p} checks": (v["checks_per_use"]["num"], x)}
            for name, (a, b) in want.items():
                n += 1
                same += a == b
                if a != b:
                    diffs.append((g, k, name, a, b))
    return {"numbers": n, "equal": same, "differences": diffs[:5]}


def judge(S: list[dict]) -> tuple[list[tuple[str, bool, str]], list[dict]]:
    rules = []
    c = {k: sum(s["claims"][k] for s in S) for k in S[0]["claims"]}
    r = {k: sum(s["replay"][k] for s in S) for k in S[0]["replay"]}
    tt = [s["table_totals"] for s in S if s["table_totals"]]
    ok = c["claims planted"] == c["claims found"] == c["same outcome and same times"] and not c["claims the pipeline found that were not planted"] and r["numbers compared"] == r["equal"] and all(x["numbers"] == x["equal"] for x in tt)
    rules.append(("R1", ok, f"{c['same outcome and same times']:,} of {c['claims planted']:,} claims have the planted outcome and times; {r['equal']:,} of {r['numbers compared']:,} replay numbers equal; "
                  f"{sum(x['equal'] for x in tt):,} of {sum(x['numbers'] for x in tt):,} totals of the final tables equal"))
    by: dict = {}
    for s in S:
        for e in s["estimates"]:
            by.setdefault((s["plan"], e["what"], e["planted"]), []).append(e)
    table = []
    for (plan, what, planted), es in by.items():
        ratio = what.startswith("hazard")
        x = np.array([e["est"] for e in es])
        z = np.log(x) if ratio else x
        mean, se = float(np.exp(z.mean()) if ratio else z.mean()), float(z.std(ddof=1) / np.sqrt(len(z))) if len(z) > 1 else 0.0
        off = abs(z.mean() - (np.log(planted) if ratio else planted))
        cover = sum(e["ci"][0] <= planted <= e["ci"][1] for e in es)
        table.append({"plan": plan, "what": what, "planted": planted, "mean_estimate": round(mean, 4), "data_sets": len(es), "intervals_that_contain_it": cover,
                      "recovered": bool(abs(mean / planted - 1) <= 0.10 or off <= 3 * se) if len(z) > 1 else cover == 1})
    n, cov = sum(t["data_sets"] for t in table), sum(t["intervals_that_contain_it"] for t in table)
    bad = [f"{t['plan']}: {t['what']}" for t in table if not t["recovered"]]
    rules.append(("R2", not bad and cov / n >= 0.85, f"{len(table) - len(bad)} of {len(table)} planted values recovered; {cov} of {n} intervals ({100 * cov / n:.0f}%) contain the planted value" + (f"; not recovered: {bad}" if bad else "")))
    p = [x for s in S for x in s["p"]]
    low = sum(x[1] < 0.05 for x in p)
    zero = [s for s in S if s["plan"] == "nothing"]
    false = sum(any(not d.startswith("H4") for d in s["significant"]) for s in zero)
    rules.append(("R3", low / len(p) <= 0.10 and false / max(1, len(zero)) <= 0.10, f"{low} of {len(p)} tests of a true null have p < 0.05 ({100 * low / len(p):.1f}%); {false} of {len(zero)} data sets without any effect have a significant test after the correction for several tests"))
    for rule, plan, model, limit, extra in (("R4", "flat share", "crude", 1.0, True), ("R4", "nothing", "crude", 1.0, True), ("R6", "age effect only", "adjusted_for_claim_age", 1.5, False)):
        v = np.array([s["trend"]["path"]["not corrected in the breaking commit"][model]["points_per_quarter"] for s in S if s["plan"] == plan])
        if not len(v):
            continue
        rules.append((f"{rule} ({plan})", bool(abs(v.mean()) <= limit and (not extra or v.min() > SLICE_SLOPE / 2)), f"path claims, {model.replace('_', ' ')}: mean slope {v.mean():+.2f} points per quarter over {len(v)} data sets, from {v.min():+.1f} to {v.max():+.1f}"
                      + (f"; without the age adjustment {np.mean([s['trend']['path']['not corrected in the breaking commit']['crude']['points_per_quarter'] for s in S if s['plan'] == plan]):+.2f}" if model != "crude" else "")))
    F = [s for s in S if s["plan"] == "falling share"]
    if F:
        plan = PLANS["falling share"]
        got = {q: float(np.mean([s["share_left_stale"]["path"][q]["crude"] for s in F])) for q in QS}
        rules.append(("R5", all(abs(got[q] - plan.left_by_quarter.get(q, plan.left)) <= 0.05 for q in QS), "path claims, planted / recovered: " + ", ".join(f"{q} {100 * plan.left_by_quarter.get(q, plan.left):.0f}/{100 * got[q]:.0f}%" for q in QS)))
    return rules, table


def main(argv: list[str]) -> int:
    few = "--quick" in argv
    jobs = [(n, s) for i in range(max(SETS.values())) for n, k in SETS.items() for s in [i + 1] if i < (1 if few else k)]
    t0, S, code = time.monotonic(), [], code_version()
    with ProcessPoolExecutor(WORKERS, max_tasks_per_child=4) as ex:
        # Work is handed out as places become free. Handing out everything at once hangs under Python 3.12: a worker that has done its
        # four sets leaves, and nobody replaces it until the next submission.
        flying, left = set(), jobs[::-1]
        while flying or left:
            while left and len(flying) < WORKERS:
                flying.add(ex.submit(one_set, left.pop()))
            ready, flying = wait(flying, return_when=FIRST_COMPLETED)
            S += [f.result() for f in ready]
            s = S[-1]
            print(len(S), len(jobs), s["plan"], s["seed"], s["claims"]["same outcome and same times"], "/", s["claims"]["claims planted"], s["replay"]["equal"], "/", s["replay"]["numbers compared"], round(time.monotonic() - t0), "s", flush=True)
    S.sort(key=lambda s: (list(SETS).index(s["plan"]), s["seed"]))
    if code_version() != code:
        raise SystemExit("the code changed during the run: the result belongs to no version")
    rules, table = judge(S)
    flat = [s for s in S if s["slope_with_injected_errors"]]
    injected = {v: {m: round(float(np.mean([s["slope_with_injected_errors"][v][m] for s in flat])), 2) for m in flat[0]["slope_with_injected_errors"][v]} for v in INJECTED} if flat else {}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / ("quick.json" if few else "results.json")).write_text(json.dumps({"code": code, "repositories_per_data_set": REPOS, "rules": rules, "injected_errors": injected, "recovery": table, "data_sets": S}, indent=1))
    print("a flat share with errors injected, mean slope of path claims:", json.dumps(injected))
    for r in rules:
        print("PASS" if r[1] else "FAIL", r[0], r[2])
    return 0 if all(r[1] for r in rules) else 3  # 3: finished, a rule is broken (run.sh does not start such a unit again)


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
