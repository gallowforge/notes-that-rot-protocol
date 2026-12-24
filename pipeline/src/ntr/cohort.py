"""Build the repository lists for the published cohort (Galster et al. dataset, CC BY 4.0).

Reads the dataset's tables from data/external/ (never redistributed here) and writes
  data/sample/cohort.jsonl             every cohort repository that has a context file (one JSON object per line)
  data/sample/calibration_slice.jsonl  a seeded random slice of the projects analysed by Ghimire & Damian

No network use: every field comes from the published tables.

Run:  python -m ntr.cohort [SLICE_SIZE]
"""

from __future__ import annotations

import csv
import json
import random
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from .paths import DATA_DIR, SAMPLE_DIR

GALSTER = DATA_DIR / "external" / "galster"
GD = DATA_DIR / "external" / "gd" / "data" / "processed"
SLICE_SEED = 20261224
BIG_REPO_KB = 300_000  # above this size the history is cut a month before the first instruction file


def _epoch(iso: str) -> int:
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp())


def build(slice_size: int = 500) -> tuple[list[dict], list[dict]]:
    csv.field_size_limit(10**9)
    files = defaultdict(list)
    for r in csv.DictReader((GALSTER / "context_files.csv").open(newline="")):
        files[r["repo_name"]].append({"path": r["context_file"], "created_at": r["created_at"]})
    gd_proj = {r["repo"]: r for r in csv.DictReader((GD / "projects.csv").open(newline=""))}
    gd_files = defaultdict(list)
    for r in csv.DictReader((GD / "context_files.csv").open(newline="")):
        if r["in_sample"] == "True":
            gd_files[r["repo"]].append({"path": r["file"], "created_at": r["created_at"]})
    cohort = []
    for r in csv.DictReader((GALSTER / "repos.csv").open(newline="")):
        name = r["repo_name"]
        if r["context_file"] != "True" or name not in files:
            continue
        created = min(_epoch(f["created_at"]) for f in files[name] if f["created_at"])
        size = int(float(r["size"] or 0))
        m = {
            "full_name": name, "source": "cohort", "branch": r["scanned_branch"] or r["default_branch"], "size_kb": size,
            "stars": int(float(r["stargazers"] or 0)), "language": r["mainLanguage"] or None, "scanned_at": r["scanned_at"],
            "ctx_created": created, "ctx_files": sorted(f["path"] for f in files[name]),
        }
        if size > BIG_REPO_KB:
            m["shallow_since"] = (datetime.fromtimestamp(created, timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
        p = gd_proj.get(name)
        if p and p["in_sample"] == "True" and p["history_cloned"] == "True" and gd_files.get(name):
            m["gd"] = {"files": sorted(f["path"] for f in gd_files[name]), "scanned_at": p["scanned_at"],
                       "ctx_created": min(_epoch(f["created_at"]) for f in gd_files[name])}
        cohort.append(m)
    cohort.sort(key=lambda m: m["full_name"].lower())
    eligible = [m for m in cohort if "gd" in m]
    sl = random.Random(SLICE_SEED).sample(eligible, min(slice_size, len(eligible)))
    return cohort, sl


def main(argv: list[str]) -> None:
    cohort, sl = build(int(argv[0]) if argv else 500)
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    for fn, rows in (("cohort.jsonl", cohort), ("calibration_slice.jsonl", sl)):
        with (SAMPLE_DIR / fn).open("w") as f:
            for m in rows:
                f.write(json.dumps(m) + "\n")
    print("cohort", len(cohort), "with replication info", sum("gd" in m for m in cohort), "slice", len(sl), "big", sum("shallow_since" in m for m in cohort))


if __name__ == "__main__":
    main(sys.argv[1:])
