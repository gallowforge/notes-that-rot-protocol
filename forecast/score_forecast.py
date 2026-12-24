"""score_forecast.py --run DIR [--held-out] --out FILE SHEET.csv SHEET.csv ...: forecasts against the results.

Written before a reader got the packet and before the counted run. The rules are in SCORING.md.
DIR holds `study.json` and `influence.json`, or with --held-out `study_held_out.json` and `influence_held_out.json`.
Refuses a packet that was changed, and sheets that are not exactly those in `forecast-sheets.sha256` (the seal).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKET, SEAL = HERE / "packet-forecast-v1", HERE / "forecast-sheets.sha256"
sys.path.insert(0, str(PACKET))
sys.dont_write_bytecode = True  # nothing is added to the packet folder
import check_answers  # noqa: E402

OPTIONS = check_answers.options((PACKET / "QUESTIONS.md").read_text())
KINDS = ("path", "command", "version")
FALL = ("Q08", "Q09", "Q10")


def limits(option: str) -> tuple[float, float]:
    """`20 to 40%` -> (20, 40), `under 0.2` -> (-inf, 0.2), `over 80%` -> (80, inf)"""
    x = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", option)]
    return (float("-inf"), x[0]) if option.startswith("under") else (x[0], float("inf")) if option.startswith("over") else (x[0], x[1])


def in_bins(q: str, est: float, ci) -> dict:
    """The option that holds the estimate; those that the 95% interval also reaches. A limit belongs to the option above it."""
    right = next(o for o in OPTIONS[q] if limits(o)[0] <= est < limits(o)[1])
    return {"right": right, "near": [o for o in OPTIONS[q] if o != right and limits(o)[0] < ci[1] and ci[0] < limits(o)[1]], "est": est, "ci": list(ci)}


def side(item: dict, low: float, high: float, below: str, above: str, unclear: str) -> dict:
    """A direction counts when the interval lies beyond the limit and no single repository can change the conclusion."""
    lo, hi = item["ci"]
    word = above if lo > high else below if hi < low else unclear
    if item["conclusion"].startswith("turns on one repository"):
        word = unclear
    return {"right": word, "near": [], "est": item["estimate"], "ci": item["ci"], "conclusion": item["conclusion"]}


def first(items: dict[str, dict]) -> dict:
    """The kind on top, if its interval lies above both others, also with each kind's strongest repository left out."""
    def top(get):
        k = max(KINDS, key=lambda k: get(k)[0])
        return k if all(get(k)[1] > get(o)[2] for o in KINDS if o != k) else None
    a = top(lambda k: (items[k]["estimate"], *items[k]["ci"]))
    b = top(lambda k: (items[k]["strongest"]["without_it"], *items[k]["strongest"]["ci_without_it"]))
    return {"right": a if a and a == b else "no clear order", "near": [], "values": {k: [items[k]["estimate"], items[k]["ci"]] for k in KINDS}}


def truth(study: dict, influence: list[dict]) -> dict[str, dict]:
    I = {x["what"]: x for x in influence}
    pct = lambda x: 100 * x
    share = lambda q, x: in_bins(q, pct(x["est"]), [pct(c) for c in x["ci"]])
    item = lambda q, name, f=1.0: in_bins(q, f * I[name]["estimate"], [f * c for c in I[name]["ci"]])
    rate, fixed = "RQ2 gone stale per 100 claim-months, 2026, ", "RQ3 share corrected in the breaking commit, "
    quarters = study["breaking_changes"]["agent/path"]["by_quarter"]
    age = study["replay"]["commits/agent/path"]["policies"]["age>90d"]["false_alarm_rate"]
    # the slope is that of the share LEFT stale: below zero means that the share corrected at once rises
    return {
        "Q01": item("Q01", rate + "path"), "Q02": item("Q02", rate + "version"), "Q03": first({k: I[rate + k] for k in KINDS}),
        "Q04": side(I["RQ2 hazard ratio, first 30 days against days 31 to 180, path"], 1, 1, "lower", "higher", "no clear difference"),
        "Q05": side(I["H2d hazard ratio, comparison documents against instruction files, path"], 1, 1, "instruction files", "README and CONTRIBUTING", "no clear difference"),
        "Q06": item("Q06", fixed + "path", 100), "Q07": first({k: I[fixed + k] for k in KINDS}),
        "Q08": side(I["RQ3 slope of the share left stale, points per quarter, path"], 0, 0, "rises", "falls", "no clear change"),
        "Q09": share("Q09", quarters["2025Q4"]["share_corrected_at_once"]), "Q10": share("Q10", quarters["2026Q4"]["share_corrected_at_once"]),
        "Q11": item("Q11", "RQ3 share of stale claims repaired, path", 100),
        "Q12": side(I["H3b hazard ratio of repair, version against path"], 1, 1, "slower", "faster", "no clear difference"),
        "Q13": item("Q13", "RQ4 recall, 30-day time-to-live, path", 100), "Q14": item("Q14", "RQ4 recall, 30-day time-to-live, by repository, path", 100),
        "Q15": share("Q15", age),
        "Q16": side(I["H4 checks per use, structural trigger minus 7-day time-to-live, by repository, path"], -0.02, 0.02, "after 7 days", "after a change", "no clear difference"),
        "Q17": side(I["RQ3 slope of the share left stale, points per quarter, 60 days allowed, path, inside repositories"], 0, 0, "falls", "rises", "no clear change"),
    }


def mark(answer: str, t: dict) -> str:
    return "cannot say" if answer == "cannot say" else "right" if answer == t["right"] else "near" if answer in t["near"] else "wrong"


def middle(q: str) -> str:
    """What somebody without any knowledge writes: the middle of a scale, or `no clear ...`."""
    return next((o for o in OPTIONS[q] if o.startswith("no clear")), OPTIONS[q][len(OPTIONS[q]) // 2])


def case(right: list[int], n: int, blind: float) -> str:
    if right and all(r >= 0.8 * n for r in right):
        return "A: a careful reader knew nearly all of it"
    if right and all(r <= blind for r in right):
        return "C: a careful reader did no better than guessing"
    return "B: part of it was known"


def score(real: dict[str, dict], sheets: dict[str, list[dict]]) -> dict:
    marks = {name: {r["question"]: mark(r["answer"], real[r["question"]]) for r in rows} for name, rows in sheets.items()}
    count = lambda m: {k: sum(v == k for v in m.values()) for k in ("right", "near", "wrong", "cannot say")}
    chance = sum(1 / len(o) for o in OPTIONS.values())
    blank = {q: mark(middle(q), real[q]) for q in OPTIONS}
    questions = {}
    for q in OPTIONS:
        k, n = sum(m[q] == "right" for m in marks.values()), len(marks)
        questions[q] = real[q] | {"marks": {name: m[q] for name, m in marks.items()},
                                  "say": "foreseen by every reader: measured here, not discovered" if n and k == n else f"foreseen by {k} of {n} readers" if k else f"not foreseen by any of {n} readers"}
    fall = {name: m["Q08"] == "right" and all(m[q] in ("right", "near") for q in FALL[1:]) for name, m in marks.items()}
    return {"readers": {name: count(m) for name, m in marks.items()}, "questions": questions, "guessing": round(chance, 1), "always the middle option": count(blank),
            "case": case([count(m)["right"] for m in marks.values()], len(OPTIONS), max(chance, count(blank)["right"])),
            "the change over the five quarters": {"foreseen by": [n for n, y in fall.items() if y], "may be called unexpected": bool(fall) and not any(fall.values())}}


def _read(p: Path) -> list[dict]:
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def refuse(sheets: list[Path], seal: Path = SEAL, packet: Path = PACKET) -> list[str]:
    bad = [f"the packet was changed: {n}" for d, n in (x.split("  ", 1) for x in (packet / "SHA256SUMS").read_text().splitlines()) if _sha(packet / n) != d]
    sealed = {x.split()[0] for x in seal.read_text().splitlines() if x.strip()} if seal.exists() else set()
    if sealed != {_sha(s) for s in sheets} or not sheets:
        bad.append(f"{len(sealed)} sheets are sealed, {len(sheets)} given: exactly the sealed ones are scored")
    return bad + [f"{s.name}: {x}" for s in sheets for x in check_answers.faults(_read(s), OPTIONS)]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--held-out", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("sheets", type=Path, nargs="+")
    a = p.parse_args()
    if bad := refuse(a.sheets):
        print("\n".join(bad))
        return 1
    end = "_held_out.json" if a.held_out else ".json"
    load = lambda n: json.loads((a.run / (n + end)).read_text())
    res = {"compared with": "the held-out set" if a.held_out else "data already seen (rehearsal, no result of the study)"} | score(truth(load("study"), load("influence")), {s.stem: _read(s) for s in a.sheets})
    a.out.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: v for k, v in res.items() if k != "questions"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
