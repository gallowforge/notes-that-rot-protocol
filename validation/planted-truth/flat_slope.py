"""Where does the slope of +0.98 points per quarter come from, in synthetic data with a constant share left stale?

    cd pipeline && .venv/bin/python ../validation/planted-truth/flat_slope.py [NEW_SETS]

The generator draws the fate of every claim before any git history is written. So the slope can be computed from the planted
truth alone, without the pipeline, (1) for the 18 data sets of the recorded trial, to compare with the pipeline's slopes, and
(2) for thousands of new data sets, to see whether the generator and the slope model give a slope by themselves.
Reads validation/planted-truth/results.json. Changes nothing.
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from ntr import rates
from ntr.planted import DAY, PLANS, Synthetic

HERE = Path(__file__).resolve().parent
MODELS = ("crude", "adjusted_for_claim_age", "adjusted_for_claim_age, inside repositories")
QS = ("2025Q4", "2026Q1", "2026Q2", "2026Q3", "2026Q4")


def one(job):
    plan, seed = job
    left, when, age, repo = [], [], [], []
    for i in range(100):
        s = Synthetic(PLANS[plan], f"{seed}/{i}", "x")
        for c in s.claims:
            # section 4.3: in a clone cut by date the claims already there at its first commit are left out
            if c["group"] == "agent" and c["kind"] == "path" and c["event"] in ("corrected", "became_false") and not (s.shallow and c["born"] == s.start):
                left.append(c["event"] == "became_false"); when.append(int(c["event_t"])); age.append((int(c["event_t"]) - int(c["born"])) / DAY); repo.append(i)
    t = rates.share_trend(*(np.array(x) for x in (left, when, age, repo)))
    q = {k: (v["breaking_changes"], v["crude"]) for k, v in t["share_left_stale"].items()}
    return seed, [t[m]["points_per_quarter"] for m in MODELS], [t[m]["ci"][0] <= 0 <= t[m]["ci"][1] for m in MODELS], q


def show(name, x):
    x = np.array(x)
    print(f"  {name:48} mean {x.mean():+.3f}  standard error {x.std(ddof=1) / len(x) ** .5:.3f}  spread between sets {x.std(ddof=1):.2f}")


if __name__ == "__main__":
    new = int(sys.argv[1]) if len(sys.argv) > 1 else 4000
    S = [s for s in json.loads((HERE / "results.json").read_text())["data_sets"]]
    out = {}
    with ProcessPoolExecutor(4) as ex:
        for plan in ("flat share", "nothing"):
            rec = {s["seed"]: s for s in S if s["plan"] == plan}
            print(plan, "- the recorded 18 data sets")
            truth = list(ex.map(one, [(plan, k) for k in rec]))
            pipe = [[rec[k]["trend"]["path"]["not corrected in the breaking commit"][m]["points_per_quarter"] for m in MODELS] for k in rec]
            for j, m in enumerate(MODELS):
                show("pipeline, " + m, [p[j] for p in pipe]); show("truth, " + m, [t[1][j] for t in truth])
            print("  largest difference between pipeline and truth in one data set:", max(abs(p[j] - t[1][j]) for p, t in zip(pipe, truth) for j in range(3)))
            print(plan, f"- {new} new data sets, truth only")
            R = list(ex.map(one, [(plan, f"new-{k}") for k in range(new)], chunksize=20))
            for j, m in enumerate(MODELS):
                x = np.array([r[1][j] for r in R]); show(m, x)
                g = x[: len(x) // 18 * 18].reshape(-1, 18).mean(1)
                print(f"      groups of 18 sets with a mean of {np.mean([t[1][j] for t in truth]):+.2f} or more away from 0: {100 * np.mean(abs(g) >= abs(np.mean([t[1][j] for t in truth]))):.1f}% of {len(g)};  outside the limit of 1: {100 * np.mean(abs(g) > 1):.1f}%;  intervals that contain 0: {100 * np.mean([r[2][j] for r in R]):.1f}%")
                out[f"{plan}/{m}"] = {"new_sets": len(x), "mean": float(x.mean()), "se": float(x.std(ddof=1) / len(x) ** .5), "recorded_truth_mean": float(np.mean([t[1][j] for t in truth])), "recorded_pipeline_mean": float(np.mean([p[j] for p in pipe]))}
            print("  share left stale by quarter, pooled:", {q: round(sum(r[3][q][0] * r[3][q][1] for r in R if q in r[3]) / sum(r[3][q][0] for r in R if q in r[3]), 4) for q in QS})
    (HERE / "flat_slope.json").write_text(json.dumps(out, indent=1))
