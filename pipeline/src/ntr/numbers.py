"""Fills every measured number into the written documents, so that none is typed by hand.

    python -m ntr.numbers --collect     copies the result files (aggregates only) from data/stream to results/seen/
    python -m ntr.numbers --write       builds the documents from pipeline/text/*.md and results/seen/
    python -m ntr.numbers --check       fails if a document differs from what the build gives; lists the digits typed by hand

A document's source is an ordinary Markdown file in which a measured number stands as {{ expression }}. The expression is
evaluated with the names defined in `names()`: S and P are the results on the slice and on the pilot sample. Numbers are
rounded once, from the five decimals of the result files.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from decimal import ROUND_HALF_UP, Decimal

import numpy as np

from . import verdict
from .labels import loose_from_the_start
from .paths import DATA_DIR, ROOT
from .validate import prop

SEEN, TEXT = ROOT / "results" / "seen", ROOT / "pipeline" / "text"
FILES = {
    **{f"{a}/{n}": f"{run}/{n}" for a, run in (("slice", "calib"), ("pilot", "fresh215")) for n in ("study.json", "controls.json", "influence.json", "period.json")},
    "slice/calibration.json": "calib/calibration.json", "slice/sensitivity.json": "calib/sensitivity.json", "slice/robust.json": "calib/robust.json", "slice/verdicts.json": "calib/verdicts.json", "slice/verdicts.md": "calib/verdicts.md", "both/controls.json": "calib/controls_with_pilot.json",
    "power.json": "power.json", "power_table.md": "power_table.md", "power_h4.json": "power_h4.json",
}
TOKEN = re.compile(r"\{\{(.+?)\}\}", re.S)
FIVE = ("2025Q4", "2026Q1", "2026Q2", "2026Q3", "2026Q4")
MAIN, INSIDE = "adjusted_for_claim_age", "adjusted_for_claim_age, inside repositories"


def v(x: float, d: int = 2, scale: float = 1, sign: bool = False) -> str:
    """One rounding, half away from zero, thousands separated."""
    q = (Decimal(str(x)) * Decimal(str(scale))).quantize(Decimal(1).scaleb(-d), ROUND_HALF_UP)
    if q == 0:
        q = abs(q)
    return f"{q:+,}" if sign else f"{q:,}"


def ci(x, d: int = 2, scale: float = 1, sign: bool = False) -> str:
    lo, hi = x["ci"] if isinstance(x, dict) else x
    return f"{v(lo, d, scale, sign)} to {v(hi, d, scale, sign)}"


def est(x: dict, d: int = 2, scale: float = 1, sign: bool = False) -> str:
    """0.29 (0.23 to 0.36)"""
    e = next(x[k] for k in ("est", "hr", "points_per_quarter", "difference") if k in x)
    return f"{v(e, d, scale, sign)} ({ci(x, d, scale, sign)})"


class Run:
    """The results of one set of repositories, by short names."""

    def __init__(self, where) -> None:
        load = lambda n: json.loads((where / n).read_text())
        self.where = where
        self.study, self.period = load("study.json"), next(iter([load("period.json")]))
        self.controls, self.influence = load("controls.json"), {x["what"]: x for x in load("influence.json")}

    def claims(self, k, g="agent") -> int:
        return self.study["decay"][f"{g}/{k}"]["claims"]

    def stale(self, k, g="agent") -> int:
        return int(self.study["decay"][f"{g}/{k}"]["stale_per_100_claim_months"]["num"])

    def false(self, k) -> dict:
        return self.study["head"][f"agent/{k}"]["flagged_false_of_checkable"]

    def real_false(self, k) -> dict:
        """RQ1 corrected with the labels"""
        return self.study["cross_section_corrected"][k]

    def usable(self, k) -> str:
        """The rule of section 8.2: an interval whose ends differ by more than a factor of three carries no statement."""
        lo, hi = self.real_false(k)["ci"]
        return "yes" if hi <= 3 * lo else "no, too wide"

    def rate(self, k, by="claim") -> dict:
        return self.study["period"][f"agent/{k}"]["standardised_2026" + ("" if by == "claim" else "_repository_weighted")]

    def qrate(self, k, q) -> dict:
        return self.study["period"][f"agent/{k}"]["by_quarter"][q]["stale_per_100_claim_months"]

    def hr(self, model, var) -> dict:
        m = self.study["models"][model]
        return m["hazard_ratio"][var] if m.get("fitted") else {}

    def corrected(self, k, q) -> dict:
        return self.study["breaking_changes"][f"agent/{k}"]["by_quarter"][q]["share_corrected_at_once"]

    def left(self, k, q) -> float:
        return 1 - self.corrected(k, q)["est"]

    def repaired(self, k) -> dict:
        return self.study["repair"][f"agent/{k}"]["repaired"]

    def slope(self, k, how=MAIN, grace="in the breaking commit") -> dict:
        return self.study["breaking_changes"][f"agent/{k}"]["trend_of_share_left_stale"][f"not corrected {'' if grace.startswith('in') else 'within '}{grace}"][how]

    def table(self, k) -> dict:
        return self.study["replay"][f"commits/agent/{k}"]

    def pol(self, k, policy, metric, by="use") -> dict:
        return self.table(k)["policies"][policy][metric + ("" if by == "use" else "_repository_weighted")]

    def two(self, k, policy, metric, d=2) -> str:
        """by use / by repository"""
        return " / ".join(v(self.pol(k, policy, metric, by)["est"], d) for by in ("use", "repository"))

    def h4(self, k, by="use") -> dict:
        return self.table(k)["tests"]["H4 checks per use, structural trigger minus 7-day time-to-live"][f"by_{by}"]

    def corrected_test(self, name) -> dict:
        """a confirmatory test with its errors corrected by the factors of the controls"""
        r = self.controls["calibrated"]["results"]
        return next(x for n, x in r.items() if n.startswith(name))

    def factor(self, n) -> float:
        return next(x for a, x in self.controls.items() if a.startswith(n))["factor_on_standard_errors_for_5_percent"]

    def splits(self, n) -> float:
        return next(x for a, x in self.controls.items() if a.startswith(n))["share_with_p_below_0.05"]

    def n5(self, what, k="path", key="share_with_p_below_0.05"):
        five = next(x for a, x in self.controls.items() if a.startswith("N5"))
        return next(x for a, x in five.items() if a.startswith(what) and a.endswith(", " + k)).get(key)

    def n2(self, k) -> dict:
        return self.controls[f"N2 shuffled dates, {k}"]

    def cell(self, k, name) -> dict:
        return next(x for a, x in self.period.items() if a.endswith(f"agent/{k}"))[name]

    def without(self, what) -> dict:
        return self.influence[what]

    def turns(self, what, d=2, sign=False) -> str:
        """Who changes the conclusion of a headline, and to what: `a/b` 0.65 (0.42 to 1.004)"""
        x = self.influence[what]["changes_the_conclusion"]
        if not x:
            raise ValueError(f"no single repository changes: {what}")
        return "; ".join(f"`{n}` {est({'est': e, 'ci': c}, d, 1, sign)}" for n, (e, c) in x.items())

    def turns_if_any(self, what, d=2, sign=False) -> str:
        return self.turns(what, d, sign) if self.influence[what]["changes_the_conclusion"] else "none"

    def grace(self, k, days) -> str:
        """One row of the grace-period table: shares not corrected in time by quarter, and the slope inside repositories."""
        t = self.study["breaking_changes"][f"agent/{k}"]["trend_of_share_left_stale"]["not corrected in the breaking commit" if not days else f"not corrected within {days} days"]
        return " | ".join(v(t["share_left_stale"][q]["crude"], 0, 100) for q in FIVE) + f" | {est(t[MAIN], 0 if abs(t[MAIN]['points_per_quarter']) >= 10 else 1, 1, True)} | {est(t[INSIDE], 1, 1, True)}"

    def holds(self, what, how="") -> str:
        """Nothing in the text; fails when the conclusion is not the one the sentence states."""
        c = self.influence[what]["conclusion"]
        if not c.startswith(how):
            raise ValueError(f"{what}: {c}, the text says {how}")
        return ""


KIND = {"path": "paths", "command": "commands", "version": "versions"}


def of(p: dict, d: int = 0) -> str:
    """27 of 80, 34% (24 to 45)"""
    return f"{p['k']} of {p['n']}, {v(p['share'], d, 100)}% ({ci(p['wilson95'], d, 100)})"


class Errors:
    """What the label error does to the main results (`ntr.robust`)."""

    def __init__(self, d: dict) -> None:
        self.d, self.rows = d, d["results"]

    def n(self) -> int:
        return len(self.rows)

    def count(self, scenario: str, what: str) -> int:
        return len(self.d["summary"][scenario][what])

    def table(self) -> str:
        """One row per scenario: how many results change direction, significance, size."""
        return "\n".join(f"| {s} {self.d['scenarios'][s]} | {self.count(s, 'direction')} | {self.count(s, 'significance')} | {self.count(s, 'size')} |" for s in self.d["summary"])

    def hit(self) -> str:
        """Table rows: every result that changes its direction or its significance under some scenario."""
        out = []
        for r in self.rows:
            bad = {s: x for s, x in r["under"].items() if {"direction", "significance"} & set(x["changes"])}
            if bad:
                sg, d = r["null"] == 0 or "minus" in r["result"], 3 if "minus" in r["result"] else 2
                out.append(f"| {r['result']} | {KIND[r['kind']]} | {est(r, d, 1, sg)} | " + "; ".join(f"{s}: {est(x, d, 1, sg)}" for s, x in bad.items()) + " |")
        return "\n".join(out)

    def get(self, start: str, kind: str, scenario: str | None = None) -> dict:
        r = next(r for r in self.rows if r["result"].startswith(start) and r["kind"] == kind)
        return r["under"][scenario] if scenario else r

    def wider(self, start: str, kind: str, scenario: str = "E1") -> float:
        """How many times wider the interval is with the label error in it (hazard ratios: on the logarithmic scale)."""
        r = self.get(start, kind)
        f = np.log if r["null"] == 1 else np.asarray
        return float(np.diff(f(r["under"][scenario]["ci"]))[0] / np.diff(f(r["ci"]))[0])


def label_counts(labels: dict, settled: dict, errors: dict) -> dict:
    """Small counts for the text, from the scored labels."""
    kinds, no = ("path", "command", "version"), ("not_a_claim", "not_about_this_repository")

    def nonclaims(what: str) -> dict:
        if what == "events":
            ev = [labels["audited"]["events"][k] for k in kinds]
            return prop(sum(e["why_not"].get(w, 0) for e in ev for w in no), sum(sum(e["labels"].values()) for e in ev))
        c = [labels["resolved"]["claims"][f"{k}/{what}"]["labels"] for k in kinds]
        return prop(sum(x.get("not_claim", 0) for x in c), sum(sum(x.values()) for x in c))

    def wrong_events() -> dict:
        ev = [labels["audited"]["events"][k]["real"] for k in kinds]
        return prop(sum(e["n"] - e["k"] for e in ev), sum(e["n"] for e in ev))

    def eq(q: str, kind: str = "path") -> str:
        """labelled events of a quarter that were not real; one kind of claim, or "all" """
        return "{k} of {n}".format(**errors["event_errors_by_quarter"][kind][q])

    def ml(kind: str, q: str) -> str:
        """share left stale among the breaking changes that the settling program confirms, in %"""
        ok = lambda c: (x := settled["breaking_changes"][f"{c}/{kind} {q}"])["settled"]["k"] - x["contradicted_of_settled"]["k"]
        return v(ok("left stale") / (ok("left stale") + ok("corrected")), 0, 100)

    return {"nonclaims": nonclaims, "wrong_events": wrong_events, "eq": eq, "ml": ml}


def planted_slope(planted: dict, plan: str, model: str) -> dict:
    """Path claims: mean slope of the share left stale over the synthetic data sets of a plan, with its standard error."""
    x = np.array([s["trend"]["path"]["not corrected in the breaking commit"][model]["points_per_quarter"] for s in planted["data_sets"] if s["plan"] == plan])
    return {"mean": float(x.mean()), "se": float(x.std(ddof=1) / np.sqrt(len(x)))}


def differing(sens: dict) -> str:
    """Table rows: every headline result that reads differently under some choice, with the choices by name."""
    kinds = {"path": "paths", "command": "commands", "version": "versions"}
    rows = []
    for r in sens["results"]:
        if not r["robust"]:
            names_ = [re.match(r"S\d+[a-d]?", x["choice"]).group() if re.match(r"S\d", x["choice"]) else x["choice"] for x in r["differs_under"]]
            rows.append(f"| {r['result']} | {kinds.get(r['kind'], r['kind'])} | {', '.join(names_)} |")
    return "\n".join(rows)


def new_texts(S: Run, P: Run) -> dict:
    """Pieces that second version of the plan needs: verdicts, single labels, the README and CONTRIBUTING packet, the forecast."""
    val, T = ROOT / "validation", json.loads((SEEN / "slice" / "verdicts.json").read_text())
    match = json.loads((val / "packet-v1-still-match.json").read_text())

    def verdict_rows() -> str:
        return "\n".join(f"| {n} | {verdict.said(x)} | {'; '.join(x['notes'])} |" for part in ("tests", "findings") for n, x in T[part].items())

    def slice_note() -> str:
        return verdict.numbers_in_words(T)

    def one_label() -> str:
        """The largest move among the numbers that no single label decides; fails when the sentence around it would be wrong."""
        rows = [(q, k, x["moves"] or 0.0) for q, t in S.study["one_label_out"].items() for k, x in t.items()]
        hang = {(q, k) for q, k, m in rows if m > 0.1}
        if hang != {("share false at the latest commit", "path"), ("share false when written", "path")}:
            raise ValueError(f"other numbers hang on one label: {hang}")
        q, k, m = max((r for r in rows if r[2] <= 0.1), key=lambda r: r[2])
        return f"the largest move among them is {v(m, 0, 100)}%"

    def h2d_samples() -> str:
        a, b = S.corrected_test("H2d"), P.corrected_test("H2d")
        return verdict.samples_in_words({"est": a["hr"], "ci": a["ci"]}, {"est": b["hr"], "ci": b["ci"]}, "H2d")

    d = val / "packet-docs-v1"
    doc = json.loads((d / "SAMPLE.json").read_text()) if d.exists() else {}
    done = {n: (val / f"docs-{n}").exists() for n in ("pass-A", "pass-B", "resolved")}
    if done["pass-B"]:
        cmp = json.loads((val / "docs-pass-B" / "compared_with_docs-pass-A.json").read_text())
        n, k = cmp["agreement"]["events"]["full_answer"]["n"], len(cmp["disagreements"]["events"])
        both = f"Both passes are done and gave the same answer for {n - k} of {n} items. "
        resolved = (val / "docs-resolved" / "answers_events_resolved.csv").read_text().splitlines() if done["resolved"] else []
        agent = json.loads((val / "packet-v1-results.json").read_text())["audited"]["events"]["path"]["labels"]
        real = sum(line.split(",")[2] == "real" for line in resolved)
        rest = "The numbers in this plan were computed without these labels, the answer for H2d in section 8.8 included; the full run uses them."
    status = both + f"A third reader, who did not know which pass gave which answer, decided the other {k}; {real} of the {n} events are real, against {agent.get("real", 0)} of {sum(agent.values())} path events of instruction files. So the checker errs more often in instruction files, and the full run corrects each group with its own share. " + rest if done["resolved"] else both + f"The other {k} go to a third reader, who is not told which pass gave which answer. " + rest if done["pass-B"] else "The first pass is done and locked; the second and the resolution follow before the run." if done["pass-A"] else "Both passes follow before the run."
    return {"verdict_rows": verdict_rows, "slice_note": slice_note, "one_label": one_label, "h2d_samples": h2d_samples, "strict": {"all": len(match), "weak": sum(loose_from_the_start(x) for x in match.values())},
            "docs": {"items": doc.get("events"), "repositories": doc.get("repositories"), "status": status}, "forecast": {"questions": len(re.findall(r"^\| `Q\d+` \|", (ROOT / "forecast" / "packet-forecast-v1" / "QUESTIONS.md").read_text(), re.M))}}


def names() -> dict:
    load = lambda n: json.loads((SEEN / n).read_text())
    S, P = Run(SEEN / "slice"), Run(SEEN / "pilot")
    B = Run.__new__(Run)
    B.controls = load("both/controls.json")
    power, sens = load("power.json"), load("slice/sensitivity.json")
    t = ROOT / "validation" / "planted-truth" / "results.json"
    planted = json.loads(t.read_text()) if t.exists() else {}
    s16 = next(x for n, x in sens["table"].items() if n.startswith("S16"))["RQ2 gone stale per 100 claim-months, 2026"]
    val = ROOT / "validation"
    labels, settled = json.loads((val / "packet-v1-results.json").read_text()), json.loads((val / "settled" / "results.json").read_text())
    two = json.loads((val / "pass-B" / "compared_with_pass-A.json").read_text())
    return {**new_texts(S, P), **label_counts(labels, settled, load("slice/robust.json")), "L": labels, "M": settled, "apart": verdict.samples_apart, "two": two, "E": Errors(load("slice/robust.json")), "of": of, "v": v, "ci": ci, "est": est, "S": S, "P": P, "B": B, "INSIDE": INSIDE, "MAIN": MAIN, "power": power, "power_table": (SEEN / "power_table.md").read_text().strip(),
            "power_h4": load("power_h4.json"), "cal": load("slice/calibration.json"), "sens": sens, "planted": planted, "fa": json.loads((val / "planted-truth" / "false_alarms.json").read_text()), "pslope": lambda plan, model: planted_slope(planted, plan, model), "rule": {x[0]: x for x in planted.get("rules", [])}, "s16": s16, "differing": lambda: differing(sens), "robust": sum(1 for r in sens["results"] if r["robust"]), "max": max, "min": min, "abs": abs, "exp": np.exp, "log": np.log, "sum": sum, "all": all, "len": len, "round": round, "next": next}


def build(source: str, ns: dict) -> str:
    def one(m: re.Match) -> str:
        try:
            x = eval(m.group(1).strip(), {"__builtins__": {}} | ns)  # the sources are this project's own files
        except Exception as e:
            raise SystemExit(f"cannot fill {{{{{m.group(1)}}}}}: {type(e).__name__}: {e}") from e
        return x if isinstance(x, str) else f"{x:,}" if isinstance(x, int) else str(x)

    return TOKEN.sub(one, source)


def documents() -> dict:
    """source file -> the document it makes"""
    place = {"PLANTED-TRUTH.md": ROOT / "validation" / "planted-truth" / "README.md"}
    return {f: place.get(f.name, ROOT / f.name) for f in sorted(TEXT.glob("*.md"))}


def collect() -> None:
    for name, src in FILES.items():
        f, dest = DATA_DIR / "stream" / src, SEEN / name
        if f.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            if f.suffix == ".json":
                dest.write_text(json.dumps(json.loads(f.read_text()), separators=(",", ":"), ensure_ascii=False) + "\n")
            else:
                shutil.copyfile(f, dest)
        else:
            print("missing:", f)


def typed(source: str) -> list[str]:
    """Lines whose decimals or percentages are typed by hand: published figures, limits and definitions belong there, results do not."""
    return [f"{i}: {ln.strip()[:150]}" for i, ln in enumerate(TOKEN.sub("", source).split("\n"), 1) if re.search(r"\d\.\d|\d%|\d,\d{3}", ln)]


def main(argv: list[str]) -> None:
    if "--collect" in argv:
        collect()
    ns, bad = names(), 0
    for src, dest in documents().items():
        text = src.read_text()
        try:
            out = build(text, ns)
        except SystemExit as e:  # name it, make the others, and fail at the end
            print(f"NOT MADE {dest.name}: {e}")
            bad += 1
            continue
        n = len(TOKEN.findall(text))
        if "--write" in argv:
            dest.write_text(out)
            print(f"written {dest.name}: {n} numbers filled in")
        elif "--check" in argv:
            same = dest.exists() and dest.read_text() == out
            bad += not same
            print(f"{'same' if same else 'DIFFERENT'} {dest.name}: {n} numbers from the results")
        if "--typed" in argv:
            print("\n".join(typed(text)))
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
