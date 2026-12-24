# Response to review 1

The review read version 1.0 of the protocol together with the pipeline and the output of the calibration
slice. Its verdict was "ready after named fixes": nine blocking findings and thirteen smaller ones. This
file has one entry per finding: what changed, where, and what did not. Numbers are from the calibration
slice, processed again after the changes (grammar 1.1, history rules 2), unless another source is named.

While acting on the review a further defect of our own was found and fixed; it is described at the end.

**In short.** All nine blocking findings are accepted. Eight are closed. Of B9 one part remains, which is
not ours to do alone: putting the prepared public copy online. No claim of the review was found to be wrong;
in two places (B2) we went a different way than it proposed, and the entry says why.

## Blocking findings

### B1. The rate falls after the scan date

**Accepted.** `PROTOCOL.md`, sections 7.2, 8.3 and 8.4; `period.py`; `validation/period-check/`.

The drop is real in the data and most of it is not about how often claims break. All figures are for path
claims in the cohort, per 100 claim-months, before and after the scan date:

| | before | after |
|---|---|---|
| gone stale | 0.68 (0.48 to 0.92) | 0.20 (0.15 to 0.26) |
| breaking changes in notes that live on | 1.08 | 0.88 |
| of these, left stale | 63% (52 to 73) | 23% (18 to 29) |

The three explanations the review named:

1. **Selection by the scan date: not sufficient.** There is no step at that date; the share left stale falls
   quarter by quarter (64, 56, 31, 28, 13%). Inside the same repositories it changes by -32 (-45 to -18) points (55
   repositories). The pilot sample, which has no scan date, falls as well (69, 48, 54, 38, 10%). As a
   slope with claim age in the model that is -14 points per quarter, and -18 (-25 to -11) inside the same
   repositories; leaving out any single repository gives -19 to -14. An earlier version of this entry used a
   weaker comparison, the mean change per repository after June, and said that the
   pilot sample did not confirm the finding. With the better comparison it does.
   This is about path claims. For commands the slope inside repositories is -26 (-38 to -15) on the slice; for versions it is -5.2 (-17.2 to +6.7) and contains
   zero, so for versions we do not say that the share fell.
2. **Right-censoring: no.** An event is dated at the commit that breaks the claim. Nothing is pending.
3. **Detector asymmetry: not enough to explain it.** The checker does call some moved targets true, and does
   so more often after the scan (87 against 37 cases). Counting them all as stale gives 0.78 and 0.27.

4. **Made by the method itself: no** (added later). On synthetic repositories with a constant share the pipeline shows no
   slope, and when the dates of the breaking commits are shuffled inside the real repositories the slope goes to zero
   (protocol, section 8.7).

**The cause is not known**, and the protocol says so in those words. We found no trace that commits by coding
agents explain it. What changed in the plan: calendar quarter is in every model, the headline rate is the mean
of the four quarters of 2026 and is never shown without them, and the split at the scan date is reported.

### B2. Confirmatory tests of RQ4 are circular or already answered

**Accepted.** `PROTOCOL.md`, sections 2, 3, 7.4 and 8.5; `study.py`, `confirm()`.

- The family of confirmatory tests went from fifteen to six: H2b, H2d, H3a, H3b, and H4 for path and for command claims. (Since version 1.2 it has four: H2b and H4 for
  commands are estimates, see `RESPONSE-TO-REVIEW-2.md`.)
- H2a, H2c, H4b and H4c are now replications: estimates with intervals, no test. So is H4a. The review
  proposed to keep its open half, the difference in false alarms. We did not, because the slice has
  answered that too: for path claims the structural touch flag raises
  a false alarm at 23% of uses, age limits of 30 and 90 days at 79% and 52%.
- Section 2 lists every result the slice had already given, with its number.
- A new main hypothesis for RQ4. The review suggested "a check every 50 commits misses no more than the
  combined policy plus a margin". We computed it before adopting it, and the slice answers it: recall
  on path claims is 0.95 by use and 0.66 by repository, against 1 for the combined policy. We therefore chose a question the slice leaves open: whether re-checking after a structural
  change costs at most a negligible amount more (0.02 checks per use) than re-checking every seven
  days, in both weightings. On path claims the difference is +0.004 (-0.007 to +0.028) by use and -0.092 by
  repository on the slice, and +0.014 (+0.005 to +0.027) and -0.014 on the pilot sample. For commands the estimates on
  the slice are +0.0377 (+0.0195 to +0.0625) and -0.019 (-0.038 to -0.001). An earlier version of this entry said that this settles the
  question and left commands out. The interval by use contains the margin, so it does not, and commands are tested as well (`RESPONSE-TO-RECOUNT.md`).
- One line per hypothesis says what a null result would mean (smaller finding 10).

### B3. Replay results rest on a handful of repositories

**Accepted.** `PROTOCOL.md`, sections 3, 7.4, 8.1 and 8.5; `study.py`, `repo_mean`, `concentration`.

Every RQ4 number is now given by use and by repository, both primary, with the effective number of
repositories and the share of the largest one beside it. If the two disagree, that is the stated
conclusion and neither is called the main one. The same pair is given for the rates and the shares of RQ2
and RQ3. For a rate, each claim weighs one over the number of claims of its repository; the plain mean of
repositories' own rates was tried and is unusable, because a repository with one short-lived claim can have
a rate of thousands. The effective number of repositories behind the stale uses is 10 for paths, 5 for commands
and 21 for versions; the largest holds 23, 38 and 10%.

### B4. Notes that move or shrink

**Accepted, all three parts.** `history.py`, `head.py`, `policy.py`, seven new tests; `PROTOCOL.md`,
sections 4.1 and 5.5; `GRAMMAR.md`, section 5.8. The rules for following notes have their own version
number, now 2, and every program that reads the output refuses other versions. The grammar stays at 1.1
because what counts as a claim did not change.

1. A note cut below 200 bytes for good ends at that commit, like a deleted one.
2. A claim that leaves one note and appears in another in the same commit is one life: introduction,
   state and exposure continue. If the other note already made the claim, the copy that left is censored.
3. One cap of 60 for living and for ended files. Renames are checked against every living file.

On the slice 283 ended files are now followed, 80 of them cut to a pointer or replaced by a link. 1,989
claims moved to another note, and 524 left a note while another still made them.

### B5. Missed staleness is never measured

**Accepted.** `packet.py`, `validate.py`, `CODEBOOK.md` sections 1, 2.3 and 4; `PROTOCOL.md`, section 6.

- A third sheet of 125 items: 100 claims the pipeline still calls true at the latest commit (40 path, 30
  command, 30 version), drawn more often where a miss is likelier (found only at another place; target or
  manifest changed since), and 25 it calls false, mixed in so that the sheet does not give the answer away.
- The weighted share missed is printed beside every rate of RQ2 and every recall of RQ4.
- Codebook and checker still differ on purpose: the codebook is the stricter one. A new column,
  `elsewhere`, records when a claim is false only because the thing is at another place, so the mismatch
  is a line of its own. Two sensitivity analyses bound it from the data: S6 (exact matches only) and S16
  (a claim found only elsewhere counts as stale). S16 raises the 2026 rate from
  0.29 to 0.37 for paths and from 0.26 to 0.32 for commands; versions do not change.

### B6. Who does the labelling

**Accepted.** `PROTOCOL.md`, section 6; `PILOT.md`; the packet's `README.md` and `CODEBOOK.md`;
`validation/recall-v1` and `recall-v2`.

- Both passes are made by language models, and the protocol now says which: the first by the one that built
  the pipeline, the second by a separate one that has seen nothing of the project. The words are "model
  labels" and "agreement between two model passes".
- `PILOT.md` no longer says that a person made its checks. They were made by the same language model that
  built the pipeline. The pilot figure was redrawn because its legend said otherwise.
- A check of 100 items by the author was prepared at first and then dropped (`DEVIATIONS.md`). The paper says in its abstract that the labels were
  made by language models and that no label was checked one by one by a person. In its place a separate program settles what the files alone decide (`PROTOCOL.md`, section 6).

### B7. The false share is diluted by claims that cannot be false

**Accepted.** `study.py`, `bare_name()`; `PROTOCOL.md`, sections 5.1 and 7.1. Bare file names are out of
the denominator of RQ1 and of the share false when written; both versions are printed. They stay in the
decay analysis. The share of path claims that the checker flags at the latest commit is 4.8% (3.0% with bare names),
the share it flags when written 4.6% (3.0%). These are raw readings. Corrected with the
labels, which came later, the first is 7.1 (3.4 to 22.8)%, too uncertain to be stated as a result (`PROTOCOL.md`, section 8.2).

### B8. Corrections made in the breaking commit

**Accepted.** `study.py`, `corrected_rate`; `PROTOCOL.md`, sections 5.5, 7.3 and 8.4; `CALIBRATION.md`,
section 3.

- "Breaking changes" are an outcome of RQ3 of their own: corrected at once, or left stale, by kind and
  quarter, per claim, per commit and per repository.
- The flag now requires the check to say *false* at the breaking commit; it used to fire on "not
  checkable" as well. A claim whose whole note ended in the breaking commit is a third case, counted apart:
  722 of the 922 such path claims came from one repository that removed its packages.
- "58% against 61%" is withdrawn in `PILOT.md`, with a dated correction. In the published table 706 of 1,151 stale claims were fixed, 61% of
  those in the breaking commit. On the slice, projects correct 67% of breaking changes to path claims at once, 52%
  for commands, 40% for versions; of the claims left stale, 62, 68 and 48% are repaired later.

### B9. Not yet a pre-registration, missing prior work, undeclared interest

- **Public date.** Prepared, not done. `python -m ntr.record` builds a folder ready for a public
  archive, with a licence, metadata and hashes of the files that have to stay back until the second
  labelling pass is finished. Until a public copy exists the document calls itself an analysis plan.
- **Prior work.** All five papers are cited in section 1, after opening each record on arXiv and reading its
  abstract; the full texts were not read. The difference is stated: they test mechanisms on generated or
  constructed drift, this study measures the natural history.
- **Interest.** Declared in sections 7.4 and 10: the author maintains Holdfast, which is built on one of
  the compared policies.

## Smaller findings

1. **Planned but not built.** Built and run on the slice: the corrected share at the latest commit, the
   model inside repositories, hazard ratios by age band, restricted mean time, both variants of S5, S11
   and S12. `study.py --variants` repeats the whole analysis, models included, for each variant, and one figure
   shows every headline result under all of them (section 8.9).
2. **Who is left out.** Stated in section 4.2; cohort estimates after the scan date are given separately.
3. **Copies.** Rates with all copies kept are part of S3.
4. **H2c.** Restricted to claims with 180 days of possible follow-up, calendar quarter in the model.
5. **Comparing kinds compares rules.** Stated in section 8.3; the comparison is repeated on exact matches.
6. **Versions.** The share that is not checkable stands beside every version figure.
7. **Negations and "create X".** Not corrected, because the grammar is frozen; named in section 6 as known
   errors of the share false when written.
8. **What counts as a use.** The agent-commit definition stands in the same table as the main one.
9. **25 pilot repositories in the cohort.** Stated in section 4.5. Since then the rule is stricter: no repository
   of the slice or the pilot sample counts in any main result, descriptive ones included.
10. **What a null means.** One line per hypothesis in section 3.
11. **Cox model.** Replaced as the main model by a piecewise one with calendar quarter; kept as a check. The
    fallback is named in section 8.3.
12. **Recall.** Measured again on forty files not used to correct the grammar: 86% of path claims, 66% of
    command claims, 45% of version claims. A second reading of ten files is planned for the separate
    labeller and is **not done**.
13. **Gap to the published rate.** Accounted for step by step in `CALIBRATION.md`, section 3.

**Open tokens.** All filled. `POWER` and `C_SECTION` are written and wait for the second review.
The sample is now 4,000 repositories, not 9,000: the smallest size that meets five stated precision
criteria (section 4.6). The table of precision against size is in the protocol.

## Found while acting on the review

**A defect in the lookup of folders.** When git is asked for a folder and for something inside it in one call,
it leaves the folder out of the answer. The checker then fell back to a looser match and still found the folder,
so claims going stale were not affected. But the mark "found only at another place" was wrong for about 780 claims
on 361 repositories, and a target that came back could be missed. After the fix the slice has 124 such marks.
The faster lookup was compared with a full listing of every tree for 4,414 claims on 70 repositories: no
difference. The slice and the pilot sample were both processed again from the start; no output of the defective
version is used.

**The size of the full run.** The first calculation gave 3,000 repositories. It used the slice alone. With the
pilot sample's own numbers mixed in, the test of H4 for paths would have a power of 0.75 by use, so the size was raised
to 4,000 (0.88), and the rule for extending the sample afterwards was dropped.

**Standard errors that are too small.** A control added after the review splits the repositories at random and compares
the halves. On the slice the halves differ "significantly" in 6.0% of the splits, close to the 5% they should; in the
pilot sample in 16.2%, because few repositories hold most of the events. The errors of all hazard ratios, and of the numbers
pooled by use, are therefore corrected by a factor measured on the same data (protocol, section 8.7). This makes the
confirmatory tests harder to pass.
