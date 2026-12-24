"""What the measured label error does to every main result (PROTOCOL.md, section 8.2).

    python -m ntr.robust RUN [--held-out]        writes robust.json beside study.json (controls.json has to exist)

The scenarios are described in `ntr.labelerror`. Each one is repeated with new random draws, and the repetitions are
combined with Rubin's rule: the variance of a result is the mean variance inside the repetitions plus (1 + 1/m) times the
variance between them. Hazard ratios are combined on the log scale. All intervals are the corrected ones: they are widened by the factors of the controls
before they are combined, exactly as in the main analysis.

A result is said to change
  direction      when it lands on the other side of its null value
  size           when it moves by more than 10% of itself
  significance   when its interval includes the null value (or margin) in one analysis and not in the other
The shares corrected with the labels are not in this table: they carry the label error in their own interval.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from . import controls, labelerror, labels
from .influence import side
from .paths import DATA_DIR, WORKERS
from .sensitivity import BRK, PANELS, SLOPE
from .study import GRACE, H4_MARGIN, headline, run, seen_before
from .validate import KEY, prop

REPETITIONS = {"E1": 20, "E2": 20, "E3a": 10, "E3b": 10, "E4a": 10, "E4b": 10, "E4c": 10, "E4d": 10, "E5": 10}
TTL, ALARM, CHECKS = "RQ4 recall, 30-day time-to-live", "RQ4 false-alarm rate, structural touch minus age limit of {} days", "RQ4 checks per use, structural trigger minus 7-day time-to-live"
# (name, null value or margin, combined on the log scale, kinds): the results of the figure and the others a verdict is given on
MAIN = [(n, 0.95 if n == TTL else null, log, kinds) for _, n, null, _, log, kinds in PANELS if "corrected with the labels" not in n] + [
    (SLOPE.format(BRK)[:-1] + ", inside repositories)", 0.0, False, "all"),
    *((SLOPE.format(f"within {d} days") if not w else SLOPE.format(f"within {d} days")[:-1] + w + ")", 0.0, False, "all") for d in GRACE[1:] for w in ("", ", inside repositories")),
    ("RQ2 gone stale per 100 claim-months, 2026, by repository", None, True, "all"), ("RQ3 share corrected in the breaking commit, by repository", None, False, "all"),
    ("RQ4 stale uses per 1,000", None, False, "all"), (TTL + ", by repository", 0.95, False, "all"), (CHECKS + ", by repository", H4_MARGIN, False, "all"),
    *((ALARM.format(d) + w, 0.0, False, "all") for d in (30, 90) for w in ("", ", by repository")),
]
AUDIT = labels.FOLDER / "audit-events" / "answers_events_audit.csv"


def one(job: tuple) -> dict:
    runs, skip, variant = job
    h = headline(run(runs, with_cox="main models", skip=skip, variant=variant))
    return {n: h.get(n) or {} for n, *_ in MAIN}


def factor_for(name: str, kind: str, C: dict) -> float:
    """The factor of the controls that belongs to a result (section 8.7)."""
    five = C["N5 the coin splits for the bootstrap"]
    if "hazard ratio" in name:
        return C["calibrated"]["factor_on_hazard_ratios"]
    if name.endswith("by repository"):
        return 1.0
    for start, number in (("RQ2 gone stale per 100", controls.RATE), ("RQ4 recall", controls.RECALL), ("RQ4 checks per use", controls.H4_DIFF)):
        if name.startswith(start):
            return controls.widening(five, number, kind)
    return 1.0


def widen(x: dict, factor: float, ratio: bool) -> dict:
    """The interval widened around its estimate; hazard ratios on the logarithmic scale."""
    if factor == 1 or not x.get("ci") or None in x["ci"]:
        return x
    f, g = (math.log, math.exp) if ratio else (float, float)
    return {"est": x["est"], "ci": [round(g(f(x["est"]) + factor * (f(c) - f(x["est"]))), 5) for c in x["ci"]]}


def combine(parts: list[dict], log: bool, null: float | None = None) -> dict | None:
    """Rubin's rule for one result; parts hold est and a 95% interval each. With a null value also its two-sided p-value."""
    parts = [p for p in parts if p and p.get("est") is not None and p.get("ci") and None not in p["ci"] and (not log or min(p["est"], *p["ci"]) > 0)]
    if len(parts) < 2:
        return None
    f, g = (math.log, math.exp) if log else (float, float)
    e = np.array([f(p["est"]) for p in parts])
    w = np.mean([((f(p["ci"][1]) - f(p["ci"][0])) / 3.92) ** 2 for p in parts])
    b, m = float(np.var(e, ddof=1)), len(parts)
    se = math.sqrt(w + (1 + 1 / m) * b)
    return {"est": round(g(e.mean()), 5), "ci": [round(g(e.mean() - 1.96 * se), 5), round(g(e.mean() + 1.96 * se), 5)], "repetitions": m, "share_of_variance_from_labels": round((1 + 1 / m) * b / (w + (1 + 1 / m) * b), 3) if w + b else None,
            "p": None if null is None else math.erfc(abs(e.mean() - f(null)) / se / math.sqrt(2)) if se else 0.0}


def changes(main: dict, new: dict, null: float | None, log: bool) -> list[str]:
    out = []
    if null is not None and (main["est"] - null) * (new["est"] - null) < 0:
        out.append("direction")
    if abs(new["est"] - main["est"]) > 0.1 * abs(main["est"]):
        out.append("size")
    if null is not None and side(main["ci"], null) != side(new["ci"], null):
        out.append("significance")
    return out


def by_quarter() -> dict:
    """Share of audited events that were not real, by the quarter of the change: is there a trend that could imitate the fall? Per kind of claim, since the
    fall is one of paths, and over all kinds."""
    kind = {k["item"]: k["ctype"] if k["ctype"] in ("path", "version") else "command" for k in map(json.loads, KEY.open())}
    c: dict = defaultdict(Counter)
    for r in csv.DictReader(AUDIT.open(newline="")):
        for k in ("all", kind[r["item"]]):
            c[(k, r["quarter"])]["real" if r["event"] == "real" else "not real"] += 1
    out: dict = defaultdict(dict)
    for (k, q), x in sorted(c.items()):
        out[k][q] = prop(x["not real"], sum(x.values()))
    return dict(out)


def needed(study: dict, quarters: dict) -> dict:
    """How wrong the "left stale" events of the first quarter would have to be for the share left stale to have been flat at the level of the last quarter."""
    out = {}
    for k in ("path", "command", "version"):
        q = study["breaking_changes"][f"agent/{k}"]["by_quarter"]
        left = {n: 1 - v["share_corrected_at_once"]["est"] for n, v in q.items() if v["share_corrected_at_once"].get("est") is not None and n[:4].isdigit() and "earlier" not in n}
        names = sorted(left)
        first, last = left[names[0]], left[names[-1]]
        odds = lambda s: s / (1 - s)
        out[k] = {"left_stale": {n: round(s, 4) for n, s in left.items()}, "wrong_events_needed_if_they_were_corrections": round(1 - last / first, 3), "wrong_events_needed_if_they_were_no_claims": round(1 - odds(last) / odds(first), 3),
                  "measured_upper_end": round(labelerror.measured()[k][2], 3), "measured_upper_end_in_the_first_quarter": (quarters.get(k, {}).get("2025Q4") or {}).get("wilson95", [None, None])[1]}
    return out


def main(argv: list[str]) -> None:
    runs = [a for a in argv if not a.startswith("--")]
    skip = seen_before() if "--held-out" in argv else None
    held = "_held_out" if skip else ""
    base = DATA_DIR / "stream" / runs[0]
    C = json.loads((base / f"controls{held}.json").read_text())
    jobs = [None] + [f"{s}/{i}" for s, m in REPETITIONS.items() for i in range(m)]
    got: dict = {}
    with ProcessPoolExecutor(WORKERS) as ex:
        for v, h in zip(jobs, ex.map(one, [(runs, skip, v) for v in jobs])):
            got[v] = h
            print(v or "main", "done", flush=True)
    res: dict = {"errors_used": {k: v for k, v in labelerror.measured().items()}, "scenarios": labelerror.SCENARIOS, "repetitions": REPETITIONS, "results": [], "summary": {}}
    for n, null, log, kinds in MAIN:
        for k, m in got[None][n].items():
            if kinds != "all" and k != kinds or not m.get("ci"):
                continue
            wide = lambda x: widen(x, factor_for(n, k, C), null == 1) if x else x
            m = wide(m)
            row = {"result": n, "kind": k, "null": null, "est": m["est"], "ci": m["ci"], "factor": round(factor_for(n, k, C), 3), "under": {}}
            for s, reps in REPETITIONS.items():
                c = combine([wide((got[f"{s}/{i}"][n]).get(k)) for i in range(reps)], log, null)
                if c:
                    row["under"][s] = c | {"changes": changes(m, c, null, log)}
            res["results"].append(row)
    for s in REPETITIONS:
        rows = [r for r in res["results"] if s in r["under"]]
        res["summary"][s] = {"results": len(rows)} | {what: [f"{r['kind']} | {r['result']}" for r in rows if what in r["under"][s]["changes"]] for what in ("direction", "size", "significance")}
    study = json.loads((base / f"study{held}.json").read_text())
    res["event_errors_by_quarter"] = by_quarter()
    res["needed_to_explain_the_fall"] = needed(study, res["event_errors_by_quarter"])
    (base / f"robust{held}.json").write_text(json.dumps(res, indent=1))
    for s, d in res["summary"].items():
        print(s, d["results"], "results:", {w: len(d[w]) for w in ("direction", "size", "significance")}, "direction:", d["direction"], "significance:", d["significance"])
    print(json.dumps(res["needed_to_explain_the_fall"]), json.dumps(res["event_errors_by_quarter"]))


if __name__ == "__main__":
    main(sys.argv[1:])
