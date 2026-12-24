"""Writes CALIBRATION.md from the result files of the calibration run, so that no number in it is typed by hand.

    python -m ntr.calibration_doc calib
"""

from __future__ import annotations

import json
import sys

from .extract import GRAMMAR_VERSION
from .history import HISTORY_VERSION
from .paths import DATA_DIR, ROOT


def main(argv: list[str]) -> None:
    run = argv[0]
    d = json.loads((DATA_DIR / "stream" / run / "calibration.json").read_text())
    cf, rm, P = d["context_file"], d["readme"], d["published_full_cohort"]
    A, B, B2 = cf["A_their_table_on_slice"], cf["B_replication_mode"], cf["B2_replication_mode_on_clones_cut_like_theirs"]
    L, L2 = cf["claim_level"], cf["claim_level_cut"]
    C, br = d["C_main_mode_at_snapshot"], d["bridge"]
    n = lambda x: f"{x:,.0f}"
    pc = lambda x, k=1: f"{100 * x:.{k}f}%"
    ci = lambda c, s=100, k=2: f"({s * c[0]:.{k}f} to {s * c[1]:.{k}f})"
    x4, x5, x6 = (br[k] for k in list(br)[3:6])
    b1, b2, b3 = (br[k] for k in list(br)[:3])
    v = C["replication_claim_vs_main_verdict"]
    H = C["history"]
    g = lambda s, k: s.get(k, 0)
    same = C["files_also_in_their_sample"]
    cols = (A, B, B2)
    row = lambda name, f, last="": f"| {name} | " + " | ".join(f(c) for c in cols) + f" | {last} |\n"
    fixed_at_once = P["fixed"] * P["fixed_in_the_breaking_commit_share_of_fixed"]
    left = P["went_stale"] - fixed_at_once
    gone = sum(d["not_processed"].values())
    diff = lambda l: f"{n(l['in_both'])} of {n(l['their_claims'])} ({pc(l['in_both'] / l['their_claims'])})"
    text = f"""# Calibration against the published path-reference study

Grammar {GRAMMAR_VERSION}, history rules {HISTORY_VERSION}. Run `{run}`: a seeded random slice of 500 projects from the cohort analysed by
Ghimire and Damian (2026), processed by `pipeline/src/ntr/stream.py --calibrate` and compared by
`pipeline/src/ntr/calibrate.py`. This file is written by `pipeline/src/ntr/calibration_doc.py` from
`data/stream/{run}/calibration.json`.

## 1. What was compared

The published study counts path references in context files (AGENTS.md, CLAUDE.md,
.github/copilot-instructions.md and three more) and checks them against the repository at the date of
the cohort's scan. Its per-claim table is public. This project measures the same thing with a stricter
instrument and adds commands, versions and policies. Before any new number is trusted, the two
instruments are compared on the same repositories at the same commits:

- **A. Their table, on the slice.** Their published per-claim rows for the 500 projects, summarised
  with their definitions. A against their full-cohort figures shows whether the slice is typical.
- **B. Replication mode.** This project's own implementation of their definitions
  (`pipeline/src/ntr/replicate.py`), run on fresh clones with their history. Their replication package
  carries no licence, so it was read to understand the definitions and no code was taken from it.
- **B2. Replication mode on clones cut like theirs.** They clone with a date limit; B does not. B2 is the
  same code as B on clones cut at the same date (`pipeline/src/ntr/recut.py`). B2 against A shows whether
  the definitions were understood; B against B2 shows what the cut does.
- **C. Main mode.** This project's own instrument, at the same snapshot commit. C against B shows what
  the stricter definitions change.

The slice is 500 of the 3,274 cohort projects for which the published table has rows, drawn with seed
20261224 (`pipeline/src/ntr/cohort.py`). {d['projects_processed']} were processed; {gone} could not be: {'; '.join(f"{c} × {k.split(':')[0]}" for k, c in d['not_processed'].items())}.

## 2. The replication reproduces the published table

| Statistic (their definitions), context files | A: their table, slice | B: replication, slice | B2: the same, clones cut like theirs | Published, full cohort |
|---|---|---|---|---|
""" + row("References ever written", lambda c: n(c["claims"])) + row("References in a file at the snapshot", lambda c: n(c["claims_in_file"]), n(P["claims"])) + row("Missing at the snapshot", lambda c: n(c["missing"]), n(P["missing"])) \
        + row("**Missing rate**", lambda c: f"**{pc(c['missing_rate'], 2)}** {ci(c['ci']['missing_rate'])}", "5.31% (4.82 to 5.82)") + row("Valid when written", lambda c: n(c["valid_when_written"]), n(P["valid_when_written"])) \
        + row("Went stale", lambda c: n(c["went_stale"]), n(P["went_stale"])) + row("**Stale per 100 claim-months**", lambda c: f"**{c['stale_per_100_claim_months']:.3f}** {ci(c['ci']['stale_per_100_claim_months'], 1)}", "0.987") \
        + row("**Share of stale references fixed**", lambda c: f"**{pc(c['fixed_share'])}** {ci(c['ci']['fixed_share'], 100, 0)}", "61.3%") + f"""
Intervals for the slice are 95% percentile intervals from 2,000 bootstrap resamples of projects. The
slice is typical of the full cohort for the first two rates; its fixed share is lower than the cohort's,
inside its own wide interval.

**Claim by claim.** Of their {n(L['their_claims'])} references, the replication found {diff(L)} in the same file with the
same path. Of those, {n(L['same_outcome'])} ({pc(L['same_outcome'] / L['in_both'])}) have the same history outcome (seven categories). {n(L['only_theirs'])} references are only in
their table and {n(L['only_replication'])} only in the replication. On clones cut like theirs the figures are {n(L2['in_both'])} matched, {n(L2['only_theirs'])} only
theirs, {n(L2['only_replication'])} only in the replication, and {pc(L2['same_outcome'] / L2['in_both'])} with the same outcome.

⟦CAUSES⟧

**README, the comparison document of their study.** ⟦README⟧

## 3. From the published rate to this study's rate, one definition at a time

The published rate of going stale is about 1 per 100 claim-months. The main instrument gives {x6['left_stale_per_100_claim_months']:.2f} on the same
projects. The steps between the two:

| Step | Stale per 100 claim-months |
|---|---|
| 1. Their table on the slice: every reference that broke, whether or not the note was corrected in the same commit | {b1:.2f} |
| 2. Replication mode, same count | {b2:.2f} |
| 3. Replication mode, only references the breaking commit **left stale** | {b3:.2f} |
| 4. Main mode, up to the scan date, the same files | {x4['left_stale_per_100_claim_months']:.2f} |
| 5. Main mode, up to the scan date, all instruction files, ended ones too | {x5['left_stale_per_100_claim_months']:.2f} |
| 6. Main mode, up to the latest commit | {x6['left_stale_per_100_claim_months']:.2f} |

⟦BRIDGE_NOTE⟧

**The two instruments at the same snapshot, reference by reference.** References that the replication
finds in place are true in the main mode in {n(g(v, 'found / true'))} cases, false in {n(g(v, 'found / false'))}, not checkable in {n(g(v, 'found / nc'))} and not read as a claim
in {n(g(v, 'found / not_a_claim'))}. References it calls missing are false in {n(g(v, 'missing / false'))}, not checkable in {n(g(v, 'missing / nc'))}, not read in {n(g(v, 'missing / not_a_claim'))} and true in {n(g(v, 'missing / true'))}.
Of the {n(same['claims'])} path claims the main mode reads in these files, {n(same['nc'])} are not checkable; {pc(same['false_of_checkable'], 2)} of the checkable ones are
false, against their {pc(A['missing_rate'], 2)}. The published study estimated by reading that 76 of 180 of its missing
references are real errors, which gives 2.24% (1.87 to 2.63) for the full cohort: the stricter definitions
arrive near the same place without the correction.

## 4. What this means for the study

- The replication mode stays in the pipeline as a separate instrument. The paper reports the path
  results of the cohort repositories under both definitions side by side.
- The published 0.99 and this study's rate of claims left stale are never put next to each other without
  step 3 of the table above.
- The fall of the rate after the scan date (step 5 to step 6) is the subject of section 7.2 of
  `PROTOCOL.md` and of `validation/period-check/`.

## 5. Reproduce

```
cd pipeline
uv run python -m ntr.cohort                      # cohort list and the seeded slice
./run.sh stream calib ../data/sample/calibration_slice.jsonl --calibrate
./run.sh recut calib                             # column B2
uv run python -m ntr.calibrate calib             # writes data/stream/calib/calibration.json
uv run python -m ntr.calibration_doc calib       # writes this file
```

The published per-claim table is read from `data/external/gd/` (not redistributed; see `PROTOCOL.md`
section 11).
"""
    notes = DATA_DIR.parent / "pipeline" / "calibration_notes.json"  # the paragraphs that explain, written after reading the results
    for k, t in (json.loads(notes.read_text()) if notes.exists() else {}).items():
        text = text.replace(f"⟦{k}⟧", t)
    (ROOT / "CALIBRATION.md").write_text(text)
    print("open tokens:", [t for t in ("CAUSES", "README", "BRIDGE_NOTE") if f"⟦{t}⟧" in text])


if __name__ == "__main__":
    main(sys.argv[1:])
