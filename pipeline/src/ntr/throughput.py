"""Time, disk and API use per repository from finished runs, and the projection for the full study.

    python -m ntr.throughput COHORT_RUN FRESH_RUN [--cohort 2000 --fresh 2000]

Reads the per-repository records the stream writes (stats.jsonl, runs.jsonl). The projection resamples repositories, so
its interval reflects how uneven repositories are (a few large ones take most of the time). It does not reflect changes of
network speed, which the stream meets with pauses and a resume, not with a promise.
"""

from __future__ import annotations

import json
import sys

import numpy as np

from .paths import DATA_DIR
from .stream import WORKERS


def load(run: str) -> tuple[list[dict], list[dict]]:
    rd = DATA_DIR / "stream" / run
    last = {}
    for l in (rd / "stats.jsonl").read_text().splitlines():
        s = json.loads(l)
        last[s["full_name"]] = s  # a repository tried again after a resume counts once, with its last attempt
    return list(last.values()), [json.loads(l) for l in (rd / "runs.jsonl").read_text().splitlines()]


def quant(v) -> dict:
    v = np.array([x for x in v if x is not None], dtype=float)
    return {"n": len(v), "mean": round(float(v.mean()), 1), "median": round(float(np.median(v)), 1), "p90": round(float(np.percentile(v, 90)), 1),
            "p99": round(float(np.percentile(v, 99)), 1), "max": round(float(v.max()), 1)} if len(v) else {"n": 0}


def main(argv: list[str]) -> None:
    opts, args = {"--cohort": 2000, "--fresh": 2000}, []
    it = iter(argv)
    for a in it:
        if a in opts:
            opts[a] = int(next(it))
        else:
            args.append(a)
    rng = np.random.default_rng(20261224)
    out: dict = {"runs": {}}
    hours = np.zeros(2000)
    est = 0.0
    out_gb = 0.0
    for run, n in zip(args, (opts["--cohort"], opts["--fresh"])):
        st, rr = load(run)
        sec = np.array([s.get("total_s") or 0.0 for s in st])
        done = sum(r["processed_now"] for r in rr)
        wall = sum(r["wall_seconds"] for r in rr)
        eff = sec.sum() / (WORKERS * wall)  # share of the three workers' time spent on repositories
        extra = sum((s.get("replicate_s") or 0) + (s.get("snapshot_s") or 0) for s in st)
        phases = {k: round(sum(s.get(k) or 0 for s in st) / len(st), 2) for k in ("clone_s", "head_s", "history_s", "replay_s", "replicate_s", "snapshot_s")}
        outb = [s.get("out_bytes") for s in st if s.get("out_bytes")]
        out["runs"][run] = {
            "repositories": len(st), "failed": sum(bool(s.get("error")) for s in st), "wall_seconds": wall, "wall_seconds_per_repository": round(wall / done, 2),
            "worker_seconds": quant(sec), "mean_seconds_by_phase": phases, "share_of_time_in_calibration_only_steps": round(extra / sec.sum(), 3),
            "workers_busy": round(float(eff), 3), "share_of_time_in_slowest_1_percent": round(float(np.sort(sec)[::-1][: max(1, len(sec) // 100)].sum() / sec.sum()), 3),
            "history_time_budget_reached": sum(bool((s.get("hist_stats") or {}).get("timeout")) for s in st),
            "clone_mode": {m: sum((s.get("clone_mode") or "none").split()[0] == m for s in st) for m in sorted({(s.get("clone_mode") or "none").split()[0] for s in st})},
            "peak_kb_per_repository": quant([s.get("disk_kb_peak") for s in st]), "peak_scratch_kb_of_run": max(r["peak_scratch_kb"] for r in rr),
            "output_bytes": quant(outb),
        }
        est += n * sec.mean() / eff / WORKERS / 3600
        hours += n * sec[rng.integers(0, len(sec), size=(2000, len(sec)))].mean(axis=1) / eff / WORKERS / 3600
        out_gb += n * float(np.mean(outb)) / 1e9
    out["projection"] = {"repositories": opts["--cohort"] + opts["--fresh"], "workers": WORKERS, "wall_hours": round(float(est), 1),
                         "wall_hours_95_interval": [round(float(x), 1) for x in np.percentile(hours, [2.5, 97.5])], "output_gb": round(out_gb, 2)}
    dest = DATA_DIR / "stream" / "throughput.json"
    dest.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
