# Planted truth: the whole pipeline on repositories whose answer is known

72 synthetic data sets of 100 repositories each. Every repository is a real git history, written by a generator (`pipeline/src/ntr/planted.py`): notes that make
path, command and version claims; targets that disappear at known times; notes corrected in the breaking commit or left stale; later repairs; claims added late;
renamed and deleted notes; merge commits; clones cut by date. The histories go through the same clone, history walk, replay and final tables as a studied repository. Only
the download is replaced by a local clone. The truth is kept apart as a table of times, and every use of every claim is counted by a separate, slow walk.

Made with `python -m ntr.planted_report`; the results are in `results.json` with a hash of the program files they belong to. A test fails if one of these files changes
afterwards, or if a rule other than R3 is broken (`pipeline/tests/test_planted.py`). Other tests falsify a result on purpose and check that the judge rejects it.

## The five plans

| Plan | What is planted | Data sets |
|---|---|---|
| effects | versions break ten times as often as paths, claims in their first 30 days 2.5 times as often as later, documents twice as often as notes, commands are repaired twice as fast | 12 |
| nothing | no difference of any kind | 18 |
| flat share | half of the breaking changes left stale in every quarter, while claims and repositories keep entering and the hazard falls with claim age | 18 |
| falling share | the share left stale falls from 65% to 15% | 12 |
| age effect only | young claims are left stale more often, in every quarter alike | 12 |

## The rules and what came out

The rules were written before the data sets were made and stand at the top of `pipeline/src/ntr/planted_report.py`.

| Rule | Limit | Result | |
|---|---|---|---|
| R1 every claim, every replay number, every total | all equal | 736,884 of 736,884 claims have the planted outcome and times; 783,825 of 783,825 replay numbers equal; 4,248 of 4,248 totals of the final tables equal | passed |
| R2 planted ratios and rates come back | mean within 10% or three standard errors; at least 85% of the intervals contain the planted value | 50 of 50 planted values recovered; 720 of 768 intervals (94%) contain the planted value | passed |
| R3 nothing planted, nothing found | at most 10% of the tests below 0.05; at most 10% of the sets with a discovery | 23 of 392 tests of a true null have p < 0.05 (5.9%); 2 of 18 data sets without any effect have a significant test after the correction for several tests | **failed** |
| R4 a constant share gives no slope | mean within 1 point per quarter; no set shows half the real slope | path claims, crude: mean slope +0.98 points per quarter over 18 data sets, from -2.8 to +3.5 | passed |
| R4 the same without any effect | as above | path claims, crude: mean slope +0.68 points per quarter over 18 data sets, from -2.3 to +5.8 | passed |
| R5 a planted fall comes back | every quarter within 5 points | path claims, planted / recovered: 2025Q4 65/65%, 2026Q1 55/55%, 2026Q2 40/40%, 2026Q3 30/31%, 2026Q4 15/16% | passed |
| R6 an age effect is not taken for a trend | mean within 1.5 points of zero with claim age in the model | path claims, adjusted for claim age: mean slope +0.10 points per quarter over 12 data sets, from -2.5 to +3.2; without the age adjustment -1.92 | passed |

**R3 failed, and what was done about it.** 23 of 392 tests of a true null have p < 0.05 (5.9%); 2 of 18 data sets without any effect have a significant test after the correction for several tests. In the run before this one it was 1 of 18, with the same p-values: the family of confirmatory tests had since been cut from six to four, Holm's thresholds became less strict, and a second set,
with p = 0.012 for the repair of commands against paths, fell under them. The rule itself is too weak to judge by: a procedure that errs in exactly 5% of all sets breaks it in 23% of all trials of 18 sets. The limit was left at 10%, and the number of sets was raised. That was
written down before it was computed (`DEVIATIONS.md`). The three tests were computed on 5,000 new data sets without any effect, by the study's own functions from the claims as they were drawn (`false_alarms.py` in this folder; on the 18 sets here it gives nearly the p-values of the full
pipeline, and the same two sets).

| Data sets | Number | With a significant test | Share (95% interval) |
|---|---|---|---|
| all | 5,000 | 263 | 5.3% (4.7 to 5.9) |
| those with enough events for all three tests | 3,455 | 239 | 6.9% (6.1 to 7.8) |

Holm's procedure promises at most 5%. With 100 repositories per set the family errs a little more often than that, and less often than the limit. Errors computed by repository are known to be a little too small when repositories are few, and the full run has 40 times as many; whether the excess is gone there was not computed.

**R4 passed narrowly.** With a constant share the mean slope is +0.98 points per quarter, with a standard error of 0.46, against a limit of 1. The rule in the program tests the plain slope.
The main model of the study has claim age in it, and there the mean is +1.03 (standard error 0.52), a little over the limit had the rule named that model. A small slope of about one point cannot be ruled out. It points up,
while the slope on the real slice is -13 (-16 to -9), so it could hide part of a fall but not make one. It is chance: computed from the planted truth alone, without the pipeline, the data sets with a constant share give the same slopes to the last digit, and 9,000 new data sets of the same plan (`flat_slope.py` in this folder) have a mean slope of -0.02 (standard error 0.02). A mean of 18 sets lies this far from zero in 1.8% of the cases. The second reviewer found +0.03 (0.04) with 1,500 sets and a program of their own. It is not in how histories are read, since every claim has its planted outcome (R1).

The falling share left stale is the most surprising result of the data already seen. R4 is the test that the method cannot make such a fall by itself: not through the end of the observation, not through
the short follow-up of late quarters, not because late claims are younger.

## A flat share with errors put in

Could errors of the checker make a fall? In the data sets with a flat share, corrected changes were turned into false "left stale" reports on purpose. In the first quarter so many percent
of the reported stale claims are wrong, falling evenly to none in the fifth. This was added after the labels of the real data were known, and has no rule to pass or fail. The slope of the share left
stale for path claims, in points per quarter, mean over the data sets:

| Wrong in the first quarter | plain | with claim age | inside repositories |
|---|---|---|---|
| 10% | -0.3 | -0.2 | -0.6 |
| 20% | -2.0 | -2.0 | -2.2 |
| 30% | -4.2 | -4.1 | -4.2 |
| 40% | -6.9 | -6.7 | -6.9 |
| 50% | -10.7 | -10.7 | -10.9 |

The slope seen on the slice is -13 (-16 to -9) with claim age in the model. The labels put the error for paths at no more than 30%, and it does not fall over time (`PROTOCOL.md`, section 8.4).

## The main ratios

| Plan and number | Planted | Mean estimate | Intervals that contain it |
|---|---|---|---|
| effects: hazard ratio, version against path | 10.00 | 9.34 | 10 of 12 |
| effects: hazard ratio, README against note, path | 2.00 | 1.93 | 12 of 12 |
| effects: hazard ratio, first 30 days against days 31 to 180, path | 2.50 | 2.50 | 10 of 10 |
| effects: hazard ratio of repair, command against path | 2.00 | 1.94 | 12 of 12 |
| effects: share corrected in the breaking commit, path | 0.50 | 0.50 | 11 of 12 |
| nothing: hazard ratio, version against path | 1.00 | 0.96 | 18 of 18 |
| nothing: share corrected in the breaking commit, path | 0.50 | 0.49 | 16 of 18 |
| flat share: share corrected in the breaking commit, path | 0.50 | 0.49 | 16 of 18 |

All 50 rows are in `results.json`.

## What was changed on the way

- A first trial of five sets found a fault in the *generator*: it could write the word "todo" beside a claim, and the grammar rightly does not count such a line. The word is no longer
  written.
- The numbers of data sets per plan were raised after that trial, before the recorded run. The rules were not changed.
- A first recorded run was stopped after 18 of 72 sets. All 18 were exact in R1. It was stopped because the second computation of the results (`RESPONSE-TO-RECOUNT.md`) led to changes in the analysis code, and a
  result belongs to exactly one state of the code. The run reported here is a new one, of the final code.
- A second trial of five sets was stopped after four, all exact in R1. It was not slow, it hung: the program handed out all sets at once and its workers were not replaced. The runner was changed, not the
  data or the rules.

## What this does not show

The generator and the pipeline were written by the same language model. The generator does not use the pipeline's rules, but a wrong idea shared by both would not be seen. The synthetic notes are simple:
they test the counting and the statistics, not whether real notes are read correctly. That is the task of the labelled sample and of the comparison with a published table.
