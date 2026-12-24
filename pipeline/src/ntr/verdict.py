"""The verdicts of the study. This is the only program that calls a result supported, replicated or not established
(PROTOCOL.md, sections 3, 8.1 and 8.8; a test looks for these words in all other modules).

    python -m ntr.verdict RUN [--held-out]        writes verdicts.json and verdicts.md beside study.json

It computes nothing new. It reads what the other programs wrote (study, controls, influence, robust, variants) and goes through
the same steps for every confirmatory test:

  1. The p-value, with the factor of the coin splits, against the level that Holm's procedure gives the test. The four tests are always
     counted as four, also when one has too few events to be made.
  2. The answer: supported (significant, in the predicted direction if one was predicted); contradicted (significant the other way);
     alike (not significant, and the 95% interval holds 1 and lies inside 0.67 to 1.50); undecided (everything else).
  3. The same answer, at the same level, without any single repository.
  4. The same answer with the measured label error carried through (E1). H2d compares two groups of files. While events of README and CONTRIBUTING have no
     labels of their own, it also has to give the same answer with all errors in one group (E4c) and all in the other (E4d).
  5. The two samples, analysed alone, do not contradict each other: if their estimates differ at the 5% level, estimates on opposite
     sides of the null value end the matter, and on the same side the answer stands without one pooled size.

An answer that fails 3, 4 or 5 is "not established", with the reason. An undecided result stays undecided.
A missing input stops the program: no step is ever skipped in silence.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

from . import labels, study
from .paths import DATA_DIR

ALPHA, SIMILAR = 0.05, (0.67, 1.50)
SLOPE = "RQ3 trend of the share left stale, points per quarter (not corrected in the breaking commit)"
H4 = "RQ4 checks per use, structural trigger minus 7-day time-to-live"
# test -> (rows of influence.json, rows of robust.json and the variants (name, kind), predicted direction)
TESTS = {
    study.OPEN[0]: (["H2d hazard ratio, comparison documents against instruction files, path"], [("RQ2 hazard ratio, README and CONTRIBUTING against instruction files", "path")], 0),
    study.OPEN[1]: (["H3a hazard ratio of repair, command against path"], [("RQ3 hazard ratio of repair against path claims", "command")], +1),
    study.OPEN[2]: (["H3b hazard ratio of repair, version against path"], [("RQ3 hazard ratio of repair against path claims", "version")], 0),
    study.OPEN[3]: (["H4 checks per use, structural trigger minus 7-day time-to-live, path", "H4 checks per use, structural trigger minus 7-day time-to-live, by repository, path"], [(H4, "path"), (H4 + ", by repository", "path")], -1),
}
# finding of the slice -> [(row of influence.json, (name, kind) elsewhere, null value, side it was on)]
_slope = lambda k: [(f"RQ3 slope of the share left stale, points per quarter, {k}{w}", (SLOPE[:-1] + f"{w})", k), 0.0, -1) for w in ("", ", inside repositories")]
_alarm = lambda d: [(f"RQ4 false-alarm rate, structural touch minus age limit of {d} days{w}, path", (f"RQ4 false-alarm rate, structural touch minus age limit of {d} days{w}", "path"), 0.0, -1) for w in ("", ", by repository")]
FINDINGS = {
    "version claims go stale faster than path claims": [("H2a hazard ratio, version against path", ("RQ2 hazard ratio against path claims", "version"), 1.0, +1)],
    "a path claim is more likely to go stale in its first 30 days than from day 31 to 180": [("RQ2 hazard ratio, first 30 days against days 31 to 180, path", ("RQ2 hazard ratio, first 30 days against days 31 to 180", "path"), 1.0, +1)],
    "the share of breaking changes to path claims that the same commit corrects rose": _slope("path"),
    "the share of breaking changes to command claims that the same commit corrects rose": _slope("command"),
    "a 30-day time-to-live misses more than 5% of the stale uses of path claims": [(f"RQ4 recall, 30-day time-to-live{w}, path", (f"RQ4 recall, 30-day time-to-live{w}", "path"), 0.95, -1) for w in ("", ", by repository")],
    "the structural touch flag raises fewer false alarms on path claims than an age limit of 30 days": _alarm(30),
    "the structural touch flag raises fewer false alarms on path claims than an age limit of 90 days": _alarm(90),
}


# ---- the arithmetic, on plain numbers
def holm(p: dict[str, float | None], alpha: float = ALPHA) -> dict[str, dict]:
    """test -> {p, adjusted, significant, level}. level: what p has to stay at or below for the test to pass with the others as they are.
    Tests without a p-value count in the number of tests and are not significant."""
    m, out, worst, stopped = len(p), {}, 0.0, None
    for i, (x, name) in enumerate(sorted((x, n) for n, x in p.items() if x is not None)):
        worst = max(worst, min(1.0, x * (m - i)))
        level = stopped or alpha / (m - i)
        if x > level:
            stopped = level
        out[name] = {"p": x, "adjusted": round(worst, 6), "significant": stopped is None, "level": level}
    return out | {n: {"p": None, "adjusted": None, "significant": False, "level": None} for n, x in p.items() if x is None}


def of_ratio(est: float, p: float, ci: list, level: float, direction: int) -> str:
    if p <= level:
        return "supported" if not direction or (est > 1) == (direction > 0) else "contradicted"
    return "alike" if SIMILAR[0] < ci[0] <= 1 <= ci[1] < SIMILAR[1] else "undecided"


def of_h4(ways: list[tuple[float, float]], level: float) -> str:
    p, side = study.both_ways(ways)
    return "undecided" if p > level else "supported" if side < 0 else "contradicted"


def normal_p(est: float, ci: list, null: float) -> float:
    """Two-sided p-value from an estimate and its symmetric 95% interval (ratios: on the logarithmic scale)."""
    f = math.log if null == 1 else float
    se = (f(ci[1]) - f(ci[0])) / 3.92
    return math.erfc(abs(f(est) - f(null)) / se / math.sqrt(2)) if se > 0 else 0.0


def samples_apart(a: dict, b: dict, null: float) -> str | None:
    """"opposite" or "same side" when the estimates of the two samples differ at the 5% level, None when they do not."""
    f = math.log if null == 1 else float
    se = lambda x: (f(x["ci"][1]) - f(x["ci"][0])) / 3.92
    if abs(f(a["est"]) - f(b["est"])) <= 1.96 * math.hypot(se(a), se(b)):
        return None
    return "opposite" if (a["est"] - null) * (b["est"] - null) < 0 else "same side"


def judge(answer: str, without: dict[str, str], under: dict[str, str], samples: list[str | None]) -> dict:
    """Steps 3 to 5. without: repository -> answer without it. under: scenario -> answer. samples: one entry per number compared, None when the samples agree."""
    one, err = {r: a for r, a in without.items() if a != answer}, {s: a for s, a in under.items() if a != answer}
    notes = [f"without {r}: {a}" for r, a in one.items()] + [f"under {s}: {a}" for s, a in err.items()]
    if "opposite" in samples:
        notes.append("the two samples lie on opposite sides")
    fails = bool(notes) and answer != "undecided"
    if "same side" in samples:
        notes.append("the two samples differ in size: no pooled size is given")
    return {"verdict": "not established" if fails else answer, "answer_before_the_checks": answer, "decided_by": [w for w, x in (("one repository", one), ("label error", err), ("the two samples", "opposite" in samples)) if x] if fails else [], "notes": notes}


# ---- reading the other programs' results
class Missing(SystemExit):
    pass


def need(table: dict, key, what: str):
    if key not in table or table[key] is None:
        raise Missing(f"{what} has no entry for {key}: no verdict is given")
    return table[key]


def _p(null: float, x: dict) -> float:
    return x["p"] if x.get("p") is not None else normal_p(x["est"], x["ci"], null)


def both_samples(V: dict, key: tuple[str, str], null: float, wide: float) -> tuple[str | None, dict | None]:
    """The two samples' own results for one number, their intervals widened like the main one. (None, None) when the run has only one sample."""
    rows = [next((h for n, h in V.items() if n.startswith(s + ":")), None) for s in ("S2a", "S2b")]
    got = [((r or {}).get(key[0]) or {}).get(key[1]) for r in rows]
    if rows[0] is None or not rows[1] or not rows[1].get("repositories") or not rows[0].get("repositories"):
        return None, None
    if any(not x or not x.get("ci") for x in got):
        return None, {"note": "too few events in one of the samples"}
    f, g = (math.log, math.exp) if null == 1 else (float, float)
    got = [{"est": x["est"], "ci": [round(g(f(x["est"]) + wide * (f(c) - f(x["est"]))), 5) for c in x["ci"]]} for x in got]
    return samples_apart(*got, null), dict(zip(("cohort", "fresh"), got))


def scenarios(name: str, documents_labelled: bool) -> tuple[str, ...]:
    return ("E1",) if name != study.OPEN[0] or documents_labelled else ("E1", "E4c", "E4d")


def tests(controls: dict, influence: dict, robust: dict, V: dict, documents_labelled: bool) -> dict:
    """The confirmatory tests. influence: what -> row; robust: (result, kind) -> row; V: the table of variants."""
    pv = {n: controls["p_values"].get(n) for n in study.OPEN}
    H, out = holm(pv), {}
    for name in study.OPEN:
        inf, keys, direction = TESTS[name]
        h = H[name]
        if h["p"] is None:
            out[name] = {"verdict": "too few events", "answer_before_the_checks": None, "decided_by": [], "notes": [], **h}
            continue
        res, level, h4 = controls["results"][name], h["level"], len(inf) == 2
        null = study.H4_MARGIN if h4 else 1.0
        if h4:
            ways = [(w["est"], w["p_against_the_margin"]) for w in (res["by_use"], res["by_repository"])]
            answer = lambda xs: of_h4([(x["est"], _p(null, x)) for x in xs], level)
            main, shown = of_h4(ways, level), {w: {"est": res[w]["est"], "ci": res[w]["ci"]} for w in ("by_use", "by_repository")}
        else:
            answer = lambda xs: of_ratio(xs[0]["est"], _p(null, xs[0]), xs[0]["ci"], level, direction)
            main, shown = of_ratio(res["hr"], res["p"], res["ci"], level, direction), {"est": res["hr"], "ci": res["ci"]}
        rows = [need(influence, i, "influence.json") for i in inf]
        repos = sorted(set().union(*(r["without"] for r in rows)))
        full = [{"est": r["estimate"], "ci": r["ci"], "p": r["p"]} for r in rows]
        without = {}
        for rep in repos:
            xs = [r["without"].get(rep) or f for r, f in zip(rows, full)]
            without[rep] = "too few events" if any(x["ci"] is None for x in xs) else answer(xs)
        under = {s: answer([need(need(robust, k, "robust.json")["under"], s, f"robust.json, {k}") for k in keys]) for s in scenarios(name, documents_labelled)}
        wide = [controls["factor_on_hazard_ratios"]] if not h4 else [controls["factor_on_the_interval_of_H4_by_use"].get("path", 1.0), 1.0]
        two = [both_samples(V, k, null, w) for k, w in zip(keys, wide)]
        small = not h4 and main == "supported" and SIMILAR[0] < res["ci"][0] and res["ci"][1] < SIMILAR[1]
        out[name] = judge(main, without, under, [t for t, _ in two]) | h | {"result": shown, "difference_is_small": small, "under": {s: [need(robust, k, "")["under"][s] for k in keys] for s in under},
                                                                            "samples": [x for _, x in two if x] or "one sample only"}
    return out


def on_side(ci: list, null: float, side: int) -> str:
    return "replicated" if (ci[1] < null if side < 0 else ci[0] > null) else "the opposite" if (ci[0] > null if side < 0 else ci[1] < null) else "not replicated"


def findings(influence: dict, robust: dict, V: dict, controls_all: dict) -> dict:
    """The slice's findings: every number of a finding has to lie on its side with its whole interval."""
    out = {}
    join = lambda xs: "the opposite" if "the opposite" in xs else "not replicated" if "not replicated" in xs else "replicated"
    for name, parts in FINDINGS.items():
        rows = [influence.get(i) for i, *_ in parts]
        if any(r is None for r in rows):
            out[name] = {"verdict": "too few events", "notes": [], "decided_by": []}
            continue
        main = join([on_side(r["ci"], null, side) for r, (_, _, null, side) in zip(rows, parts)])
        repos = sorted(set().union(*(r["without"] for r in rows)))
        without = {}
        for rep in repos:
            xs = [(r["without"].get(rep) or r)["ci"] for r in rows]
            without[rep] = "too few events" if None in xs else join([on_side(c, null, side) for c, (_, _, null, side) in zip(xs, parts)])
        under = {"E1": join([on_side(need(need(robust, k, "robust.json")["under"], "E1", str(k))["ci"], null, side) for _, k, null, side in parts])}
        two = [both_samples(V, k, null, 1.0) for _, k, null, _ in parts]
        x = judge(main, without, under, [t for t, _ in two])
        if name.startswith("the share of breaking changes") and main == "replicated":
            n2 = need(controls_all, "N2 shuffled dates, " + ("path" if "path" in name else "command"), "controls.json")
            if not n2.get("real_slope_outside"):
                x |= {"verdict": "not replicated", "notes": x["notes"] + ["the slope lies inside the range that shuffled dates produce"]}
        out[name] = x | {"result": {i: {"est": r["estimate"], "ci": r["ci"]} for r, (i, *_) in zip(rows, parts)}, "samples": [x for _, x in two if x] or "one sample only"}
    return out


def elsewhere(what: str) -> tuple[str, str] | None:
    """A row of influence.json under its name in the other tables."""
    m = re.match(r"(RQ[234] .*), (path|command|version)$", what)
    return (m[1], m[2]) if m else None


def numbers(influence: dict, robust: dict) -> dict:
    """Numbers without a null value: they stand when no single repository, and not the label error, moves them out of their own 95% interval."""
    out = {}
    for what, r in influence.items():
        if r["null"] is not None or "raw reading" in what or not r["ci"]:
            continue
        lo, hi = r["ci"]
        why = [f"without one repository it reaches {x}" for x in (r["lowest"], r["highest"]) if not lo <= x <= hi]
        e = ((robust.get(elsewhere(what)) or {}).get("under") or {}).get("E1")
        if e and not lo <= e["est"] <= hi:
            why.append(f"under E1 it is {e['est']}")
        out[what] = {"verdict": "not established" if why else "stands", "est": r["estimate"], "ci": r["ci"], "notes": why, "label_error": "E1" if e else "not computed for this number"}
    return out


def table(base: Path, held: str = "") -> dict:
    load = lambda n: json.loads((base / f"{n}{held}.json").read_text())
    C, I = load("controls"), {x["what"]: x for x in load("influence")}
    R, V = {(r["result"], r["kind"]): r for r in load("robust")["results"]}, load("study_variants")
    lab = labels.with_documents()
    return {"documents_labelled": lab, "tests": tests(C["calibrated"], I, R, V, lab), "findings": findings(I, R, V, C), "numbers": numbers(I, R)}


def said(x: dict) -> str:
    """A verdict in words, for the text of the plan and the paper."""
    before = x.get("answer_before_the_checks")
    return x["verdict"] + (f" (before the checks: {before})" if x["verdict"] == "not established" and before else "") + (", a small difference" if x.get("difference_is_small") else "")


def numbers_in_words(T: dict) -> str:
    bad = {n: x for n, x in T["numbers"].items() if x["verdict"] != "stands"}
    return f"Of {len(T['numbers'])} numbers without a null value {len(T['numbers']) - len(bad)} stand." + (" Not established: " + "; ".join(f"{n} ({'; '.join(x['notes'])})" for n, x in bad.items()) + "." if bad else "")


def samples_in_words(a: dict, b: dict, name: str, null: float = 1.0) -> str:
    return {None: "that is no contradiction: the difference between them is not significant", "same side": "both lie on the same side but differ in size, so no pooled size would be given",
            "opposite": f"they contradict each other, and {name} would be not established"}[samples_apart(a, b, null)]


def page(T: dict) -> str:
    e = lambda x: f"{x['est']:.3g} ({x['ci'][0]:.3g} to {x['ci'][1]:.3g})"
    show = lambda r: "; ".join(f"{k.replace('_', ' ')} {e(x)}" for k, x in r.items()) if r and "est" not in r else e(r) if r else ""
    out = ["# Verdicts", "", "Generated by `python -m ntr.verdict`. The rules are in `PROTOCOL.md`, sections 3, 8.1 and 8.8.", "", "| Confirmatory test | Result | p | level | Verdict | Notes |", "|---|---|---|---|---|---|"]
    out += [f"| {n} | {show(x.get('result'))} | {'' if x['p'] is None else format(x['p'], '.4f')} | {'' if x['level'] is None else format(x['level'], '.4f')} | {said(x)} | {'; '.join(x['notes'])} |" for n, x in T["tests"].items()]
    out += ["", "| Finding of the slice | Result | Verdict | Notes |", "|---|---|---|---|"]
    out += [f"| {n} | {'; '.join(e(y) for y in (x.get('result') or {}).values())} | {said(x)} | {'; '.join(x['notes'])} |" for n, x in T["findings"].items()]
    out += ["", "| Number | Value | Verdict | Notes |", "|---|---|---|---|"]
    out += [f"| {n} | {e(x)} | {x['verdict']} | {'; '.join(x['notes'])} |" for n, x in T["numbers"].items()]
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> None:
    run = next(a for a in argv if not a.startswith("--"))
    held = "_held_out" if "--held-out" in argv else ""
    base = DATA_DIR / "stream" / run
    T = table(base, held)
    (base / f"verdicts{held}.json").write_text(json.dumps(T, indent=1))
    (base / f"verdicts{held}.md").write_text(page(T))
    print(page(T))


if __name__ == "__main__":
    main(sys.argv[1:])
