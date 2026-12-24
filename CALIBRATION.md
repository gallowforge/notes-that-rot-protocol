# Calibration against the published path-reference study

Grammar 1.1, history rules 2. Run `calib`: a seeded random slice of 500 projects from the cohort analysed by
Ghimire and Damian (2026), processed by `pipeline/src/ntr/stream.py --calibrate` and compared by
`pipeline/src/ntr/calibrate.py`. This file is written by `pipeline/src/ntr/calibration_doc.py` from
`data/stream/calib/calibration.json`.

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
20261224 (`pipeline/src/ntr/cohort.py`). 498 were processed; 2 could not be: 2 × gone.

## 2. The replication reproduces the published table

| Statistic (their definitions), context files | A: their table, slice | B: replication, slice | B2: the same, clones cut like theirs | Published, full cohort |
|---|---|---|---|---|
| References ever written | 7,498 | 7,537 | 7,459 |  |
| References in a file at the snapshot | 6,589 | 6,556 | 6,525 | 41,090 |
| Missing at the snapshot | 376 | 370 | 369 | 2,182 |
| **Missing rate** | **5.71%** (4.50 to 6.90) | **5.64%** (4.44 to 6.84) | **5.66%** (4.45 to 6.90) | 5.31% (4.82 to 5.82) |
| Valid when written | 7,089 | 7,128 | 7,050 | 44,732 |
| Went stale | 175 | 188 | 176 | 1,151 |
| **Stale per 100 claim-months** | **0.961** (0.63 to 1.32) | **1.028** (0.67 to 1.41) | **0.970** (0.63 to 1.34) | 0.987 |
| **Share of stale references fixed** | **50.3%** (37 to 64) | **54.3%** (40 to 68) | **51.1%** (38 to 64) | 61.3% |

Intervals for the slice are 95% percentile intervals from 2,000 bootstrap resamples of projects. The
slice is typical of the full cohort for the first two rates; its fixed share is lower than the cohort's,
inside its own wide interval.

**Claim by claim.** Of their 7,498 references, the replication found 7,346 of 7,498 (98.0%) in the same file with the
same path. Of those, 7,309 (99.5%) have the same history outcome (seven categories). 152 references are only in
their table and 191 only in the replication. On clones cut like theirs the figures are 7,359 matched, 139 only
theirs, 100 only in the replication, and 99.9% with the same outcome.

**Where the two differ, and why.** Most differences come from one thing. The published study clones with a
date limit (two days before the first context file was added). Such a clone cuts the parents of merge commits
at its boundary, so a line written earlier appears to be written by the merge, and some history steps look
different. Repeating the comparison on clones cut the same way (column B2) removes almost all of it: the
number of references with a different outcome falls from 37 to 6, the stale rate goes from 1.028 to 0.970
against their 0.961, and the date a reference was written agrees in 7,304 cases instead of 6,494. A second cause was
checked on two projects: when a project has no commit before the scan date in the clone, their procedure takes
the latest commit instead.

What is left is 139 references only in their table and 100 only in the replication, about 2% each way. These
are small differences in which strings count as a path. They were not traced one by one. An earlier note
of this project gave three other causes for the differences; they had been inferred and not tested, and they
were wrong.

**README, the comparison document of their study.** The missing share agrees (9.0% in their table, 10.1% in the replication, on 299 and 296 references).
The rate of going stale is not a useful comparison here: it rests on 5 events in their table and 4 in the
replication. The replication on full clones also counts more time at risk (914 against 662 claim-months), because
a full clone shows that lines were written earlier; on clones cut like theirs it is 648. All 317 references
found by both have the same outcome.

## 3. From the published rate to this study's rate, one definition at a time

The published rate of going stale is about 1 per 100 claim-months. The main instrument gives 0.31 on the same
projects. The steps between the two:

| Step | Stale per 100 claim-months |
|---|---|
| 1. Their table on the slice: every reference that broke, whether or not the note was corrected in the same commit | 0.96 |
| 2. Replication mode, same count | 1.03 |
| 3. Replication mode, only references the breaking commit **left stale** | 0.72 |
| 4. Main mode, up to the scan date, the same files | 0.75 |
| 5. Main mode, up to the scan date, all instruction files, ended ones too | 0.70 |
| 6. Main mode, up to the latest commit | 0.31 |

Once corrections made in the breaking commit are taken out (step 3), the two instruments give the same
rate at the scan date: 0.66 on their own table, 0.72 in the replication, 0.75 and 0.70 in the main mode. The stricter
grammar does not lower the rate. The low figure of step 6 comes from the nine months after the scan and from
nothing else in this table.

**The two instruments at the same snapshot, reference by reference.** References that the replication
finds in place are true in the main mode in 5,854 cases, false in 40, not checkable in 127 and not read as a claim
in 165. References it calls missing are false in 171, not checkable in 136, not read in 62 and true in 1.
Of the 12,312 path claims the main mode reads in these files, 2,212 are not checkable; 2.86% of the checkable ones are
false, against their 5.71%. The published study estimated by reading that 76 of 180 of its missing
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
