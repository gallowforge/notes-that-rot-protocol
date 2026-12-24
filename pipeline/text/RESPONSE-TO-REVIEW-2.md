# Response to review 2

The second review read version 1.1 of the plan, the program and the data already seen. Its author, a language-model agent that had not worked on the study, read the raw records with a reader of its own and fitted the models with code
of its own. Its verdict: minor revision, nothing to collect again, nine changes before the plan is published. All nine are made, and this is version 1.2. No finding was refused. No repository of the main study has been processed.

**In short.** The review was right that one headline rate was wrong by a factor of three because of one label, that several outcomes could still have been decided after seeing them, and that one test could never have been passed. The
description of the main finding changed with it: what the slice shows is that notes are corrected *sooner*, and whether they are corrected *more often* is open.

## The nine changes

### 1. The corrected rate of paths rested on one label

**Accepted.** Section 8.2; `study.py`, `labels.py`; `tests/test_labels.py`.

- *The cause.* Label S070 is a bare file name. A file of that name lay in a subfolder on the day the note was written and still does. In the strict sense the claim was false from the start. The program took it for a claim that had gone
  stale unseen, and it stood for 20,293 claims.
- *The rule, not the label.* Only a claim that was found at the very place the note names when it was written can have been missed when it went stale. This is applied to all claims and all labels alike. {{strict["weak"]}} of the {{strict["all"]}} labelled claims
  still in a note began on a weaker match.
- *The numbers, per 100 claim-months.* Paths: {{est(S.study["decay_corrected"]["path"])}} with the rule, {{est(S.study["decay_corrected"]["path"]["all claims, also those never matched at the named place"])}} without it, {{est(S.study["decay"]["agent/path"]["stale_per_100_claim_months"])}} as counted by the checker. The sentence "may be more
  than twice as high" is gone. In its place: so few labels cannot exclude a higher rate.
- *Does anything else hang on one label?* Every number corrected with labels is now computed without each single label. Two others move by more than a tenth, both about paths: the share false at the latest commit
  ({{v(S.study["one_label_out"]["share false at the latest commit"]["path"]["est"],1,100)}}%, without one label {{v(S.study["one_label_out"]["share false at the latest commit"]["path"]["lowest"],1,100)}}%) and the share false when written ({{v(S.study["one_label_out"]["share false when written"]["path"]["est"],1,100)}}% and {{v(S.study["one_label_out"]["share false when written"]["path"]["lowest"],1,100)}}%). Both are printed with both values and support no statement. Among the rest {{one_label()}}.

### 2 and 3. One rule for "supported", and one program that says it

**Accepted.** Sections 3, 8.1 and 8.8; `verdict.py`; `tests/test_verdict.py`.

- *The rule.* A test is supported if it is significant after the correction for several tests, in the predicted direction where one was predicted. The interval is reported and no longer decides on its own.
- *The program.* `ntr.verdict` joins the test, the rule on single repositories, the label error and the agreement of the two samples. It is the only module that prints "supported" or "not established"; a test searches the others for
  these words. If an input is missing it stops.
- *Made-up data.* A result that one repository decides, a result that only the label error decides, and two samples that contradict each other each come out as not established.
- *Intervals.* The program for the label error now widens its intervals by the same factors as the main analysis. It did not before, as the review noticed.
- *Numbers without a null value* now have a rule too: if one repository or the label error moves the number outside its own interval, it is not established.

### 4. A last day

**Accepted.** Section 4.2; `lastday.py`. The data end on 23 December 2026 (UTC) for every repository, whenever it is processed. Each record carries the day, and the analysis of the main study stops if one differs. The trend has its five quarters and
no sixth. We took 23 December and not 31 December, which the review gave as an example, because the day then lies before the date of the plan: nobody can still act on the data.

### 5. H4 for commands is an estimate

**Accepted.** Sections 3 and 4.6. The review computed the chance of supporting it as 0.00 for every population it tried, because the slice lies on the wrong side of the margin. H2b, the comparison of commands and paths, becomes an estimate as well, see (a)
below. The family now has four tests: H2d, H3a, H3b and H4 for paths. It is corrected with Holm's procedure, as the review proposed, which has no test that makes the others easier by being nearly certain.

### 6. H2d compares two groups, and only one had labels

**Accepted, both ways.** Sections 6 and 8.8; `validation/packet-docs-v1`.

- {{docs["items"]}} path claims of README and CONTRIBUTING files that the pipeline says became false, from {{docs["repositories"]}} repositories already seen, get labels in the same way as the others: two passes, a resolution, and the program without a model. {{docs["status"]}}
- In a computation without these labels, as the one on the slice in this plan, H2d must give the same answer with all errors in the instruction files (E4c) and with all of them in the other files (E4d, new).
- *If the two samples disagree:* when their estimates differ at the 5% level and lie on opposite sides of 1, H2d is not established. On the same side the answer stands, both values are given and no pooled one. The same rule holds for every test. The slice and the
  pilot sample gave {{est(S.corrected_test("H2d"))}} and {{est(P.corrected_test("H2d"))}}; by this rule {{h2d_samples()}}.

### 7. Which labels are used

**Accepted, in the simplest form the review offered.** Section 6. All labels are always added up. The labels of the held-out sample are finished and committed before any result is computed on it. No figure replaces another after a comparison.

### 8. The fresh sample

**Accepted.** Section 4.2; `fullrun.py`. The list of candidates was drawn on 24 December 2026 from answers of GitHub that already lay on the disk. It has 10,801 lines, and its SHA-256 is in the plan. Which of them enter follows from the order of the list and from what GitHub
answers. If a band runs short, a fixed order says which other band fills it; if the list runs out, the sample is smaller. Limits in minutes depend on the machine, so a repository that meets one gets a second attempt alone.

### 9. The public folder

**Accepted.** `record.py`. The checksum file no longer lists itself, and the program that builds the folder copies it elsewhere and runs `sha256sum -c` there. The login name is out of the program; it is read from the machine when the search runs. The search covers names
of the account, home paths, host names and e-mail addresses in every file. The README, the description for the archive and sections 1 and 3 say what the repositories are a sample of. The README also explains the templates in
`pipeline/text/` and why the reviews themselves are not included: they are working papers that quote paths of the machine they were made on. Every finding is repeated here.

## Wanted, although not on that list

**(a) Power as it is.** Section 4.6 prints the reviewer's table beside ours. At the effects seen on the slice the power is, by the review, 0.12 for H2b with the label error, 0.16 for H2d and 0.28 for H3a. Our own figures are similar without the label error; with it they are 0.00 for all three, because we keep the whole spread that the label error adds, also the part that shrinks with more repositories. The plan says plainly that "not shown" is a likely outcome and will not be read as "no effect"; the estimates with
their intervals are then the result. H2b is no test any more: the uncertainty in its label error does not shrink with more repositories, so even an unlimited number could not show a ratio nearer to 1 than about 1.35. H2d and H3a stay
tests, for the reasons given there.

**(b) Corrected sooner, not more often.** Section 7.2. Four periods of grace (none, 7, 30 and 60 days) are the planned description, for all three kinds of claim, and none is reported without the others. On the slice the slope inside repositories goes from {{est(S.slope("path",INSIDE),1,1,True)}} points
a quarter with no grace to {{est(S.slope("path",INSIDE,"60 days"),1,1,True)}} with 60 days. The headline is "corrected sooner" unless the full data show more, and what "more" would be is written down. The section also says that calendar time and the age of a note cannot be told apart inside a repository.

**(c) The slope of +1 in the planted data is chance.** `validation/planted-truth/README.md`. The review drew 1,500 new sets and found +0.03 (standard error 0.04); our own 9,000 give -0.02 (0.02). Closed.

**(d) The forecast.** Section 8.10. Two readers who know nothing of the results answer {{forecast["questions"]}} questions before the run, one of them about the periods of grace.

**The other points of the text.** The label counts in sentences about paths are those of paths alone. The effect of the label error on H2b is stated as something that more repositories do not cure.

## Read by nobody until then: the code that follows a claim through history

The review named three programs that no outsider had read line by line. Their author read them again as somebody who wants to find a fault, and wrote a test for every branch that had none. That is weaker than a second reader. It found:

1. A version claim confirmed by a manifest in a subfolder did not become true again when that manifest was put back.
2. A stale path that came back only at another place counted as restored only if the note happened to be edited.
3. A failed download was read as an empty or absent file. Now it stops the repository, which is read again later.
4. The manifest that had confirmed a claim could drop out of the capped list of manifests that are read.
5. When several claims about one target left a note and one of them came up in another note in the same commit, the one that went on was picked in the order of a Python set. That order changes from one process to the next, and the claim picked was not
   always the one that says exactly the same.
6. Very large repositories are cut at a date. Git adds the time of day of the run to a bare date, so two runs cut at slightly different commits.
7. The program for the fresh sample had never been used. It did not check every condition for repositories found by code search, could have taken a renamed repository twice, and would have sent new queries.
8. Four repositories of the pilot sample stood in the draw of the cohort under another spelling and would have counted as unseen.

*Known and left as it is:* a path that moved and is followed to its new place stays true there as long as it stands there, even if a look-up from the note alone would no longer find it. That is so for 8 of the 30,250 claims still true at the latest commit in the slice, and for 2 of 13,041 in the pilot sample.

Faults 5 and 6 did not show in reading. They showed when two readings of the same repositories were compared claim by claim. The slice and the pilot sample were processed again from the start with all of these repaired, up to the same commit as before. Before the last two repairs 334 of them had already been read once more. Compared with the final reading, those not cut at a date differ in nothing but the time the program took and a few claims in the four repositories that fault 5 touches.

## What moved

Claim by claim, old reading against new:

| | Slice | Pilot sample |
|---|---|---|
| repositories | 500 | 215 |
| claims found in both readings | 54,831 | 29,803 |
| of these with any difference | 54 | 19 |
| counted claims that went stale and were later repaired in another way than recorded, or at another time | 4 | 1 |
| claims whose first commit or line differs, so that they stand in only one of the readings (old and new together) | 214 | 536 |

The last row comes almost entirely from repositories that are cut at a date (fault 6): three in the slice, two in the pilot sample. The rest are pairs of equal claims (fault 5). The other differences concern the direct look-up at the latest commit, claims
that enter no rate because they were not true when written, and, in the pilot sample, one pair of claims that changed places. No claim in both readings changed whether it went stale.

Two results count as less robust than before, the corrected share of false commands and the share of stale paths repaired. For both the reason is choice S1, which keeps 50 claims of a kind per repository at random: the draw goes by the order of the claims in the record, and that order changed in nearly every repository (fault 5 had left it to chance; it is fixed now).

The new list of the cohort does not matter here: these are the repositories seen before. Everything the plan prints about them is computed again from these records.

| | Version 1.1 | Now |
|---|---|---|
| claims followed, slice: path, command, version | 28,920, 4,813, 662 | {{S.claims("path")}}, {{S.claims("command")}}, {{S.claims("version")}} |
| of these gone stale, slice | 527, 95, 126 | {{S.stale("path")}}, {{S.stale("command")}}, {{S.stale("version")}} |
| gone stale per 100 claim-months in 2026, path, slice | 0.29 (0.23 to 0.36) | {{est(S.rate("path"))}} |
| gone stale per 100 claim-months in 2026, command, slice | 0.26 (0.13 to 0.41) | {{est(S.rate("command"))}} |
| gone stale per 100 claim-months in 2026, version, slice | 3.36 (2.57 to 4.24) | {{est(S.rate("version"))}} |
| paths not corrected in the same commit, by quarter, %, slice | 64, 56, 31, 28, 13 | {{v(S.left("path","2025Q4"),0,100)}}, {{v(S.left("path","2026Q1"),0,100)}}, {{v(S.left("path","2026Q2"),0,100)}}, {{v(S.left("path","2026Q3"),0,100)}}, {{v(S.left("path","2026Q4"),0,100)}} |
| their slope, points a quarter, slice | -12.6 (-16.3 to -8.9) | {{est(S.slope("path"),1,1,True)}} |
| the same inside repositories, slice | -11.8 (-16.9 to -6.7) | {{est(S.slope("path",INSIDE),1,1,True)}} |
| stale claims repaired, path, %, slice | 62 (53 to 70) | {{est(S.repaired("path"),0,100)}} |
| stale claims repaired, command, %, slice | 68 (50 to 86) | {{est(S.repaired("command"),0,100)}} |
| stale claims repaired, version, %, slice | 48 (37 to 60) | {{est(S.repaired("version"),0,100)}} |
| H2d, slice | 1.15 (0.74 to 1.77) | {{est(S.corrected_test("H2d"))}} |
| H3a, slice | 1.20 (0.74 to 1.94) | {{est(S.corrected_test("H3a"))}} |
| H3b, slice | 0.59 (0.38 to 0.93) | {{est(S.corrected_test("H3b"))}} |
| H4, paths, by use, slice | +0.004 (-0.007 to +0.028) | {{est(S.h4("path"),3,1,True)}} |
| H4, paths, by repository, slice | -0.092 (-0.106 to -0.079) | {{est(S.h4("path","repository"),3,1,True)}} |
| results that hold under every choice of section 8.6, slice | 16 of 30 | {{robust}} of {{len(sens["results"])}} |
| recall of a 30-day time-to-live, paths, by use and by repository, slice | 0.86 / 0.62 | {{S.two("path","ttl-30d","recall")}} |
| claims followed, pilot sample: path, command, version | 12,577, 1,543, 286 | {{P.claims("path")}}, {{P.claims("command")}}, {{P.claims("version")}} |
| of these gone stale, pilot sample | 277, 27, 52 | {{P.stale("path")}}, {{P.stale("command")}}, {{P.stale("version")}} |
| gone stale per 100 claim-months in 2026, path, pilot sample | 0.68 (0.37 to 0.95) | {{est(P.rate("path"))}} |
| gone stale per 100 claim-months in 2026, command, pilot sample | 0.37 (0.15 to 0.70) | {{est(P.rate("command"))}} |
| gone stale per 100 claim-months in 2026, version, pilot sample | 4.65 (3.06 to 6.22) | {{est(P.rate("version"))}} |
| paths not corrected in the same commit, by quarter, %, pilot sample | 69, 48, 54, 38, 10 | {{v(P.left("path","2025Q4"),0,100)}}, {{v(P.left("path","2026Q1"),0,100)}}, {{v(P.left("path","2026Q2"),0,100)}}, {{v(P.left("path","2026Q3"),0,100)}}, {{v(P.left("path","2026Q4"),0,100)}} |
| their slope, points a quarter, pilot sample | -14.2 (-20.5 to -7.8) | {{est(P.slope("path"),1,1,True)}} |
| the same inside repositories, pilot sample | -17.7 (-24.8 to -10.5) | {{est(P.slope("path",INSIDE),1,1,True)}} |
| stale claims repaired, path, %, pilot sample | 57 (36 to 71) | {{est(P.repaired("path"),0,100)}} |
| stale claims repaired, command, %, pilot sample | 93 (77 to 100) | {{est(P.repaired("command"),0,100)}} |
| stale claims repaired, version, %, pilot sample | 42 (21 to 66) | {{est(P.repaired("version"),0,100)}} |
| H2d, pilot sample | 2.05 (1.10 to 3.81) | {{est(P.corrected_test("H2d"))}} |
| H4, paths, by use, pilot sample | +0.014 (+0.005 to +0.027) | {{est(P.h4("path"),3,1,True)}} |
| H4, paths, by repository, pilot sample | -0.014 (-0.037 to +0.010) | {{est(P.h4("path","repository"),3,1,True)}} |
| recall of a 30-day time-to-live, paths, by use and by repository, pilot sample | 0.74 / 0.47 | {{P.two("path","ttl-30d","recall")}} |

## Still open

- No second reader has gone through the ten files for the recall. If that is not done, recall rests on one reading and the paper says so.
- "Corrected at once" was not labelled in two passes. The program without a model contradicts it in 25 of the 1,335 cases it could settle (the reviewer's count).
- Nobody outside has read `history.py` and `check.py` line by line.
