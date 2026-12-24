"""How often does the family of confirmatory tests report something where nothing was planted?

    cd pipeline && .venv/bin/python ../validation/planted-truth/false_alarms.py check | run NEW_SETS

The trial of `ntr.planted_report` has 18 data sets without any effect, too few to tell a rate of 5% from one of 10%. The
generator draws the fate of every claim before any git history is written. So the three tests that such a data set can
wrongly reject (H2d, H3a, H3b) can be computed from the planted truth, with the study's own functions (`study.models`) and
Holm's procedure (`verdict.holm`), for thousands of new data sets. H4 is not a true null in these data and counts as
rejected, as it is in the trial; that leaves the other three the loosest thresholds they can have.

check: the 18 recorded data sets again, to compare these p-values with those the whole pipeline gave.
run:   NEW_SETS data sets that were never drawn before. Limit, fixed before the first of them was drawn: at most 10% of the
       data sets with a significant test, the limit of rule R3. Counted twice: over all sets, and over
       those in which all three tests could be fitted. Writes validation/planted-truth/false_alarms.json.
"""

import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from ntr import study
from ntr.planted_report import code_version
from ntr.planted import CLOSE, DAY, PLANS, Synthetic
from ntr.stats import wilson
from ntr.verdict import holm

HERE = Path(__file__).resolve().parent
NAMES = study.OPEN[:3]
RECORDED = dict(zip(NAMES, ("README against note", "repair, command against path", "repair, version against path")))


def tests(plan: str, seed: str, run: str, repos: int = 100) -> dict:
    """The three p-values, from the claims as they were drawn."""
    L, C, covars, extra, repairs, broke, fresh = [], [], [], [], [], [], {}
    for i in range(repos):
        s = Synthetic(PLANS[plan], f"{seed}/{i}", "x")
        fresh[i] = int(s.source == "fresh")
        stars = random.Random(f"planted/{run}-{i:04d}").choice([3, 80, 900, 20000])
        for c in s.claims:
            if c["event"] == "never written" or (s.shallow and c["born"] == s.start):  # section 4.3: not followed from its first commit
                continue
            g, k, born = study.GROUPS.index(c["group"]), study.KINDS.index(c["kind"]), int(c["born"])
            end = int(c["event_t"]) if c["event_t"] else int(CLOSE)
            ftype = study.file_type(s.second_name if s.renamed and c["born"] >= s.renamed else s.first_name) if g == 0 else study.FILE_TYPES[-1]
            age = max(0.0, (born - int(s.start)) / DAY)
            L.append((i, g, k, (end - born) / DAY, {"became_false": 1, "corrected": 2, "removed_true": 2}.get(c["event"], 0), 0, stars))
            C.append((born, end, 0, 0, (int(CLOSE) - born) / DAY, 0.0, np.inf)); covars.append((ftype, age)); extra.append((True, ""))
            if c["event"] == "became_false":
                stop = int(c["repair_t"]) if c["repair_t"] else int(s.ends) if s.ends and g == 0 else int(CLOSE)
                repairs.append((i, c["group"], c["kind"], (stop - end) / DAY, int(c["repair"] != "still_false"), c["repair"], False, False, ftype, stars, age)); broke.append(end)
    M = study.models(np.array(L, dtype=float), np.array(C, dtype=float), covars, extra, repairs, broke, fresh, only={"group/path", "repair_kinds"})
    out = {}
    for n in NAMES:
        model, term = study.RATIOS[n]
        out[n] = M[model]["hazard_ratio"][term]["p"] if M[model].get("fitted") else None
    return out


def one(k: int) -> dict:
    return tests("nothing", f"new-family-{k}", f"new-family-{k}")


def old(job: tuple) -> tuple:
    return job, tests(job[0], job[1], f"planted-{job[0].replace(' ', '-')}-{job[1]}")


def rejected(p: dict) -> list[str]:
    return [n for n, x in holm(p | {study.OPEN[3]: 1e-12}).items() if x["significant"] and n in NAMES]


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex:
        if sys.argv[1] == "check":
            S = {(s["plan"], s["seed"]): dict(map(tuple, s["p"])) for s in json.loads((HERE / "results.json").read_text())["data_sets"] if s["plan"] == "nothing"}
            worst = 0.0
            for (plan, seed), p in ex.map(old, S):
                rec = S[(plan, seed)]
                d = {n: abs(p[n] - rec[RECORDED[n]]) for n in NAMES if p[n] is not None and RECORDED[n] in rec}
                worst = max(worst, *d.values())
                print(seed, *(f"{p[n]}/{rec.get(RECORDED[n])}" for n in NAMES), rejected(p))
            print("largest difference from the pipeline's p-value:", worst)
        else:
            R = list(ex.map(one, range(int(sys.argv[2])), chunksize=10))
            hit = [bool(rejected(p)) for p in R]
            res = {"code": code_version(), "new_data_sets": len(R), "limit": 0.10, "with_a_significant_test": sum(hit), "share": round(sum(hit) / len(hit), 4), "wilson95": [round(x, 4) for x in wilson(sum(hit), len(hit))],
                   "by_test": {n: {"fitted": sum(p[n] is not None for p in R), "p_below_0.05": sum((p[n] or 1) < 0.05 for p in R), "significant_after_holm": sum(n in rejected(p) for p in R)} for n in NAMES}}
            full = [h for p, h in zip(R, hit) if all(p[n] is not None for n in NAMES)]  # the repair tests need a minimum of events; without them fewer tests can err
            res["only_sets_with_all_three_tests"] = {"data_sets": len(full), "with_a_significant_test": sum(full), "share": round(sum(full) / len(full), 4), "wilson95": [round(x, 4) for x in wilson(sum(full), len(full))]}
            res["kept"] = max(res["share"], res["only_sets_with_all_three_tests"]["share"]) <= res["limit"]
            (HERE / "false_alarms.json").write_text(json.dumps(res, indent=1) + "\n")
            print(json.dumps(res, indent=1))
