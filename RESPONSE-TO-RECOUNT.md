# Response to the second computation

A second program was written from the data dictionary and the plan by another language-model agent, which had not opened the first program. It was not blind to the results,
because the plan prints them; its program and its results were committed before anything was compared. The author directed and supervised both.
It computed the main results again from the raw records. It used the records of the calibration slice and of the pilot sample as they stood at commit `8f1346f`; a copy of
that state is kept.

**Result.** 101 of the 102 numbers of section 2 agreed to rounding, and 28 of 29 intervals within 5% of their width. All counts of
claims and events on the slice were the same.

**What that shows and what not.** The text and the program say the same thing. It does not show that the definitions are good or that the raw
records are right: both computations used them. The planted repositories (`validation/planted-truth/`), the comparison with a published table
(`CALIBRATION.md`) and the labelled sample address those.

Every difference is explained below. "Before" is the draft that was recounted, "now" this version. All changes were made on data that never counts in a main result, and
before any repository of the main study was processed.

This response belongs to version 1.1 of the plan. Version 1.2 changed three things it speaks of: H4 for commands is an estimate and no test any more, the family has four tests under Holm's procedure, and the history
rules are version 3, which moves some numbers in the last digits. `RESPONSE-TO-REVIEW-2.md` says why. The numbers below are today's.

## The differences

### 1. Command claims, H4, by use: the text was wrong

The draft said that the interval lies above the margin of 0.02. It does not: its lower end is 0.0195, so it contains the margin. The recount is right.

- The sentence is corrected (section 2).
- *Is it still right to leave commands out of the tests?* No. The only reason given was that the slice had already answered the question, and it has not. H4 for commands became a
  confirmatory test of its own in version 1.1, with the same rule and margin. The family has six tests instead of five, which makes each of the others slightly harder to pass. The slice's estimate,
  +0.0377 (+0.0195 to +0.0625), is above the margin, so we do not expect the hypothesis to be supported for commands.
- Versions stay out: +0.135 (+0.095 to +0.185) by use and +0.123 (+0.095 to +0.151) by repository are above the margin in both weightings.
- *Digits.* Intervals of ratios are now computed exactly, as the limit of endlessly many bootstrap draws, and depend on no seed. The rate of 2026, a mean of
  four ratios, still has to be drawn: 200,000 times instead of 2,000. For versions its limits are printed with one decimal, because the second still moves. We drew six more times with other seeds: on the slice
  ten of the twelve limits kept every printed digit; two lie at a rounding boundary and moved by one in the last (commands 0.41 or 0.42, versions by repository 4.1 or 4.2).

### 2. Small differences on the pilot sample: two causes, both ours

- *Rounding twice.* The rate of command claims is 0.37487. It had been rounded to 0.375 and then to 0.38; the right value is 0.37. In the same way
  the second quarter's rate of path claims, 1.32486, had become 1.33; it is 1.32.
- *A side program that counted differently.* The shares left stale of 0.47 and 0.53 came from `period.py`, which counted a claim as corrected although another note of the
  repository still made it. The dictionary and the main program do not. Seven claims of the pilot sample were affected. The program now follows the same rule, and the shares
  are 0.48 and 0.54. On the slice the same fault had moved the numbers around the scan date by about one point; they are corrected in
  sections 7.2 and in `RESPONSE-TO-REVIEW.md`, B1.
- *The records were not out of date*, as the recount suspected.
- *So that it cannot happen again:* every measured number in the protocol is now filled in by a program from the result files, with one rounding (`python -m ntr.numbers --check`).

### 3. Correction factors: not defined, and too noisy

The draft did not say how a factor is computed, and 400 random splits leave a standard error of about 0.05 in it. That is as large as the differences found. The definition is now in
section 8.7, with 20,000 splits.

| | Draft | Recount | Now |
|---|---|---|---|
| N3, slice | 1.07 | 1.00 | 1.05 |
| N4, slice | 1.04 | 1.00 | 1.02 |
| N3, pilot sample | 1.53 | 1.48 | 1.41 |
| N4, pilot sample | 1.38 | 1.23 | 1.27 |
| N5, H4 for paths, slice | 1.12 | 1.08 | 1.09 |
| N5, rate of path claims, pilot sample: splits with p < 0.05 | 10.8% | 7.3% | 8.0% |

The recount's own program, unchanged but with more splits, gives factors of 1.02 for N3 on the slice, 1.43 for N3 on the pilot sample (20,000 splits each) and 1.24 for N4 on the pilot sample
(5,000 splits); N4 on the slice was not finished with it. Given the same coins, both programs give the same hazard ratios for the halves (mean difference of the logarithm 0.0002, ratio of the standard errors 1.00002, 150 splits). So
what differed was the number of splits, not the calculation. With other seeds our own factors move by up to about 0.03.

### 4. One interval, versions on the slice

2.58 to 4.20 in the recount, 2.63 to 4.30 in the draft: the noise of 2,000 draws, as the recount showed with 40 seeds. Now 2.6 to 4.2.

## Open choices, now fixed

Each was decided by its reason. The last column says what it does to the results already seen.

| Choice | Decision and reason | Effect |
|---|---|---|
| Copies: one list for all runs, or each run alone | All collected repositories, always. A boilerplate text describes no single project, whichever sample its twin is in. | Slice: paths 28,923 to 28,920 claims, versions 663 to 662 claims and 127 to 126 gone stale. Version rate 3.40 to 3.36. The pilot sample loses one repository; H4 by repository there goes from -0.016 to -0.014 |
| Age of the file in the repair model | In. It is in the model of decay because kinds of claims are spread unevenly over new and old files and these are cared for differently. That holds for repair as well, and one set of covariates serves both comparisons. | **H3a moves from 1.05 to 1.21, in the direction we predict**; its interval is 0.76 to 1.92 and still contains 1. H3b 0.60 to 0.59. The model without it is sensitivity analysis S18, shown in the figure of section 8.9 |
| 33 documents without a fingerprint | From now on the records hold it for every document, so the rule covers all in the main study. The 33 are kept in the data already seen. | H2d on the slice 1.148 with them, 1.150 without (recount) |
| Too few events | One rule for every comparison: 100 in total and 30 in the smallest group. The draft had applied it to one kind and not to another. | "First 30 days" is no longer reported for versions on the slice (85 events; the draft printed 2.83). It stays out for commands (58) |
| `copilot-scoped` | Counts as Copilot: it is the same tool's file. | None; it was so. H2b would be 0.80 instead of 0.81 otherwise |
| A small age band or quarter | Joins the next lower one, the lowest the next higher. | None; it was so |
| `merged` in the share repaired | Stays in the denominator: the claim was stale, and this copy was never corrected. | None; it was so. 62% for paths, 64% without them |
| log10(stars + 1) in the model of the first 30 days | In, as in all models between repositories. | None; it was so. 2.17 with it, 2.15 without |
| Factors of N5 for other kinds | Measured for each kind on its own claims instead of taken from paths. | Between 1.00 and 1.15 on the slice |
| Recall of a time-to-live beside false alarms of an age limit | They are two policies. The table now gives recall for both and says so. | None on the numbers |

## Results that turn on one repository

The recount left out each repository in turn and found the same ones as our own check (section 8.8). The rule for the main study is now fixed: **a headline whose conclusion changes when one
repository is left out is reported as not established**, with the name of the repository, in both directions.

| Result | With all repositories (corrected interval) | Without the repository it turns on | Decision |
|---|---|---|---|
| H3b, slice | 0.59 (0.38 to 0.93) | `chakra-ui/chakra-ui` 0.653 (0.425 to 1.004) | stays confirmatory |
| H4 for paths by use, slice | +0.004 (-0.008 to +0.030) | `navarog/wingsearch` -0.001 (-0.010 to +0.012) | stays confirmatory |
| H4 for commands by use, slice | +0.038 (+0.018 to +0.065) | `datagrok-ai/public` +0.042 (+0.021 to +0.069); `StarRocks/starrocks` +0.041 (+0.021 to +0.069) | became confirmatory (see 1); an estimate since version 1.2 |
| H2d, pilot sample | 2.05 (1.10 to 3.81) | `ww-w-ai/bkit-gemini` 1.696 (0.970 to 2.964); `block/buzz` 1.911 (0.997 to 3.662) | stays confirmatory |

The recount names more repositories for H3b and H2d than this table. Its correction factors were larger for these results (1.07 and 1.53, as printed in the draft), which puts both intervals closer to their limits.

Why they stay: the sample of the main study is eight times the slice. The pull of one repository on an estimate shrinks to about an eighth, its error only to about a third. The power calculation
now includes the rule, by leaving out each repository in turn in every simulated sample. At 4,000 repositories the power of H4 by use with the rule is 0.91 for paths and 0.97 for commands; the smallest ratio of repair shown in four of five samples is 1.36 for H3b,
where the slice has 1.68 (section 4.6).

## "The share left stale fell"

True for paths and commands. For versions the slope inside repositories is -5.2 (-17.2 to +6.7) points per quarter and contains zero, and shuffled dates give slopes of that size. The
statement is now limited to paths and commands in sections 2, 3 and 7.2 and in `RESPONSE-TO-REVIEW.md`. The replication that the main study will look for is limited in the same way.

## What was not recomputed by the second party

The removal of the five strongest repositories together, the sensitivity analyses, N1, N2 and P1, the numbers before and after the scan date, the power calculation, and everything this file marks as
changed since.
