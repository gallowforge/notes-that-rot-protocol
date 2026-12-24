"""Why does the rate of going stale fall during 2026? The checks behind PROTOCOL.md, section 7.2.

    python -m ntr.period RUN [RUN ...] [--held-out]      writes data/stream/<first run>/period.json (period_held_out.json) and prints the tables

A breaking change is a commit after which a true claim would be false as the note stood before it. Either the same
commit corrects the note, or the note is left stale. The rate of going stale is the rate of breaking changes times the
share left stale, so the fall is split into those two parts, by quarter, around the cohort's scan date, inside
repositories, by who made the commit, and for the comparison documents. Claims that were matched exactly and later
found only at another place are counted too: they are where a checker that is too lenient would hide staleness.
"""

from __future__ import annotations

import gzip
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone

import numpy as np

from . import bootstrap
from .paths import DATA_DIR
from .policy import kind_of
from .study import excluded_files, seen_before, stream_files

MONTH = 30.44 * 86400


def quarter(t: float) -> str:
    d = datetime.fromtimestamp(t, timezone.utc)
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def edges() -> list[float]:
    return [datetime(y, m, 1, tzinfo=timezone.utc).timestamp() for y in (2025, 2026) for m in (1, 4, 7, 10)] + [datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp()]


def collect(runs: list[str], skip: set[str] = frozenset()) -> list[dict]:
    """Per repository: exposure and events in each cell (group, kind, period)."""
    why, _ = excluded_files(runs)
    E = edges()
    out = []
    for fn in stream_files(runs):
        d = json.load(gzip.open(fn))
        h = d.get("history") or {}
        if d["meta"]["full_name"].lower() in skip or h.get("error") or (h.get("stats") or {}).get("timeout") or not h.get("rows") or not h.get("chain"):
            continue
        ch = h["chain"]
        times = np.maximum.accumulate(np.asarray(ch["times"], dtype=float))
        off, trace = ch["offset"], ch.get("trace")
        at = lambda i: float(times[min(max(i - off, 0), len(times) - 1)])
        sc = d["meta"].get("scanned_at")
        scan = datetime.fromisoformat(sc.replace("Z", "+00:00")).timestamp() if sc else None
        ended: dict = defaultdict(int)  # breaking commits in which the whole note ended: a case of its own
        cell: dict = defaultdict(lambda: [0.0, 0, 0, 0])  # months, left stale, corrected at once, found only elsewhere
        commits: dict = defaultdict(lambda: [0, 0])
        for r in h["rows"]:
            if r["prevalent"] or r["truncated"] or r["born_verdict"] != "true" or (r["repo"], r.get("fid") or r["file"]) in why:
                continue
            g, k = r["group"], kind_of(r)
            b = at(r["born_idx"])
            e = at(r["false_idx"] if r["event"] == "became_false" else r["end_idx"])
            spans = [(quarter(lo + 1e6), lo, hi) for lo, hi in zip(E, E[1:])] + ([("before the scan", 0, scan), ("after the scan", scan, 9e18)] if scan else [])
            for name, lo, hi in spans:
                x = min(e, hi) - max(b, lo)
                if x > 0:
                    cell[g, k, name][0] += x / MONTH
            # a note that ended in the breaking commit (a package removed together with its own note) was neither corrected nor left stale
            # a copy that left while another note still made the claim corrected nothing either (the same rule as in study.py)
            hit = 1 if r["event"] == "became_false" else 2 if r["event"] == "removed_true" and r["cochange"] and not r["removed_with_file"] and not r["moved"] else 0
            ended[g, k] += r["event"] == "removed_true" and r["cochange"] and bool(r["removed_with_file"]) and not r["moved"]
            marks = [(hit, r["false_idx"] if hit == 1 else r["end_idx"])] if hit else []
            if r.get("loose_idx") is not None:
                marks.append((3, r["loose_idx"]))
            for what, i in marks:
                t = at(i)
                labels = [quarter(t)] + ([("after the scan" if t > scan else "before the scan")] if scan else [])
                if what < 3:
                    who = "agent commit" if trace and trace[min(max(i - off, 0), len(trace) - 1)] & 2 else "other commit"
                    labels.append(who if not scan else f"{who}, {'after' if t > scan else 'before'} the scan")
                for lb in labels:
                    cell[g, k, lb][what] += 1
                    if what < 3:
                        commits[g, k, lb, i][what - 1] += 1
        by_commit: dict = defaultdict(lambda: [0, 0])  # commits that broke a claim; of these, commits that left at least one stale
        for (g, k, lb, i), (stale, _) in commits.items():
            by_commit[g, k, lb][0] += 1
            by_commit[g, k, lb][1] += stale > 0
        out.append({"repo": d["meta"]["full_name"], "source": d["meta"].get("source"), "cell": dict(cell), "ended": dict(ended), "commits": dict(by_commit)})
    return out


def table(R: list[dict], g: str, k: str) -> dict:
    names = sorted({c[2] for r in R for c in r["cell"] if c[:2] == (g, k)})
    out = {}
    for name in names:
        M = np.array([r["cell"].get((g, k, name), (0, 0, 0, 0)) for r in R], dtype=float)
        C = np.array([r["commits"].get((g, k, name), (0, 0)) for r in R], dtype=float)
        mo, st, co, lo = M.T
        br = st + co

        def ci(num, den, scale=1.0):
            lo_hi = bootstrap.interval(num, den, scale)
            return [float(x) for x in lo_hi] if lo_hi else None

        n = br.sum()
        out[name] = {"claim_months": round(float(mo.sum())), "breaking_changes": int(n), "left_stale": int(st.sum()), "repositories_with_a_breaking_change": int((br > 0).sum()),
                     "share_left_stale": round(float(st.sum() / n), 5) if n else None, "ci": ci(st, br) if n else None,
                     "share_left_stale_mean_over_repositories": round(float(np.mean(st[br > 0] / br[br > 0])), 5) if n else None,
                     "breaking_commits": int(C[:, 0].sum()), "share_of_commits_leaving_one_stale": round(float(C[:, 1].sum() / C[:, 0].sum()), 5) if C[:, 0].sum() else None,
                     "found_only_elsewhere": int(lo.sum())}
        if mo.sum() > 0:
            out[name] |= {"breaking_per_100_claim_months": round(float(100 * n / mo.sum()), 5), "breaking_ci": ci(br, mo, 100), "stale_per_100_claim_months": round(float(100 * st.sum() / mo.sum()), 5),
                          "stale_ci": ci(st, mo, 100), "stale_or_only_elsewhere_per_100_claim_months": round(float(100 * (st + lo).sum() / mo.sum()), 5)}
    e = [r["ended"].get((g, k), 0) for r in R]
    out["the note ended in the breaking commit"] = {"claims": sum(e), "largest_repository": max(e), "repository": R[int(np.argmax(e))]["repo"]}
    a, b = ([r["cell"].get((g, k, p), (0, 0, 0, 0)) for r in R] for p in ("before the scan", "after the scan"))
    pairs = np.array([[y[1] / (y[1] + y[2]) - x[1] / (x[1] + x[2])] for x, y in zip(a, b) if x[1] + x[2] and y[1] + y[2]]).ravel()
    if len(pairs) >= 5:
        out["inside repositories, after minus before"] = {"repositories": len(pairs), "difference": round(float(pairs.mean()), 5), "ci": bootstrap.interval(pairs, np.ones(len(pairs)))}
    return out


def main(argv: list[str]) -> None:
    res, runs, held = {}, [a for a in argv if not a.startswith("--")], "--held-out" in argv
    allr = collect(runs, seen_before() if held else frozenset())
    for label, R in [("cohort", [r for r in allr if r["source"] != "fresh"]), ("fresh sample", [r for r in allr if r["source"] == "fresh"])]:
        if len(R) < 20:
            continue
        for g in ("agent", "doc"):
            for k in ("path", "command", "version"):
                t = res[f"{label}, {g}/{k}"] = table(R, g, k)
                print(f"\n{label}, {g}, {k} ({len(R)} repositories)")
                for name, c in t.items():
                    if "difference" in c:
                        print(f"  {name}: {c['difference']:+.2f} {c['ci']} in {c['repositories']} repositories")
                    elif c.get("breaking_changes", 0) >= 5:
                        print(f"  {name:32} breaking {c['breaking_changes']:5d}  per 100 months {c.get('breaking_per_100_claim_months', '')} {c.get('breaking_ci', '')}  left stale {c['share_left_stale']:.2f} {c['ci']}"
                              f"  mean {c['share_left_stale_mean_over_repositories']:.2f}  commits {c['share_of_commits_leaving_one_stale']:.2f}  stale/100 {c.get('stale_per_100_claim_months', '')}  +elsewhere {c.get('stale_or_only_elsewhere_per_100_claim_months', '')} ({c['found_only_elsewhere']})")
    (DATA_DIR / "stream" / runs[0] / ("period_held_out.json" if held else "period.json")).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
