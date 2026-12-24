"""Calibration against Ghimire & Damian (2026): the replication mode next to their published per-claim table.

Three comparisons on the same projects, all at the snapshot commit their scan used:
  A  their published table, restricted to the slice           (what they measured on these projects)
  B  this project's replication mode                          (their definitions, re-implemented)
  C  this project's main mode                                 (the stricter definitions of this project's grammar)
A against the published full-cohort numbers shows whether the slice is typical; B against A shows whether the
definitions were reproduced; C against B shows what the stricter definitions change, claim by claim.

Run:  python -m ntr.calibrate RUN_NAME
"""

from __future__ import annotations

import csv
import gzip
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime

from .paths import DATA_DIR
from .stats import wilson

GD = DATA_DIR / "external" / "gd" / "data" / "processed"
MONTH = 30.44 * 86400
PUBLISHED = {  # from the results files of their replication package (context files; all analysed projects)
    "claims": 41090, "projects": 3227, "missing": 2182, "missing_rate": 0.0531, "missing_rate_ci": (0.0482, 0.0582),
    "valid_when_written": 44732, "went_stale": 1151, "stale_per_100_claim_months": 0.987, "fixed_share": 0.613,
    "precision": (76, 180), "estimated_real_error_rate": 0.0224, "estimated_real_error_ci": (0.0187, 0.0263),
    "fixed": 706, "fixed_in_the_breaking_commit_share_of_fixed": 0.6119, "readme_missing_rate": 0.1217, "readme_stale_per_100_claim_months": 1.738,
}


def _ts(s: str) -> int | None:
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()) if s else None


def their_rows(repos: set[str]) -> list[dict]:
    out = []
    for r in csv.DictReader((GD / "path_claims.csv").open(newline="")):
        if r["repo"] in repos:
            out.append({
                "repo": r["repo"], "document": r["document"], "file": r["file"], "path": r["path"].rstrip("/"), "form": r["form"],
                "written_at": _ts(r["written_at"]), "valid_when_written": r["valid_when_written"] == "True",
                "in_file_at_snapshot": r["in_file_at_snapshot"] == "True", "found_at_snapshot": r["found_at_snapshot"] == "True",
                "removed_from_file_at": _ts(r["removed_from_file_at"]), "path_removed_at": _ts(r["path_removed_at"]), "snapshot_at": _ts(r["snapshot_at"]), "history_outcome": r["history_outcome"],
            })
    return out


def summary(rows: list[dict], document: str) -> dict:
    """The published statistics, from per-claim rows in their format."""
    R = [r for r in rows if r["document"] == document]
    inf = [r for r in R if r["in_file_at_snapshot"]]
    miss = [r for r in inf if not r["found_at_snapshot"]]
    vw = [r for r in R if r["valid_when_written"]]
    stale = [r for r in vw if r["history_outcome"] in ("stale_fixed", "stale_unfixed")]
    fixed = [r for r in stale if r["history_outcome"] == "stale_fixed"]
    months = sum(max(0, (r["removed_from_file_at"] or r["snapshot_at"]) - r["written_at"]) / MONTH for r in vw)
    # a stale reference whose line left the file in the very commit that removed the path: corrected at once
    at_once = [r for r in fixed if r["path_removed_at"] is not None and r["removed_from_file_at"] == r["path_removed_at"]]
    left = len(stale) - len(at_once)
    return {
        "claims": len(R), "claims_in_file": len(inf), "projects": len({r["repo"] for r in inf}), "missing": len(miss),
        "missing_rate": len(miss) / len(inf) if inf else None, "valid_when_written": len(vw), "went_stale": len(stale),
        "claim_months": round(months, 1), "stale_per_100_claim_months": 100 * len(stale) / months if months else None,
        "fixed": len(fixed), "fixed_share": len(fixed) / len(stale) if stale else None, "outcomes": dict(Counter(r["history_outcome"] for r in R)),
        "fixed_in_the_breaking_commit": len(at_once), "left_stale": left, "left_stale_per_100_claim_months": 100 * left / months if months else None,
        "share_of_left_stale_fixed_later": (len(fixed) - len(at_once)) / left if left else None,
    }


def boot(rows: list[dict], document: str, repos: list[str], n: int = 2000, seed: int = 7) -> dict:
    """Project bootstrap intervals for the three headline statistics."""
    per = defaultdict(lambda: [0, 0, 0, 0.0, 0])  # in file, missing, stale, months, fixed
    for r in rows:
        if r["document"] != document:
            continue
        p = per[r["repo"]]
        if r["in_file_at_snapshot"]:
            p[0] += 1
            p[1] += not r["found_at_snapshot"]
        if r["valid_when_written"]:
            st = r["history_outcome"] in ("stale_fixed", "stale_unfixed")
            p[2] += st
            p[3] += max(0, (r["removed_from_file_at"] or r["snapshot_at"]) - r["written_at"]) / MONTH
            p[4] += r["history_outcome"] == "stale_fixed"
    rng = random.Random(seed)
    names = [x for x in repos if x in per]
    a, b, c = [], [], []
    for _ in range(n):
        s = [per[rng.choice(names)] for _ in names]
        i, m, st, mo, fx = (sum(x[k] for x in s) for k in range(5))
        if i:
            a.append(m / i)
        if mo:
            b.append(100 * st / mo)
        if st:
            c.append(fx / st)

    def ci(v):
        v = sorted(v)
        return [round(v[int(0.025 * len(v))], 4), round(v[int(0.975 * len(v)) - 1], 4)] if v else None

    return {"missing_rate": ci(a), "stale_per_100_claim_months": ci(b), "fixed_share": ci(c)}


def norm(p: str) -> str:
    p = p.strip().strip("`").rstrip("/")
    while p.startswith("./"):
        p = p[2:]
    return p


def agreement(theirs_: list[dict], mine_: list[dict], doc: str, repos: list[str]) -> dict:
    """Claim-by-claim comparison of their rows with replicated rows (same repository, file and path)."""
    key = lambda r: (r["repo"], r["file"], r["path"])
    A = {key(r): r for r in theirs_ if r["document"] == doc}
    B = {key(r): r for r in mine_ if r["document"] == doc}
    both = A.keys() & B.keys()
    same = lambda f: sum(1 for k in both if A[k][f] == B[k][f])
    return {
        "their_claims": len(A), "replicated_claims": len(B), "in_both": len(both), "only_theirs": len(A.keys() - B.keys()), "only_replication": len(B.keys() - A.keys()),
        "share_of_theirs_reproduced": len(both) / len(A) if A else None,
        "same_valid_when_written": same("valid_when_written"), "same_found_at_snapshot": same("found_at_snapshot"),
        "same_written_at": same("written_at"), "same_snapshot_time": same("snapshot_at"),
        "same_in_file_at_snapshot": same("in_file_at_snapshot"), "same_outcome": same("history_outcome"),
        "outcome_confusion": dict(Counter(f"{A[k]['history_outcome']} -> {B[k]['history_outcome']}" for k in both if A[k]["history_outcome"] != B[k]["history_outcome"]).most_common(12)),
        "only_theirs_by_form": dict(Counter(A[k]["form"] for k in A.keys() - B.keys())), "only_replication_by_form": dict(Counter(B[k]["form"] for k in B.keys() - A.keys())),
        "projects_identical": sum(1 for p in repos if {k for k in A if k[0] == p} == {k for k in B if k[0] == p}
                                  and all(A[k]["history_outcome"] == B[k]["history_outcome"] for k in A if k[0] == p)),
        "examples_only_theirs": [list(k) for k in sorted(A.keys() - B.keys())[:15]], "examples_only_replication": [list(k) for k in sorted(B.keys() - A.keys())[:15]],
    }


def main(argv: list[str]) -> None:
    run = argv[0]
    rd = DATA_DIR / "stream" / run
    mine, main_head, main_lives, repos, errors = [], [], [], [], Counter()
    rep_files: dict[str, set] = {}
    for fn in sorted((rd / "repos").glob("*.json.gz")):
        d = json.load(gzip.open(fn))
        name = d["meta"]["full_name"]
        if "replication" not in d:
            errors[(d.get("error") or d.get("calibration_error") or "no replication")[:40]] += 1
            continue
        repos.append(name)
        rep_files[name] = set(d["meta"]["gd"]["files"])
        for c in d["replication"]["claims"]:
            c["path"] = c["path"].rstrip("/")
            mine.append(c)
        snap = d.get("snapshot") or {}
        main_head += (snap.get("head") or {}).get("claims", [])
        for r in snap.get("lives", []):
            main_lives.append(dict(r, repo=name))
    theirs = their_rows(set(repos))
    # B2: the same replication code on clones cut like theirs (ntr.recut), when that has been run
    cut, cut_errors = [], {}
    for fn in sorted((rd / "recut").glob("*.json")) if (rd / "recut").is_dir() else []:
        d = json.loads(fn.read_text())
        if "error" in d:
            cut_errors[d["repo"]] = d["error"][:80]
            continue
        for c in d["claims"]:
            c["path"] = c["path"].rstrip("/")
            cut.append(c)
    out: dict = {"run": run, "projects_processed": len(repos), "not_processed": dict(errors), "published_full_cohort": PUBLISHED}
    for doc in ("context_file", "readme"):
        out[doc] = {"A_their_table_on_slice": summary(theirs, doc) | {"ci": boot(theirs, doc, repos)},
                    "B_replication_mode": summary(mine, doc) | {"ci": boot(mine, doc, repos)}}
        out[doc]["claim_level"] = agreement(theirs, mine, doc, repos)
        if cut:
            in_cut = [r for r in repos if r not in cut_errors]
            out[doc]["B2_replication_mode_on_clones_cut_like_theirs"] = summary(cut, doc) | {"ci": boot(cut, doc, in_cut)}
            out[doc]["claim_level_cut"] = agreement([t for t in theirs if t["repo"] not in cut_errors], cut, doc, in_cut)
            out["recut_failed"] = cut_errors

    # C: main mode at the same snapshot, on the same files, path claims only
    Bc = {(r["repo"], r["file"], norm(r["path"])): r for r in mine if r["document"] == "context_file" and r["in_file_at_snapshot"]}
    heads = [c for c in main_head if c["group"] == "agent" and c["ctype"] == "path"]
    same_files = [c for c in heads if c["file"] in rep_files.get(c["repo"], ())]
    Cc: dict = {}
    for c in same_files:
        k = (c["repo"], c["file"], norm(c["target"]))
        if k not in Cc or (c["verdict"] == "false" and Cc[k]["verdict"] != "false"):
            Cc[k] = c
    cross = Counter()
    nc_reasons, true_reasons = Counter(), Counter()
    for k, r in Bc.items():
        c = Cc.get(k)
        v = c["verdict"] if c else "not_a_claim"
        cross[("found" if r["found_at_snapshot"] else "missing", v)] += 1
        if not r["found_at_snapshot"] and c and v == "nc":
            nc_reasons[c["reason"].split(":")[0]] += 1
        if not r["found_at_snapshot"] and c and v == "true":
            true_reasons[c["reason"].split(":")[0]] += 1
    only_main = Counter(c["verdict"] for k, c in Cc.items() if k not in Bc)
    only_main_false_sub = Counter(c["subtype"] for k, c in Cc.items() if k not in Bc and c["verdict"] == "false")

    def rate(cl):
        v = Counter(c["verdict"] for c in cl)
        k, n = v["false"], v["true"] + v["false"]
        return {"claims": len(cl), "true": v["true"], "false": v["false"], "nc": v["nc"], "false_of_checkable": k / n if n else None,
                "wilson": list(wilson(k, n))[1:] if n else None, "false_of_all": k / len(cl) if cl else None}

    lives = [r for r in main_lives if r["group"] == "agent" and r["ctype"] == "path" and not r["truncated"]]
    bt = [r for r in lives if r["born_verdict"] == "true"]
    ev = [r for r in bt if r["event"] == "became_false"]
    months = sum((r["event_days"] if r["event_days"] is not None else r["observed_days"] or 0) for r in bt) / 30.44
    fixed = [r for r in ev if r["repair"] in ("removed", "target_restored")]

    # from their rate to the main instrument's, one definition at a time (context files or instruction files, path claims)
    def step(cl: list[dict]) -> dict:
        t = [r for r in cl if r["born_verdict"] == "true"]
        e = [r for r in t if r["event"] == "became_false"]
        c = [r for r in t if r["event"] == "removed_true" and r["removal_verdict"] == "false" and not r["moved"]]
        m = sum((r["event_days"] if r["event_days"] is not None else r["observed_days"] or 0) for r in t) / 30.44
        return {"true_when_written": len(t), "claim_months": round(m, 1), "left_stale": len(e), "corrected_in_the_breaking_commit": len(c),
                "breaking_per_100_claim_months": 100 * (len(e) + len(c)) / m if m else None, "left_stale_per_100_claim_months": 100 * len(e) / m if m else None}

    now: list[dict] = []
    for fn in sorted((rd / "repos").glob("*.json.gz")):
        d = json.load(gzip.open(fn))
        h = d.get("history") or {}
        if "replication" in d and h.get("rows") and not (h.get("stats") or {}).get("timeout"):
            now += [dict(r) for r in h["rows"] if r["group"] == "agent" and r["ctype"] == "path" and not r["truncated"]]
    out["bridge"] = {
        "1 their table: broken paths, corrected at once or not": summary(theirs, "context_file")["stale_per_100_claim_months"],
        "2 replication mode, same count": summary(mine, "context_file")["stale_per_100_claim_months"],
        "3 replication mode, only those left stale": summary(mine, "context_file")["left_stale_per_100_claim_months"],
        "4 main mode at the scan date, their files": step([r for r in lives if r["file"] in rep_files.get(r["repo"], ()) and not r["file_ended"]]),
        "5 main mode at the scan date, all instruction files, ended ones too": step(lives),
        "6 main mode at the latest commit": step(now),
    }
    out["C_main_mode_at_snapshot"] = {
        "all_instruction_files": rate(heads), "files_also_in_their_sample": rate(same_files),
        "replication_claim_vs_main_verdict": {f"{a} / {b}": n for (a, b), n in sorted(cross.items())},
        "replication_missing_but_main_not_checkable_reasons": dict(nc_reasons.most_common(12)),
        "replication_missing_but_main_true_reasons": dict(true_reasons.most_common(8)),
        "main_only_claims_by_verdict": dict(only_main), "main_only_false_by_subtype": dict(only_main_false_sub),
        "history": {"path_claims_followed": len(lives), "true_when_written": len(bt), "false_when_written": sum(1 for r in lives if r["born_verdict"] == "false"),
                    "not_checkable_when_written": sum(1 for r in lives if r["born_verdict"] == "nc"), "became_false": len(ev),
                    "claim_months_to_event": round(months, 1), "stale_per_100_claim_months": 100 * len(ev) / months if months else None,
                    "repaired": len(fixed), "repaired_share": len(fixed) / len(ev) if ev else None,
                    "became_false_reasons": dict(Counter((r["false_reason"] or "").split(":")[0] for r in ev).most_common(8))},
    }
    (rd / "calibration.json").write_text(json.dumps(out, indent=1))
    show = {k: v for k, v in out.items() if k != "published_full_cohort"}
    for doc in ("context_file", "readme"):
        for k in ("examples_only_theirs", "examples_only_replication"):
            show[doc]["claim_level"] = {a: b for a, b in show[doc]["claim_level"].items() if a != k}
    print(json.dumps(show, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
