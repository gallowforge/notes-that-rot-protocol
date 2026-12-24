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
| gone stale | {{v(S.cell("path","before the scan")["stale_per_100_claim_months"])}} ({{ci(S.cell("path","before the scan")["stale_ci"])}}) | {{v(S.cell("path","after the scan")["stale_per_100_claim_months"])}} ({{ci(S.cell("path","after the scan")["stale_ci"])}}) |
| breaking changes in notes that live on | {{v(S.cell("path","before the scan")["breaking_per_100_claim_months"])}} | {{v(S.cell("path","after the scan")["breaking_per_100_claim_months"])}} |
| of these, left stale | {{v(S.cell("path","before the scan")["share_left_stale"],0,100)}}% ({{ci(S.cell("path","before the scan"),0,100)}}) | {{v(S.cell("path","after the scan")["share_left_stale"],0,100)}}% ({{ci(S.cell("path","after the scan"),0,100)}}) |

The three explanations the review named:

1. **Selection by the scan date: not sufficient.** There is no step at that date; the share left stale falls
   quarter by quarter ({{", ".join(v(S.left("path",q),0,100) for q in ("2025Q4","2026Q1","2026Q2","2026Q3","2026Q4"))}}%). Inside the same repositories it changes by {{est(S.cell("path","inside repositories, after minus before"),0,100,True)}} points ({{S.cell("path","inside repositories, after minus before")["repositories"]}}
   repositories). The pilot sample, which has no scan date, falls as well ({{", ".join(v(P.left("path",q),0,100) for q in ("2025Q4","2026Q1","2026Q2","2026Q3","2026Q4"))}}%). As a
   slope with claim age in the model that is {{v(P.slope("path")["points_per_quarter"],0,1,True)}} points per quarter, and {{est(P.slope("path",INSIDE),0,1,True)}} inside the same
   repositories; leaving out any single repository gives {{v(P.without("RQ3 slope of the share left stale, points per quarter, path, inside repositories")["lowest"],0,1,True)}} to {{v(P.without("RQ3 slope of the share left stale, points per quarter, path, inside repositories")["highest"],0,1,True)}}. An earlier version of this entry used a
   weaker comparison, the mean change per repository after June, and said that the
   pilot sample did not confirm the finding. With the better comparison it does.
   This is about path claims. For commands the slope inside repositories is {{est(S.slope("command",INSIDE),0,1,True)}} on the slice; for versions it is {{est(S.slope("version",INSIDE),1,1,True)}} and contains
   zero, so for versions we do not say that the share fell.
2. **Right-censoring: no.** An event is dated at the commit that breaks the claim. Nothing is pending.
3. **Detector asymmetry: not enough to explain it.** The checker does call some moved targets true, and does
   so more often after the scan ({{S.cell("path","after the scan")["found_only_elsewhere"]}} against {{S.cell("path","before the scan")["found_only_elsewhere"]}} cases). Counting them all as stale gives {{v(S.cell("path","before the scan")["stale_or_only_elsewhere_per_100_claim_months"])}} and {{v(S.cell("path","after the scan")["stale_or_only_elsewhere_per_100_claim_months"])}}.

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
  a false alarm at {{v(S.pol("path","touched-struct","false_alarm_rate")["est"],0,100)}}% of uses, age limits of 30 and 90 days at {{v(S.pol("path","age>30d","false_alarm_rate")["est"],0,100)}}% and {{v(S.pol("path","age>90d","false_alarm_rate")["est"],0,100)}}%.
- Section 2 lists every result the slice had already given, with its number.
- A new main hypothesis for RQ4. The review suggested "a check every 50 commits misses no more than the
  combined policy plus a margin". We computed it before adopting it, and the slice answers it: recall
  on path claims is {{v(S.pol("path","every-50-commits","recall")["est"])}} by use and {{v(S.pol("path","every-50-commits","recall","repository")["est"])}} by repository, against 1 for the combined policy. We therefore chose a question the slice leaves open: whether re-checking after a structural
  change costs at most a negligible amount more (0.02 checks per use) than re-checking every seven
  days, in both weightings. On path claims the difference is {{est(S.h4("path"),3,1,True)}} by use and {{v(S.h4("path","repository")["est"],3,1,True)}} by
  repository on the slice, and {{est(P.h4("path"),3,1,True)}} and {{v(P.h4("path","repository")["est"],3,1,True)}} on the pilot sample. For commands the estimates on
  the slice are {{est(S.h4("command"),4,1,True)}} and {{est(S.h4("command","repository"),3,1,True)}}. An earlier version of this entry said that this settles the
  question and left commands out. The interval by use contains the margin, so it does not, and commands are tested as well (`RESPONSE-TO-RECOUNT.md`).
- One line per hypothesis says what a null result would mean (smaller finding 10).

### B3. Replay results rest on a handful of repositories

**Accepted.** `PROTOCOL.md`, sections 3, 7.4, 8.1 and 8.5; `study.py`, `repo_mean`, `concentration`.

Every RQ4 number is now given by use and by repository, both primary, with the effective number of
repositories and the share of the largest one beside it. If the two disagree, that is the stated
conclusion and neither is called the main one. The same pair is given for the rates and the shares of RQ2
and RQ3. For a rate, each claim weighs one over the number of claims of its repository; the plain mean of
repositories' own rates was tried and is unusable, because a repository with one short-lived claim can have
a rate of thousands. The effective number of repositories behind the stale uses is {{v(S.table("path")["stale_use_concentration"]["effective_repositories"],0)}} for paths, {{v(S.table("command")["stale_use_concentration"]["effective_repositories"],0)}} for commands
and {{v(S.table("version")["stale_use_concentration"]["effective_repositories"],0)}} for versions; the largest holds {{v(S.table("path")["stale_use_concentration"]["largest_share"],0,100)}}, {{v(S.table("command")["stale_use_concentration"]["largest_share"],0,100)}} and {{v(S.table("version")["stale_use_concentration"]["largest_share"],0,100)}}%.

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
  {{v(S.rate("path")["est"])}} to {{v(s16["path"]["est"])}} for paths and from {{v(S.rate("command")["est"])}} to {{v(s16["command"]["est"])}} for commands; versions do not change.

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
decay analysis. The share of path claims that the checker flags at the latest commit is {{v(S.false("path")["est"],1,100)}}% ({{v(S.study["head"]["agent/path"]["with_bare_names"]["est"],1,100)}}% with bare names),
the share it flags when written {{v(S.study["born"]["agent/path"]["flagged_false_of_checkable"]["est"],1,100)}}% ({{v(S.study["born"]["agent/path"]["with_bare_names"]["est"],1,100)}}%). These are raw readings. Corrected with the
labels, which came later, the first is {{est(S.real_false("path"),1,100)}}%, too uncertain to be stated as a result (`PROTOCOL.md`, section 8.2).

### B8. Corrections made in the breaking commit

**Accepted.** `study.py`, `corrected_rate`; `PROTOCOL.md`, sections 5.5, 7.3 and 8.4; `CALIBRATION.md`,
section 3.

- "Breaking changes" are an outcome of RQ3 of their own: corrected at once, or left stale, by kind and
  quarter, per claim, per commit and per repository.
- The flag now requires the check to say *false* at the breaking commit; it used to fire on "not
  checkable" as well. A claim whose whole note ended in the breaking commit is a third case, counted apart:
  {{S.cell("path","the note ended in the breaking commit")["largest_repository"]}} of the {{S.cell("path","the note ended in the breaking commit")["claims"]}} such path claims came from one repository that removed its packages.
- "58% against 61%" is withdrawn in `PILOT.md`, with a dated correction. In the published table 706 of 1,151 stale claims were fixed, 61% of
  those in the breaking commit. On the slice, projects correct {{v(S.study["breaking_changes"]["agent/path"]["all"]["share_corrected_at_once"]["est"],0,100)}}% of breaking changes to path claims at once, {{v(S.study["breaking_changes"]["agent/command"]["all"]["share_corrected_at_once"]["est"],0,100)}}%
  for commands, {{v(S.study["breaking_changes"]["agent/version"]["all"]["share_corrected_at_once"]["est"],0,100)}}% for versions; of the claims left stale, {{v(S.repaired("path")["est"],0,100)}}, {{v(S.repaired("command")["est"],0,100)}} and {{v(S.repaired("version")["est"],0,100)}}% are repaired later.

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
pilot sample's own numbers mixed in, the test of H4 for paths would have a power of {{v(power_h4["by use"]["3000"])}} by use, so the size was raised
to 4,000 ({{v(power_h4["by use"]["4000"])}}), and the rule for extending the sample afterwards was dropped.

**Standard errors that are too small.** A control added after the review splits the repositories at random and compares
the halves. On the slice the halves differ "significantly" in {{v(S.splits("N3"),1,100)}}% of the splits, close to the 5% they should; in the
pilot sample in {{v(P.splits("N3"),1,100)}}%, because few repositories hold most of the events. The errors of all hazard ratios, and of the numbers
pooled by use, are therefore corrected by a factor measured on the same data (protocol, section 8.7). This makes the
confirmatory tests harder to pass.
