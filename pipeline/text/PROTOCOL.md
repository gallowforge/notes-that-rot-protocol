# Notes That Rot: how claims in coding-agent instruction files go stale, and which invalidation policy catches them

**Study protocol and analysis plan.** Version 1.2, dated 24 December 2026.
Author: Ali Husain (Gallowforge).

This document fixes the questions, hypotheses, populations, definitions and analyses of the study
before its full data run. The measuring instrument is the pipeline in `pipeline/`, with its claim
grammar (`pipeline/GRAMMAR.md`, version 1.1), its history rules (version 3, section 5.5) and the
labelling codebook (`validation/packet-v1/CODEBOOK.md`); all are part of this plan at the commit that
carries this file. The plan counts as a pre-registration from the date of its public, dated copy, which
has to exist before the full run starts. Section 2 states exactly which data had been seen when the plan
was fixed. Section 12 states what counts as a deviation and how deviations are recorded.

Version 1.1 followed a review of version 1.0 and a second computation of the results in section 2; version 1.2 follows a second review. Both reviews and
the second computation were made by other language-model agents than the one that built the pipeline. No repository outside the pilot and the calibration
slice had been processed when this version was written. `RESPONSE-TO-REVIEW.md`, `RESPONSE-TO-RECOUNT.md` and `RESPONSE-TO-REVIEW-2.md` list every change. Every measured
number of this document is filled in from the result files in `results/seen/` by a program
(`python -m ntr.numbers`); none is typed.

## 1. Background

Coding agents work from written notes about a repository: instruction files such as `AGENTS.md`,
`CLAUDE.md`, `.github/copilot-instructions.md`, `.cursorrules` and `GEMINI.md`. These files are now
common. A public dataset built in early 2026 found agent configuration in 4,738 of 36,710 engineered
open-source projects [@galster2026dataset; @galster2026configuring], and a census later in the year
found instruction files in about a quarter of 22,854 repositories [@zarzycki2026census]. The files
are full of statements that can be checked against the repository: where things are, which command to
run, which version of a tool the project uses. Code changes. The notes are edited less often: several
studies report that a large share of these files is never changed after creation
[@mohsenimofidi2026context; @denisovblanch2026markdown], while others find them maintained much like
code [@chatlatanagulchai2026readmes].

Whether the statements stay true has been measured for one kind of claim. Treude and Baltes ran an
existing documentation checker on 612 configuration files and found 1.27% of verified references stale
at the latest commit, in 23% of repositories, comparing each file at two points in time
[@treude2026contextrot]. Ghimire and Damian extracted 41,090 file-path claims from 3,227 projects of
the same dataset: 5.3% were missing, 42% of a checked sample of missing claims were real errors
(an estimated real error rate of 2.2%), 0.99 of every 100 claim-months ended with a path going stale,
and 61% of stale paths were later fixed, over a median follow-up of 1.7 months [@ghimire2026map].
Both studies build on research on ordinary documentation: documentation issues and inconsistencies
between comments and code are long-studied problems [@aghajani2019unveiled; @wen2019inconsistencies],
and outdated references to code elements were found to be frequent and long-lived in the
documentation of popular projects [@tan2024docer]. Small controlled experiments indicate that agents
follow a stale instruction when a task touches it [@mehtiyev2026stale; @xu2026override], with mixed
evidence on how much this costs [@mehtiyev2026stale; @sheikh2026carrier].

One study follows single instructions of these files through history with survival methods: 247,694 instruction
lifetimes in 1,867 repositories, and the older an instruction is, the less likely it is to be deleted
[@chakrabarti2026growing]. It measures when a line is removed, not whether the line is true.

Three things remain open. First, only references to files and code elements have been measured.
Commands have not, although testing procedures are the most prevalent category of instruction-file
content [@chatlatanagulchai2026readmes]; nor have stated tool and dependency versions. Second, the published durations describe only claims that had already gone stale
within a short window; there is no estimate that accounts for claims still true when observation
ended, for claims deleted before they could go stale, or for claims of one repository failing
together. Third, and the main subject of this study: systems that give agents persistent notes need a
rule for when a note may still be trusted, such as an age limit, a trigger on changed files, or a
check that is re-run before use. We found no comparison of these rules on real repository history.
Mechanisms of each kind have been proposed and tested on generated or constructed drift: scheduled
refresh and time-to-live against the age of a cache [@singh2026churnbench], claims anchored to the file
content that supported them [@hsu2026eagraph], checks stored with a note and run when it is read
[@ren2026certificate], version stamps that let a client drop stale entries [@wu2026contracts], and
links from an agent's context to the sources it was read from [@liu2026concord]. Verdicts tied to the versions they
depend on [@wang2026tether] and rules that weigh the price of a check against the doubt it removes [@wu2026errand;
@wang2026amvguard] were tested in generated worlds and tool-use benchmarks. This study adds the
natural history: how often notes go stale in 4,000 public projects chosen as section 4.2 says, how, and what each rule would have done
about it. Work on agent memory shows the need from the other side: agents rely on stored information that is no
longer valid even when current evidence is available [@hu2026trustgap; @chao2026stale].

This study measures how long path, command and version claims in instruction files that were true when written
stay true, how often the commit that breaks one also corrects it, how long false ones stay unrepaired, and how much of the resulting
exposure each invalidation policy would have prevented and at what cost, replayed over the default
branch history of 4,000 public repositories that this project has not processed before. The measuring instrument uses no language
model: every measured number can be recomputed from public git history with the released code. Its
accuracy is established separately, by labels for a sample of its verdicts and by a second program (section 6).
**The labels were made by language models. No label was checked one by one by a person.** This sentence, in these words or
stronger ones, stands in the abstract of every report of the study.

## 2. What had been seen before this plan was fixed

Two sets of repositories were analysed before this date. They are named here so that a reader can
separate what was predicted from what was already known. **Everything in this section is pilot data. None of
these repositories counts in any main result of the study** (section 4.5).

**Pilot (215 repositories, grammar 0.3).** A stratified sample drawn by the procedure of section 4.2.
All figures in this paragraph are pilot estimates from a small sample and an earlier version of the
instrument. At the latest commit the pipeline flagged 4.9% of checkable path claims, 2.8% of command
claims and 23.7% of version claims as false; reading a sample against the repositories confirmed 10 of
40, 11 of 20 and 15 of 28 of those flags. Among claims that were true when written, the rate of going
stale per 100 claim-months was 0.62 for paths (95% interval 0.32 to 0.96), 0.37 for commands and 4.27
for versions, and 58%, 91% and 44% of stale claims were later repaired. The shares flagged false are raw readings and no results. A validation by reading found
"true" verdicts right in 40 of 42 cases and "false" verdicts right in 13 of 34; reading 15 files end to
end gave a recall of about 65% for paths and 60% for commands. All of this reading was done by one
language model, the same one that built the pipeline. The pilot changed the design in four ways: the
main population became claims verified true when written (section 4.4); directory-tree diagrams, the
largest gap in recall, were added to the grammar; the rule for matching versions was written down and
tightened; and the validation was redesigned as two blind passes (section 6).

**Calibration slice (498 projects of the published cohort).** A seeded random slice of 500 of the
projects analysed by Ghimire and Damian, used to check the instrument against their published per-claim
table (section 5.6 and `CALIBRATION.md`). On this slice the replication mode reproduced 98.0% of their
7,498 claims (7,346), with the same outcome for 99.5% of those, and for 99.9% on clones cut at the same date
as theirs; two of the 500 projects no longer exist.
The slice was also processed with the main instrument, and every analysis of section 8 was run on it.

**What the slice already answered.** These results were known when the plan was fixed. They are
therefore not hypotheses of this study. They are reported as estimates with intervals, and the full run
shows whether they hold on repositories that had not been seen (section 3, replications).

| Result on the slice | path | command | version |
|---|---|---|---|
| Claims true when written / gone stale | {{S.claims("path")}} / {{S.stale("path")}} | {{S.claims("command")}} / {{S.stale("command")}} | {{S.claims("version")}} / {{S.stale("version")}} |
| False at the latest commit, % of real claims, corrected with the labels (section 8.2) | {{est(S.real_false("path"),1,100)}} | {{est(S.real_false("command"),1,100)}} | {{est(S.real_false("version"),1,100)}} |
| *is that interval narrow enough to state?* | {{S.usable("path")}} | {{S.usable("command")}} | {{S.usable("version")}} |
| *what the checker flags, %: a raw reading, not a result* | {{est(S.false("path"),1,100)}} | {{est(S.false("command"),1,100)}} | {{est(S.false("version"),1,100)}} |
| Gone stale per 100 claim-months in 2026 | {{est(S.rate("path"))}} | {{est(S.rate("command"))}} | {{est(S.rate("version"),1)}} |
| The same, by repository | {{est(S.rate("path","repo"))}} | {{est(S.rate("command","repo"))}} | {{est(S.rate("version","repo"),1)}} |
| Hazard of going stale against path claims | 1 | {{est(S.hr("kinds","command"))}} | {{est(S.hr("kinds","version"),1)}} |
| Hazard in the first 30 days against days 31 to 180 | {{est(S.hr("early/path","early"))}} | too few events | too few events |
| Breaking changes corrected at once, %, first / last quarter of 2026 | {{v(S.corrected("path","2026Q1")["est"],0,100)}} / {{v(S.corrected("path","2026Q4")["est"],0,100)}} | {{v(S.corrected("command","2026Q1")["est"],0,100)}} / {{v(S.corrected("command","2026Q4")["est"],0,100)}} | {{v(S.corrected("version","2026Q1")["est"],0,100)}} / {{v(S.corrected("version","2026Q4")["est"],0,100)}} |
| Slope of the share left stale, points per quarter, claim age in the model | {{est(S.slope("path"),0,1,True)}} | {{est(S.slope("command"),0,1,True)}} | {{est(S.slope("version"),0,1,True)}} |
| The same slope inside repositories | {{est(S.slope("path",INSIDE),0,1,True)}} | {{est(S.slope("command",INSIDE),0,1,True)}} | {{est(S.slope("version",INSIDE),1,1,True)}} |
| Stale claims repaired by the end, % | {{est(S.repaired("path"),0,100)}} | {{est(S.repaired("command"),0,100)}} | {{est(S.repaired("version"),0,100)}} |
| 30-day time-to-live: recall, by use / by repository | {{S.two("path","ttl-30d","recall")}} | {{S.two("command","ttl-30d","recall")}} | {{S.two("version","ttl-30d","recall")}} |
| Check every 50 commits: recall | {{S.two("path","every-50-commits","recall")}} | {{S.two("command","every-50-commits","recall")}} | {{S.two("version","every-50-commits","recall")}} |
| Structural touch flag: recall | {{S.two("path","touched-struct","recall")}} | {{S.two("command","touched-struct","recall")}} | {{S.two("version","touched-struct","recall")}} |
| Structural touch flag: false-alarm rate | {{S.two("path","touched-struct","false_alarm_rate")}} | {{S.two("command","touched-struct","false_alarm_rate")}} | {{S.two("version","touched-struct","false_alarm_rate")}} |
| Age limit of 30 days: recall | {{S.two("path","age>30d","recall")}} | {{S.two("command","age>30d","recall")}} | {{S.two("version","age>30d","recall")}} |
| Age limit of 30 days: false-alarm rate | {{S.two("path","age>30d","false_alarm_rate")}} | {{S.two("command","age>30d","false_alarm_rate")}} | {{S.two("version","age>30d","false_alarm_rate")}} |
| Age limit of 90 days: recall | {{S.two("path","age>90d","recall")}} | {{S.two("command","age>90d","recall")}} | {{S.two("version","age>90d","recall")}} |
| Age limit of 90 days: false-alarm rate | {{S.two("path","age>90d","false_alarm_rate")}} | {{S.two("command","age>90d","false_alarm_rate")}} | {{S.two("version","age>90d","false_alarm_rate")}} |
| Structural trigger: checks per use | {{S.two("path","trigger-struct+check","checks_per_use",3)}} | {{S.two("command","trigger-struct+check","checks_per_use",3)}} | {{S.two("version","trigger-struct+check","checks_per_use",3)}} |
| 7-day time-to-live: checks per use | {{S.two("path","ttl-7d","checks_per_use",3)}} | {{S.two("command","ttl-7d","checks_per_use",3)}} | {{S.two("version","ttl-7d","checks_per_use",3)}} |
| Effective number of repositories behind the stale uses / share of the largest | {{v(S.table("path")["stale_use_concentration"]["effective_repositories"],0)}} / {{v(S.table("path")["stale_use_concentration"]["largest_share"],0,100)}}% | {{v(S.table("command")["stale_use_concentration"]["effective_repositories"],0)}} / {{v(S.table("command")["stale_use_concentration"]["largest_share"],0,100)}}% | {{v(S.table("version")["stale_use_concentration"]["effective_repositories"],0)}} / {{v(S.table("version")["stale_use_concentration"]["largest_share"],0,100)}}% |

An age limit runs no check, so it can raise false alarms; a time-to-live re-runs the check, so it raises none and
its recall is the only thing it can lose. The two are different policies (section 7.4). "Too few events" follows the rule
of section 4.6: {{S.study["models"]["early/command"]["events"]}} events for commands and {{S.study["models"]["early/version"]["events"]}} for versions, where 100 are needed. Intervals are 95% bootstrap
intervals over repositories (section 8.1), without the correction factors of section 8.7. Only the first row is corrected with the labels. What the label error does to the
others is in section 8.2.

The slope inside repositories contains zero for version claims. That the share left stale *fell* is therefore said
of path and command claims only; for versions it fell over all breaking changes, and whether it fell inside the same projects is open.
"Left stale" means here: not corrected in the same commit. How the fall looks when a correction some days later still counts is in section 7.2, and it is never reported without that.
For commands, with 30 days allowed, the slope is {{est(S.slope("command",MAIN,"30 days"),0,1,True)}} with claim age in the model, and
{{est(S.slope("command",INSIDE,"30 days"),0,1,True)}} inside repositories. An error of the checker that was large at first and fell to none could also explain the fall for commands and versions, but not the one for paths (section 8.4).

The questions the slice left open, with its estimates (uncorrected intervals):

| | Slice | Pilot sample |
|---|---|---|
| H2b, hazard of going stale, command against path | {{est(S.hr("kinds","command"))}} | too few events |
| H2d, comparison documents against notes, path | {{est(S.hr("group/path","doc"))}} | {{est(P.hr("group/path","doc"))}} |
| H3a, hazard of repair, command against path | {{est(S.hr("repair_kinds","command"))}} | too few events |
| H3b, hazard of repair, version against path | {{est(S.hr("repair_kinds","version"))}} | too few events |
| H4 for paths, difference in checks per use, by use | {{est(S.h4("path"),3,1,True)}} | {{est(P.h4("path"),3,1,True)}} |
| the same by repository | {{est(S.h4("path","repository"),3,1,True)}} | {{est(P.h4("path","repository"),3,1,True)}} |
| H4 for commands, by use | {{est(S.h4("command"),4,1,True)}} | {{est(P.h4("command"),4,1,True)}} |
| the same by repository | {{est(S.h4("command","repository"),3,1,True)}} | {{est(P.h4("command","repository"),3,1,True)}} |

An earlier draft said that the interval for commands by use lies above the margin of 0.02, and left commands out of the tests for
that reason. That was wrong: its lower end is {{v(S.h4("command")["ci"][0],4)}}, so the interval contains the margin. Version 1.1 then tested commands too. That was no better: the
estimates of both samples lie above the margin, so the test could only have failed (section 4.6). For commands the difference is now an estimate (section 3). For versions the difference is {{est(S.h4("version"),3,1,True)}} by use and {{est(S.h4("version","repository"),3,1,True)}} by
repository, far above the margin in both weightings: that is answered and not tested.

**The pilot sample, processed again (215 repositories, grammar 1.1).** The pilot's repositories were run
through the final instrument to test it on projects outside the cohort. This is also data already seen,
and it leaves the same questions open (table above). Going stale per 100 claim-months in 2026: paths {{est(P.rate("path"))}},
commands {{est(P.rate("command"))}}. For H2d the comparison documents went stale faster than instruction files, but
the ratio is {{est(P.hr("group/path, inside repositories","doc"))}} inside the same repositories; on the slice it is {{v(S.hr("group/path, inside repositories","doc")["hr"])}} there. A 30-day time-to-live caught
{{v(P.pol("path","ttl-30d","recall")["est"])}} of stale path uses by use and {{v(P.pol("path","ttl-30d","recall","repository")["est"])}} by repository; the structural touch flag {{v(P.pol("path","touched-struct","recall")["est"])}} and {{v(P.pol("path","touched-struct","recall","repository")["est"])}}, at false-alarm
rates of {{v(P.pol("path","touched-struct","false_alarm_rate")["est"])}} and {{v(P.pol("path","touched-struct","false_alarm_rate","repository")["est"])}}.

**What the slice changed.** All of this was decided before any held-out repository was processed.

- *Notes that end are followed to their end* (section 4.1). The instrument first followed only files
  that still exist. Comparing the slice with the published table showed that about one in nine of the
  instruction files present at the cohort's scan date (104 of 915) had since been deleted. The review
  found the same gap for notes cut down to a pointer; with those and notes replaced by a link it is 144.
  All of them now end like any other observation. The
  survivors-only result is kept as sensitivity analysis S14.
- *A claim that moves to another note is one claim* (section 5.5), not a removal and a new claim.
- *The claim grammar went from 1.0 to 1.1.* Sixty version claims of the slice were compared with
  their manifests and forty instruction files were read end to end. At version 1.0 the extractor had
  read 84% of path claims, 80% of command claims and 48% of version claims in those files, and most
  "false" verdicts on version claims at the introducing commit were misreadings of Java build targets
  or of dependencies that merely share a name. Section 9 of the grammar lists each correction. The
  grammar is frozen from here on: forms it still misses are a stated limitation (section 6, recall).
- *Calendar period entered the plan.* On the slice the rate of going stale fell steadily through 2026.
  Section 7.2 says what was found about the cause and how period is handled.
- *Sample size and hypotheses* (sections 3 and 4.6). The slice showed how precise each estimate is
  for a given number of repositories. The planned sample was set from that at 4,000 new repositories
  instead of about 9,000, and questions the slice had answered left the confirmatory family.
- *What the second computation changed* (`RESPONSE-TO-RECOUNT.md`). Commands joined the tests of H4; bootstrap intervals
  are computed exactly instead of from 2,000 draws (section 8.1); copies are looked for among all collected repositories
  (section 4.3); the age of the file entered the repair model (section 8.4), which moves the slice's H3a from
  {{v(S.hr("repair_kinds, without the age of the file","command")["hr"])}} to {{v(S.hr("repair_kinds","command")["hr"])}}, in the predicted direction, and leaves its conclusion as it was; one rule says when there are too few
  events (section 4.6); and a result that turns on one repository is reported as not established (section 8.8).
- *What the second review changed* (`RESPONSE-TO-REVIEW-2.md`). A last day for the data (section 4.2); the list of candidates for the fresh sample drawn
  before this date (section 4.2); two of six tests became estimates, and Holm's procedure took the place of the control of the false discovery rate
  (sections 3 and 8.1); one program gives every verdict (section 8.8); the corrected rate of going stale counts as missed only what had been there
  (section 8.2); README and CONTRIBUTING events get labels of their own (section 6); the fall of the share left stale is described with four
  periods of grace (section 7.2). Reading the code that follows a claim through history again, line by line, and comparing two readings of the same repositories, found faults that changed a few rows
  (`DEVIATIONS.md`).
- *What the labels changed* (sections 6 and 8.2). The two labelling passes were compared on 24 December 2026, before this plan was
  dated and before any held-out repository was processed. About half of what the checker calls false when it is written is no claim about the repository at
  all, and of the events 124 of 150 stood up to a second look. So the share of claims that are false is no longer a headline, the headline
  is the transition from true to false, and every main result is computed again under the measured label error.
- *Renames, not copies.* A note is followed back through renames only. An earlier version of the
  pipeline used git's own follow mode, which also continues into the file that a new file was copied
  from.

Nothing else had been processed. The hypotheses below are tested on repositories outside both sets
(the **held-out set**, section 4.5).

## 3. Research questions and hypotheses

**The headline is the transition.** The study's main results are about claims that were shown true at one commit and false at a later one.
Most wrong readings of the checker are wrong from the first commit on, and such a claim never enters these results. That is a reason to expect fewer
errors there, not a proof that there are none; how many there are was measured (section 8.2). The share of claims that are false at one moment (RQ1)
is secondary. It is reported only corrected with the labels, with the raw reading beside it, never in the title or the abstract.

All questions are asked separately for three kinds of claim: **path** (a file or directory exists),
**command** (a command the note tells the reader to run is defined in the repository) and **version**
(the project uses the stated version of a tool or dependency). Results are never pooled across kinds.

**RQ1. Prevalence.** At the latest commit of the default branch, what share of checkable claims in
instruction files is false? Descriptive; no hypothesis.

**RQ2. Decay.** For a claim that was true when it was written, how long does it stay true, and how has
the rate changed over calendar time?

- *An estimate, not a test:* the ratio of the hazards of going stale of command and path claims (H2b in earlier versions).
- **H2d (no direction predicted).** For path claims, the hazard of going stale differs between
  instruction files and the comparison documents (`README.md`, `CONTRIBUTING.md`) of the same
  repositories over the same window. The closest study found no difference inside projects that have
  both [@ghimire2026map]. For commands and versions the same
  comparison is descriptive (section 4.6).

**RQ3. Correction and repair.** When a change to the repository would break a claim, how often does the
same commit correct the note? If it does not, how long does the stale claim stay, and how many are
never repaired within the observation window?

- **H3a (direction predicted).** Stale command claims are repaired faster than stale path claims: the
  hazard ratio of repair, command against path, is above 1.
- **H3b (no direction predicted).** The hazard of repair differs between version and path claims.

**RQ4. Detection (the main question).** Replaying history, how much of the exposure to stale claims
would each invalidation policy have prevented, and at what cost? The policies, use points and metrics
are defined in section 7.4.

- **H4 (direction predicted), for path claims.** Re-checking a claim only after
  a file it depends on was deleted, added or renamed (the *structural trigger*) costs at most a
  negligible amount more than re-checking it every 7 days (a *7-day time-to-live*). Negligible is fixed
  at 0.02 checks per use, one check in fifty uses. By construction the trigger misses no staleness that
  the checker can see, and a time-to-live does miss some. If H4 holds, a fixed expiry therefore has
  nothing to offer except simplicity. H4 counts as supported only if the difference is below the margin
  in both weightings of section 7.4. *If it is not found:* the two are on a trade-off, and the price of
  the missing staleness is stated in checks. If only one weighting is below the margin, the conclusion is
  that the answer depends on how busy the repository is; both numbers are given and neither is called the
  main one. The margin was chosen after seeing the slice, where the interval by use contains it.
- *An estimate, not a test:* the same difference for command claims. It lies above the margin on the slice and in the pilot sample, and with 4,000 repositories like these the
  chance of finding it below is nil. A test that can only fail says nothing. The difference is reported with its interval in both weightings, next to that of version
  claims, for which the slice answers the question (section 2).

A policy that runs the claim's check at every use, or after every change to what the claim depends on,
catches every stale use by construction, because the check defines the ground truth. Its recall is not a
finding; its cost is. What the checks themselves miss is measured by a labelled sample (section 6) and
reported beside every replay number.

**Secondary question.** What share of claims is already false at the commit that introduces them?
Descriptive, reported with a validation-based correction (section 8.2), never combined with decay.

**The confirmatory family** has four tests: H2d, H3a, H3b and H4 for paths, all questions that the data already seen leave open. They are controlled together with Holm's
procedure (section 8.1). H2b and H4 for commands left the family because 4,000 repositories cannot answer them: for H2b the uncertainty of the labels alone hides any ratio
nearer to 1 than about {{v(power["hazard_ratios"]["H2b command against path"]["by_size"]["4000"]["label_error_alone"],1)}}, however many repositories there are (section 4.6). Leaving them out changes the strictest level from 0.05 / 6 to 0.05 / 4.

*Why H2d and H3a stay, although "not shown" is likely for both if the truth is what the slice shows.* The full data can show moderate effects in four of five samples: ratios of about {{v(max(power["hazard_ratios"]["H2d comparison documents against instruction files, path"]["by_size"]["4000"]["detectable_strict"],power["hazard_ratios"]["H3a repair, command against path"]["by_size"]["4000"]["detectable_strict"]),1)}}, and
of about {{v(max(power["hazard_ratios"]["H2d comparison documents against instruction files, path"]["by_size"]["4000"]["detectable_strict_with_label_error"],power["hazard_ratios"]["H3a repair, command against path"]["by_size"]["4000"]["detectable_strict_with_label_error"]),1)}} if they also have to outlast the label error in its cautious reading (section 4.6). The data already seen do not exclude the first. Only a test fixed beforehand allows such a difference to be claimed rather than described.

**Replications.** Findings of the slice that the held-out repositories can confirm or refute. Each is
reported as an estimate with its interval, without a test and outside the confirmatory family, so that
near-certain results are not counted as tests. A finding is called replicated if the
held-out interval excludes no effect, in the same direction, and the result passes section 8.8:

- version claims go stale faster than path claims;
- a path claim is more likely to go stale in its first 30 days than between days 31 and 180, among claims
  that could be followed for 180 days, with calendar period in the model;
- the share of breaking changes to path and command claims that are corrected in the same commit rose during 2026. It is called "corrected sooner": whether more
  is corrected in the end is another question, answered by the four periods of grace of section 7.2
  (for version claims the slice does not show it inside repositories, so there is nothing to repeat; the slope is reported);
- a 30-day time-to-live misses more than 5% of the stale uses of path claims;
- the structural touch flag raises fewer false alarms on path claims than age limits of 30 and 90 days.

Everything else is exploratory and is labelled so in the report.

**What would prove us wrong.** There is one rule for each answer, applied by one program (section 8.8). For the three hazard ratios:

| Answer | When |
|---|---|
| **supported** | significant after Holm's correction (section 8.1), in the predicted direction if one was predicted |
| **contradicted** | significant after the correction, against the predicted direction (possible for H3a only) |
| **alike** | not significant, and the corrected 95% interval contains 1 and lies inside 0.67 to 1.50 |
| **undecided** | everything else |

H4 is supported if the difference is below 0.02 checks per use in both weightings and the larger of the two p-values against the margin is significant after the correction.
It is contradicted if a weighting lies above the margin and twice the smallest p-value of those above is significant: the trigger then costs more, and a fixed expiry has a use.
Otherwise it is undecided.

Supported, contradicted and alike are the *answers before the checks*. Each has to stay the same without any single repository and under the measured label error, and the two
samples must not contradict each other. If one of these fails, the verdict is **not established** (section 8.8).
A ratio can be significant while its interval lies inside 0.67 to 1.50. The hypothesis is then supported and the difference is called small, in the same sentence.

| | Supported or replicated means | What speaks against it |
|---|---|---|
| H2d, documents against notes, path | notes for agents go stale at another rate than the documents beside them | alike: being an instruction file makes no difference |
| H3a, commands repaired faster | stale commands are repaired sooner than stale paths | contradicted (later), or alike |
| H3b, versions against paths, repair | the two are repaired at different rates | alike |
| H4, structural trigger against 7-day time-to-live, paths | a fixed expiry has nothing to offer except simplicity | contradicted |
| Versions go stale faster than paths | the interval lies above 1 | it contains 1 or lies below |
| The first 30 days are the most dangerous (path) | the interval lies above 1 | it contains 1 or lies below; the finding of the slice was then a matter of that sample |
| More is corrected in the same commit (path, command) | the slope of the share left stale is below 0 with claim age in the model, and inside repositories, and outside the range that shuffled dates produce (section 8.7, N2) | any of these fails |
| A 30-day time-to-live misses more than 5% (path) | the interval of its recall lies below 0.95 in both weightings | it reaches 0.95 in either |
| The structural touch flag raises fewer false alarms than an age limit (path) | both differences are below 0 in both weightings | an interval contains 0 |

The larger claim of the study is that in repositories like these notes go stale often enough, and unevenly enough, that the
rule for trusting them matters. It would be wrong if, on the held-out set, every policy that never runs a check
missed or falsely flagged so little that the choice changed fewer than 1 in 1,000 uses in either weighting.

## 4. Population and sampling

### 4.1 Unit and files

The unit of sampling is a public GitHub repository. The unit of analysis is a claim; the cluster is
the repository.

**Instruction files** are recognised by path alone: `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`,
`.cursorrules`, `.windsurfrules`, `.clinerules` (file, or Markdown files in a `.clinerules/`
directory) at any depth; `.github/copilot-instructions.md`; `.github/instructions/*.instructions.md`;
`.cursor/rules/*.mdc`. Files under vendored, fixture, example, template, build or archive directories
are not instruction files of the repository that contains them. A second file with the same content is
analysed once. A file that never held 200 bytes is not a note and is counted apart. At most 60 living
and at most 60 ended instruction files per repository are followed (living: shallowest first; ended:
latest first); files beyond the cap are counted.

**Symbolic links** are not files of their own. A link to another instruction file adds nothing,
because that file is analysed under its own name. A link from an instruction-file name to a file
with any other name (for example `AGENTS.md` pointing at `CONTRIBUTING.md`) is counted and reported;
its target is not followed as an instruction file, and it is not used as a comparison document
either, because agents are sent to it.

**Notes that ended.** An instruction file is followed from its creation to its end, whether or not it
still exists. A note ends when its file is deleted from the default branch, is replaced by a symbolic
link, or is cut below 200 bytes and never grows back (typically one line that points to another file).
At that commit every claim still in it leaves the note, except those that move to another note in the
same commit (section 5.5). A file counts as deleted, not renamed, when no living or ended instruction
file carries it forward under another name (rename detection at 50% similarity; all living files are
checked, also those beyond the cap). A path that is deleted and later created again is two files.
Leaving ended notes out would restrict the study to notes that somebody kept (section 2). Each way of
ending is counted in the funnel.

**Comparison documents** are the root `README.md` and `CONTRIBUTING.md` (root, `.github/` or
`docs/`) of the same repositories, observed over the same window: from the commit that added the
repository's first instruction file.

### 4.2 Two samples

**Cohort.** The frame is every repository of the public dataset of Galster et al.
[@galster2026dataset] that has a context file: 4,466 repositories, scanned between September 2025 and
March 2026 (median scan date 26 March 2026). It is the frame used by both closest studies. The
calibration slice took 500 of them at random. From the other 3,966, 2,000 are drawn at random with a
fixed seed. Its repository list, default branches, sizes and file creation dates come from
the published tables. 13 pilot repositories came up in the draw and were passed over; the next ones in the same random order moved up. The list is drawn: 2,000 lines, SHA-256
`0514f6990a4dda9434bc77e54386c1cc0863954de33065193de19a835082e06a` (`pipeline/src/ntr/fullrun.py cohort`). The follow-up is about nine months longer than the published one. A project entered the cohort only if it had
a context file at the scan, so the time before the scan leaves out projects that had already removed
theirs. The time after the scan has no such condition: estimates from that part are given separately
and are the cleaner ones for removal.

**The last day.** The data end on **23 December 2026** (UTC) for every repository. The history is read up to the last first-parent commit of the default branch before
the end of that day, whatever was pushed later and whenever the repository is processed (`pipeline/src/ntr/lastday.py`); each record carries the day, and the analysis stops if one differs.
So the run cannot be ended at a convenient moment, and the trend over calendar time has five quarters, 2025Q4 to 2026Q4. The last one lacks eight days.

**Fresh sample.** 2,000 further repositories, disjoint from the cohort and from the pilot, drawn in
December 2026 by a seeded procedure from two frames, both queried through the GitHub API:

- *Frame A (code search).* Searches for instruction files by file name, sliced by file size so that
  no query exceeds the search result limit. This frame reaches repositories of any popularity,
  mostly small ones.
- *Frame B (repository search and probe).* Repository search sliced by primary language (Python,
  TypeScript, JavaScript, Go, Rust, Java, C++, C#, Ruby, PHP, Swift, Kotlin) and by six star bands
  from 50 stars upward; within each cell a seeded random subset of repositories is probed (one
  recursive file listing each) for instruction files.

Eligible repositories are public, not forks, not archived, not disabled, not mirrors, not marked as
templates, pushed to since 1 January 2026, and hold at least one instruction file of at least 200
bytes. The draw is stratified by popularity: 35% with 0 to 49 stars, 30% with 50 to 1,000 and 35%
above 1,000, with repositories spread evenly over the twelve languages in the two upper bands. These
conditions leave out projects that were abandoned or that gave up on their notes before 2026.

**The list of candidates is drawn, and nothing about it is left to choose.** On 24 December 2026, before this plan was published, every candidate was written down in the order in which
it will be looked at, from the answers that GitHub had given for the pilot and that lay on the disk. No new query was sent and no repository was opened. The list has 10,801 lines, SHA-256
`db4b7b0dc061e4c64586784805a5b37e717127236ecdfb9d0b1611a889d8f6c1` (`fullrun.py candidates`). It has one queue per language and band for the repositories that repository search
listed, and one queue for those in which code search had found an instruction file. It contains no repository of the cohort's frame and none of the pilot sample. The list itself comes out with the data, so that no
owner of a repository learns beforehand that it is in it. The walk down the list (`fullrun.py fresh`):

1. A band is filled by taking one eligible repository from each of its languages in turn, until it has its number (700 small, 600 middle, 700 popular). A repository's band is the one it was listed in.
2. When a band's languages have nothing left, it is filled from the queue of code search, where the band is decided by the stars at that moment. The small band has only this queue.
   Repositories of that queue which belong to another band are kept in order for that band.
3. If a band is still short, the others fill it: popular from middle, then small; middle from small, then popular; small from middle, then popular. This is reported with the number.
4. If the whole list runs out, the sample is smaller and the report says so. No further query is sent.
5. A repository that was renamed to one already in the study is passed over.

Which repositories end up in the sample therefore follows from the list and from what GitHub answers on the day of the walk. Every answer is stored and every decision is released.

Results are reported for the two samples pooled, with the sample as a covariate, and for each sample
alone. Neither sample is a probability sample of GitHub [@baltes2022sampling]; section 10 states
what follows from that.

### 4.3 Exclusions after sampling

Applied in this order, each with a count in the sampling funnel:

1. The repository can no longer be cloned (deleted, private, blocked).
2. The clone exceeds 6 GB without file contents or takes more than 20 minutes: recorded as too large.
3. No instruction file of at least 200 bytes, now or earlier, in the history of the default branch.
4. **Mirror files**: a second instruction file of the same repository that shares at least 80% of
   its word 5-grams with an earlier one (the same note saved under another tool's name) is left out.
   An ended file is a mirror when, at its end, it matched another instruction file of the
   repository in the same way.
5. **Copies across repositories**: an instruction file or comparison document whose text is
   identical, or shares at least 80% of its word 5-grams, with a file in another repository collected by this
   study. All collected repositories are searched, the pilot sample and the calibration slice included, because a
   boilerplate text is boilerplate whichever sample its twin is in.
   Every member of such a group is left out: a text that appears in several repositories is a
   template or generated boilerplate and does not describe any one of them [@lopes2017dejavu].
6. For history analyses only: repositories whose history walk exceeds 15 minutes of processing. The limits in minutes depend on the machine, so every repository
   that meets one is started once more at the end, alone, and the second outcome counts. Also
   claims whose file history is cut by a date-limited clone (used for repositories above 300 MB).

### 4.4 Analysis populations

- **Cross-section (RQ1).** Claims present at the latest commit (deleted files have none).
- **Claims true when written (RQ2, RQ3, RQ4).** Claims for which the pipeline returned the verdict
  *true* at the commit that introduced them. The pilot showed why: a "true" verdict was right in 40
  of 42 checked cases, a "false" verdict in 13 of 34 (pilot estimates). A claim verified true
  was about this repository, and when it later turns false something in the repository changed.
- **Claims false when written (secondary question).** Reported apart, with the correction of
  section 8.2.
- For comparison documents, claims already present when the observation window opened are
  **prevalent**: their introduction was not observed. They are excluded from the main analyses and
  included only in a sensitivity analysis with delayed entry.

### 4.5 Held-out set

Every main result, confirmatory or descriptive, is computed on repositories that had not been processed when
this plan was fixed: the 2,000 cohort repositories outside the calibration slice and the 2,000 fresh
repositories outside the pilot. 25 pilot repositories also stand in the cohort's
frame; none of them is in the held-out set (13 came up in the draw and were passed over, section 4.2). The slice and the pilot sample are pilot data. They are shown
beside the main results and enter one sensitivity analysis, in which they are added to the held-out set
(S2c); they are never part of a main number.

### 4.6 Expected numbers and power

**How the size was chosen.** The repositories of the calibration slice were treated as a population.
For each sample size, that many repositories were drawn from them with replacement 2,000 times and
every main estimate was recomputed, so that the clustering of claims, the uneven repositories and the
overlap between policies are all kept (`pipeline/src/ntr/power.py`). Standard errors of the hazard
ratios come from the fitted models and shrink with the square root of the sample size. Because a
spread measured on {{power["repositories"]}} repositories is itself uncertain, every standard error was multiplied by 1.25.
"Strict level" is 0.05 divided by four, the number of confirmatory tests: the first level of Holm's procedure (section 8.1), so that the power given is
the least the procedure has. The size was chosen when there were six tests; with four the power is a little higher and the choice stays.

{{power_table}}

Three numbers separated by strokes are for path, command and version claims. The sample is the smallest
size in this table at which all of the following hold:

1. at least 300 newly stale claims of each kind, also at the yields of the pilot sample processed again
   (per repository {{v(P.stale("path")/P.study["repositories_analysed"])}} path, {{v(P.stale("command")/P.study["repositories_analysed"])}} command and {{v(P.stale("version")/P.study["repositories_analysed"])}} version claims, against {{v(S.stale("path")/S.study["repositories_analysed"])}}, {{v(S.stale("command")/S.study["repositories_analysed"])}} and {{v(S.stale("version")/S.study["repositories_analysed"])}} on the
   slice);
2. a rate of going stale over all follow-up known to within a quarter of its value for every kind;
3. the recall of the 30-day time-to-live on path claims known to within three percentage points in both
   weightings;
4. an interval for the hazard ratio of H2d narrow enough to show practical equivalence if the true ratio
   is near 1 (a factor of 1.25 or less against limits of 1.50);
5. a power of at least 0.8 for H4 on paths at the strict level if the differences are those already seen.

That size is **4,000 repositories**, 2,000 from each sample. The first four conditions hold at 3,000. The
fifth holds there only if every repository behaves like the slice. In the pilot sample processed again
the difference by use is larger (section 2), and with half of the repositories drawn from each set
(`pipeline/src/ntr/power_h4.py`) the power by use is {{v(power_h4["by use"]["2000"])}}, {{v(power_h4["by use"]["3000"])}}, {{v(power_h4["by use"]["4000"])}} and {{v(power_h4["by use"]["6000"])}} at 2,000, 3,000, 4,000 and
6,000 repositories; by repository it is above 0.99 at each. `figures/protocol/precision_by_size.png` shows the curves. Going from 4,000 to 9,000 would narrow the
intervals by a third.

**Power if the truth is what the slice shows.** This is the answer to the question a reader should ask first, and for two of the four tests it is not comfortable.

| At 4,000 repositories and the slice's own estimate | Estimate | Shown | Shown, and kept under the label error | Answer "alike" |
|---|---|---|---|---|
| H2d, documents against notes, path | {{v(S.hr("group/path","doc")["hr"])}} | {{v(power["hazard_ratios"]["H2d comparison documents against instruction files, path"]["by_size"]["4000"]["at_the_effect_seen"]["shown"])}} | {{v(power["hazard_ratios"]["H2d comparison documents against instruction files, path"]["by_size"]["4000"]["at_the_effect_seen"]["shown_and_kept_under_E1"])}} | {{v(power["hazard_ratios"]["H2d comparison documents against instruction files, path"]["by_size"]["4000"]["at_the_effect_seen"]["alike"])}} |
| H3a, repair, commands against paths | {{v(S.hr("repair_kinds","command")["hr"])}} | {{v(power["hazard_ratios"]["H3a repair, command against path"]["by_size"]["4000"]["at_the_effect_seen"]["shown"])}} | {{v(power["hazard_ratios"]["H3a repair, command against path"]["by_size"]["4000"]["at_the_effect_seen"]["shown_and_kept_under_E1"])}} | {{v(power["hazard_ratios"]["H3a repair, command against path"]["by_size"]["4000"]["at_the_effect_seen"]["alike"])}} |
| H3b, repair, versions against paths | {{v(S.hr("repair_kinds","version")["hr"])}} | {{v(power["hazard_ratios"]["H3b repair, version against path"]["by_size"]["4000"]["at_the_effect_seen"]["shown"])}} | {{v(power["hazard_ratios"]["H3b repair, version against path"]["by_size"]["4000"]["at_the_effect_seen"]["shown_and_kept_under_E1"])}} | {{v(power["hazard_ratios"]["H3b repair, version against path"]["by_size"]["4000"]["at_the_effect_seen"]["alike"])}} |
| H2b, commands against paths (estimate, not a test) | {{v(S.hr("kinds","command")["hr"])}} | {{v(power["hazard_ratios"]["H2b command against path"]["by_size"]["4000"]["at_the_effect_seen"]["shown"])}} | {{v(power["hazard_ratios"]["H2b command against path"]["by_size"]["4000"]["at_the_effect_seen"]["shown_and_kept_under_E1"])}} | {{v(power["hazard_ratios"]["H2b command against path"]["by_size"]["4000"]["at_the_effect_seen"]["alike"])}} |

The second reviewer computed the same with a program of their own, for six tests (level 0.05 / 6), 300 samples per cell, each refitted, from the slice alone and from half slice and half pilot sample, which is the shape of the real sample:

| Smallest effect shown in four of five samples | This plan, slice | Reviewer, slice | Reviewer, half and half |
|---|---|---|---|
| H2d, factor of the interval; with label error | {{v(power["hazard_ratios"]["H2d comparison documents against instruction files, path"]["by_size"]["4000"]["interval_factor"])}}; {{v(power["hazard_ratios"]["H2d comparison documents against instruction files, path"]["by_size"]["4000"]["interval_factor_with_label_error"])}} | 1.17; 1.20 | 1.16; 1.21 |
| H3a, hazard ratio; with label error | {{v(power["hazard_ratios"]["H3a repair, command against path"]["by_size"]["4000"]["detectable_strict"])}}; {{v(power["hazard_ratios"]["H3a repair, command against path"]["by_size"]["4000"]["detectable_strict_with_label_error"])}} | 1.34; 1.40 | 1.43; 1.51 |
| H3b, hazard ratio; with label error | {{v(power["hazard_ratios"]["H3b repair, version against path"]["by_size"]["4000"]["detectable_strict"])}}; {{v(power["hazard_ratios"]["H3b repair, version against path"]["by_size"]["4000"]["detectable_strict_with_label_error"])}} | 1.32; 1.38 | 1.39; 1.44 |
| H2b, hazard ratio; with label error | {{v(power["hazard_ratios"]["H2b command against path"]["by_size"]["4000"]["detectable_strict"])}}; {{v(power["hazard_ratios"]["H2b command against path"]["by_size"]["4000"]["detectable_strict_with_label_error"])}} | 1.40; 1.60 | 1.46; 1.68 |
| H4 path, power to be supported | {{v(power["H4_with_the_rule_on_single_repositories"]["path, by use"]["4000"]["simulated_strict"])}}; with the rule on single repositories {{v(power["H4_with_the_rule_on_single_repositories"]["path, by use"]["4000"]["simulated_strict_without_any_one_repository"])}} | 0.93 to 0.96 | 0.83 to 0.88 |
| H4 command, power to be supported | 0.00 | 0.00 | 0.00 |

| Reviewer: power at the effects seen; and kept under the label error | Slice | Half and half |
|---|---|---|
| H2d | 0.16; 0.16 (59% "alike") | 1.00; 1.00 |
| H3a | 0.28; 0.28 (43% "alike") | 0.82; 0.82 |
| H3b | 1.00; 1.00 | 1.00; 1.00 |
| H2b | 0.36; 0.12 | 0.55; 0.31 |

**"Not shown" is a likely result for H2d and H3a, and it will not be read as "no effect".** Only an interval inside 0.67 to 1.50 is called alike; everything else that is not
significant is called undecided. In both cases the estimate with its interval is the result, and it is what the abstract gives. If the truth is what the slice shows, neither can be shown *and* kept under the label error as we compute it here (0.00 in our table): the
spread that the labels leave is then larger than the effect. The reviewer splits that spread in two, which events are wrong (this shrinks with more repositories) and how large the wrong share is (this does not), and arrives at 0.16 and 0.28. We keep the whole spread and plan with the cautious figure.

**What this size cannot show.** A hazard ratio between {{v(1/power["hazard_ratios"]["H3a repair, command against path"]["by_size"]["4000"]["detectable_strict"])}} and {{v(power["hazard_ratios"]["H3a repair, command against path"]["by_size"]["4000"]["detectable_strict"])}} for the repair of command against path claims (H3a) may be missed. The recall
of a time-to-live for commands is known only to four to six points. Stale commands and versions in the
comparison documents stay few (about {{power["events"]["doc/command"]["by_size"]["4000"]}} and {{power["events"]["doc/version"]["by_size"]["4000"]}} expected), so H2d is tested for paths only.

**What the rule on single repositories costs.** A result that turns on one repository will not be called established (section 8.8). On the slice some of the open
questions do. That does not disqualify them for the main study. When the sample grows eightfold, the pull of any one repository on an estimate shrinks to about an eighth, while its error
shrinks only to about a third; a single repository then has to be far more unusual to decide a result. The last rows of the table show the power with the rule included, found by drawing
samples and leaving out each repository in turn. At 4,000 repositories the
power of H4 by use is {{v(power["H4_with_the_rule_on_single_repositories"]["path, by use"]["4000"]["simulated_strict"])}} without the rule and {{v(power["H4_with_the_rule_on_single_repositories"]["path, by use"]["4000"]["simulated_strict_without_any_one_repository"])}} with it for paths, and {{v(power["H4_with_the_rule_on_single_repositories"]["command, by use"]["4000"]["simulated_strict"])}} and {{v(power["H4_with_the_rule_on_single_repositories"]["command, by use"]["4000"]["simulated_strict_without_any_one_repository"])}} for commands. The smallest hazard ratio shown in four of five samples rises from {{v(power["hazard_ratios"]["H2b command against path"]["by_size"]["4000"]["simulated_strict"])}} to {{v(power["hazard_ratios"]["H2b command against path"]["by_size"]["4000"]["simulated_strict_without_any_one_repository"])}} for H2b, from {{v(power["hazard_ratios"]["H3a repair, command against path"]["by_size"]["4000"]["simulated_strict"])}} to
{{v(power["hazard_ratios"]["H3a repair, command against path"]["by_size"]["4000"]["simulated_strict_without_any_one_repository"])}} for H3a and from {{v(power["hazard_ratios"]["H3b repair, version against path"]["by_size"]["4000"]["simulated_strict"])}} to {{v(power["hazard_ratios"]["H3b repair, version against path"]["by_size"]["4000"]["simulated_strict_without_any_one_repository"])}} for H3b, where the slice's own ratio is {{v(1/S.hr("repair_kinds","version")["hr"])}} when written as path against version. At 500 repositories the rule would cost far more: H4 for paths would fall from {{v(power["H4_with_the_rule_on_single_repositories"]["path, by use"]["500"]["simulated_strict"])}} to {{v(power["H4_with_the_rule_on_single_repositories"]["path, by use"]["500"]["simulated_strict_without_any_one_repository"])}}; for commands there is next to no power at that size with or without it.
These rows use the interval computed inside every simulated sample; the rows above them use a normal approximation with one error for all samples. At 4,000 repositories the two methods differ by
{{v(abs(power["H4_with_the_rule_on_single_repositories"]["path, by use"]["4000"]["simulated_strict"]-power["estimates"]["H4 checks per use, structural trigger minus 7-day time-to-live, by use, path"]["by_size"]["4000"]["power_strict"]))}} for paths and {{v(abs(power["H4_with_the_rule_on_single_repositories"]["command, by use"]["4000"]["simulated_strict"]-power["estimates"]["H4 checks per use, structural trigger minus 7-day time-to-live, by use, command"]["by_size"]["4000"]["power_strict"]))}} for commands, and by more at small sizes, where the intervals are lopsided.
For commands the power is that of showing that the difference by use lies *above* the margin, which is where the slice puts it. The power to find it below is 0.00.

**What the label error costs.** The table at the top does not contain it. It has two parts. Which events are wrong is chance, and its effect shrinks with more repositories. *How large* the share of wrong events is, is known only
from the labels (75 path and 45 command events for H2b), and more repositories add no labels. Version 1.1 of this plan treated the whole error as shrinking; that was wrong. Here the spread that E1 (section 8.2) adds on the slice is kept
at its full size for 4,000 repositories, which is the cautious reading. For H2b it hides every ratio nearer to 1 than {{v(power["hazard_ratios"]["H2b command against path"]["by_size"]["4000"]["label_error_alone"])}}, however many repositories there are; the reviewer, asking for four samples in five at the level of six tests,
arrives at 1.35. More labelled events would help there. That is one reason why H2b is an estimate. For H2d the label error counts little as long as both groups of files have
the same one; section 6 says how that is checked. The factor of its interval rises to {{v(power["hazard_ratios"]["H2d comparison documents against instruction files, path"]["by_size"]["4000"]["interval_factor_with_label_error"],3)}} with the error, against the 1.25 of the fourth condition above. The size stays at 4,000. This was computed after the size had been chosen; the fifth condition, which decided the size, is
about H4 and is not affected.

**If events fall short.** One rule for every comparison of hazards, confirmatory or not: with fewer than 100 events in total, or fewer
than 30 in the smallest group compared (the reference group included), it is not fitted and is reported as "too few events" with the counts. For the slope of the share
left stale the same limits hold for breaking changes, and for those left stale and those corrected. The sample is not extended after the run.

## 5. Claims: grammar

The complete rules are in `pipeline/GRAMMAR.md` (version 1.1); the tests in `pipeline/tests/`
exercise each rule. This section summarises what a reader needs to interpret the results.

### 5.1 What is a claim

A claim is a statement in a file that can be checked against the repository's tree at one commit.
The extractor reads inline code spans, fenced shell blocks, Markdown links, `@file` imports,
directory-tree diagrams, and paths written in running text with a slash and a file extension. It is deterministic: fixed patterns, no model.

| Kind | Claim types | The claim is true when |
|---|---|---|
| path | a path in inline code, a link target, an import, a path argument of a command, a line of a directory listing, an entry of a tree diagram | a file, directory or submodule exists at that path, from the repository root, the note's directory or a working directory the note states |
| command | `make` target; script of `package.json` (npm, pnpm, yarn, bun); `just` recipe; Task task; cargo alias or package; Composer script; Deno task; script file that is executed; Go package path; Python module run with `-m` | the corresponding manifest defines the name, or the file exists |
| version | a named toolchain, package manager or dependency followed by a version | the project's manifest allows that version under the matching rule of section 5.3 |

A claim mentioned several times in one file counts once.

A path claim that is only a file name without a directory ("`config.ts` holds the defaults") is true
when a file of that name exists anywhere in the repository, and is *not checkable* when none does,
because the name alone does not say where it should be. Such a claim can therefore be confirmed but
never be false when written. Bare names are left out of the denominator of RQ1 and of the share false
at introduction; both shares are also given with them. They stay in the decay analysis, where they can
become false: once a bare name was found, its disappearance is an event.

### 5.2 Three verdicts

Each claim at each commit is **true**, **false** or **not checkable**. *False* is returned only when
the repository plainly lacks the thing. Claims are *not checkable* when the text itself is not about
the repository (absolute and home paths, placeholders, globs, external packages), when the line is
hedged ("for example", "to be created"), when the target is ignored by `.gitignore`, is a known build
output or local file, or lies in a submodule, when a manifest computes its contents (a Makefile that
builds targets with macros), or when the first segment of a missing path exists nowhere in the
repository (the path was probably written about another project). Not-checkable claims are counted
and reported, and a sample of them is labelled (section 6), but they do not enter any rate.

**Loose matches.** When nothing exists at the exact place a note names, a path is also accepted if it
exists under one unambiguous longer path, or differs only in letter case. The labelling codebook is
stricter: a labeller calls a path at the wrong place false. The rate of that difference is measured
by the validation (section 6), and two analyses bound its effect: S6 keeps only claims matched exactly
when written, and S16 counts a claim as stale from the moment it is found only elsewhere.

Once a claim has been verified true, the escapes that mean "probably not about this repository" no
longer apply to it: if its target disappears, the claim is false.

### 5.3 Versions: the matching rule

A note states a version with some precision: "React 19" has one component, "Python 3.12" two. A
manifest states a constraint. The constraint is first converted to the set of versions it allows,
reading bare versions as the manifest's ecosystem does (an exact pin in `.nvmrc`; a minimum in
`go.mod`; a caret range in `Cargo.toml`).

- A **point claim** ("we use X 5") is true when some allowed version begins with the stated
  components, and false when none does. "X 5" against `^5.2.1` is true; "X 4" against `^5.2.1` is
  false (reason *major*); "X 5.1" against `~5.2.0` is false (*minor*).
- A **range claim** ("X 5+", "X 5 or later", "at least X 5") is true against a pin at or above the
  stated minimum and false against a lower pin. Against a minimum or range it is true when the
  manifest's minimum equals the stated one on the stated components, false when the manifest's
  minimum is higher, and not checkable when it is lower (the note asks for more than the manifest
  enforces, which is not an error of the note).
- Some manifests state a compilation target instead of a toolchain (Maven and Gradle compiler
  settings, the .NET target framework). Against a target a claim is true when equal, false when the
  target is newer than the stated version, and not checkable when it is older, because a newer
  toolchain can build for an older target.
- A dependency recognised only by the last part of a longer package name can confirm a claim but not
  refute one that was never confirmed.
- When no manifest states a toolchain any more, claims about it become not checkable; when a declared
  dependency is dropped, claims about its version become false.
- Constraints that cannot be read as a version set (`*`, `latest`, a URL, a workspace or git
  reference) give *not checkable*. Lock files are not consulted.
- When several manifests state the tool, one that agrees makes the claim true and the claim is then
  followed against that manifest; the claim is false only when none agrees and at least one clearly
  disagrees.

Which manifest is read for which tool is tabulated in `GRAMMAR.md`, section 4.3. Lines that speak of
a version other than the one in use (upgrades, history, supported ranges, CI images) are not read.

### 5.4 Out of scope: configured values

Ports, environment-variable names, thresholds, CI job names and branch names are not claims in this
study. They have no single authoritative place in a repository, the same value appears in several
files with different meanings, and the authoritative file is often not committed. No static rule
decides that such a claim is false without reading code. They are left to future work.

### 5.5 Claims along history

History is the first-parent history of the default branch. Each instruction file, living or ended
(section 4.1), is followed back through renames. A claim is **introduced** by the first version of
its file that contains it. Its check is re-evaluated at every later commit that changes the file or any
path the check depends on.

**Moved claims.** When a claim leaves one instruction file and the same claim appears in another in
the same commit, it is one claim that moved: its age, its state and its exposure continue. This covers
a file cut down to a pointer whose text went elsewhere, a file split into several, and a rename that
rewrote too much to be recognised. If several claims about one target leave a note together, those that say exactly the same as a claim in the other note are
paired first, and the rest in the order in which they stood. If the other note already made the claim, nothing new is counted
there, and the copy that left is censored, because the project still makes the statement.

An observation ends with exactly one of:

| End | Meaning | Role in the analysis |
|---|---|---|
| became false | the check returns *false* while the note still makes the claim | the event of RQ2 |
| corrected in the breaking commit | the claim leaves a note that lives on, in the same commit that would have made it false | competing event; with "became false" it forms the *breaking changes* of RQ3 |
| removed while true | the claim leaves the project's notes (deleted, reworded, or the note ended) while its check is still true after that commit | competing event |
| became not checkable | for example its target is now ignored or generated | censored, counted |
| left one note while another still makes it | | censored, counted |
| still true at the end of observation | | censored |

A claim that became false is then followed until it is **repaired**: the note no longer makes the
claim, or the target is restored: the check calls the claim true again, on the rules it was called true by before. If a target comes back only at another
place than the note names, it counts as restored when the checker accepts that place, whether or not the note was edited meanwhile. A stale claim that disappears only because its note ended is
counted as repaired and reported separately; the share repaired is also given without these cases. A
claim that reappears in a note after leaving it is not counted a second time.

**Breaking changes.** A breaking change is a commit after which a claim that was true would be false
as the note stood before that commit. It has two outcomes: the same commit also corrects the note
(*corrected at once*), or the note is left stale (the event of RQ2). A note that ends in the breaking
commit itself, as when a package is removed together with its own note, was neither; such claims are
counted and reported apart, because one large removal can hold hundreds of them. The closest study counts both as
staleness and reports that 61% of the fixes it saw came in the breaking commit [@ghimire2026map];
this study keeps them apart, because only the second leaves a reader with a wrong note.

### 5.6 Replication mode

For calibration only, `pipeline/src/ntr/replicate.py` implements the path-reference definitions
published by Ghimire and Damian [@ghimire2026map]: their file set, their extraction of paths from
inline code and tree diagrams, their lenient suffix match, their snapshot at the scan date and their
outcome categories. It was written from the description of the method; it shares no rule with the
main instrument and is not used for any result of this study other than the comparison in
`CALIBRATION.md`. The paper reports the cohort's path results under both definitions side by side.

## 6. Ground truth and its validation

The pipeline's verdicts are the study's measurements. Their accuracy is established by labelling a
sample of them, item by item, against the repository.

**Sample.** 545 claims and 150 history events, drawn with a fixed seed from the instruction files of
the calibration slice and the pilot repositories re-processed under grammar 1.1, before the full run.
The sixty version claims and the forty-plus-forty files that were read while the grammar was being
corrected and measured are not eligible. The slice's command and version events were also looked through
at that time; there are too few of them to leave out, which is one reason for the check on unseen
repositories below. No repository contributes more than three items to a stratum unless the stratum
cannot be filled otherwise. The strata are:

| Sheet | Items | Strata |
|---|---|---|
| claims when written | 420 | 200 path, 110 command, 110 version; within each kind 40% with the verdict *true* at the introducing commit, 40% *false*, 20% *not checkable* (a stratum that is too small is taken whole and the rest goes to *true*) |
| history events | 150 | claims true when written that the pipeline says became false: 75 path, 75 command or version; a shortfall of the latter is filled with path events and reported |
| claims still in a note | 125 | claims true when written, judged at the latest commit: 100 that the pipeline still calls true (40 path, 30 command, 30 version), from three strata (found only at another place than the note names; the target or its manifest changed since; neither), mixed with 25 it calls false so that the answer cannot be guessed |

The third sheet measures what the event sample cannot: staleness that the checker does not see. Each
stratum is weighted back to its share of all such claims.

**What a labeller sees.** For a claim: the repository, file, line and commit; the claim as extracted;
eleven lines of context; links to the file and the repository at that commit; and raw name lookups
in that commit's file list. For a claim still in a note: the same, at the
latest commit. For an event: the claim and its context when introduced, the later
commit with its subject line, links to the note and the repository after that commit, and what the
commit did to the paths involved. A labeller never sees the pipeline's verdict for a claim, and never
sees another labeller's answers.

**Questions.** For a claim: is it a statement about this repository as it is (*yes, no, unsure*);
if yes, is it true at that commit (*true, false, cannot tell*); if false, does the thing exist at
another place (*yes, no*). For an event: after this commit, does
the note still make the claim while it no longer holds (*real, not real, cannot tell*), with a reason
code when not real. The codebook defines every answer with rules and worked examples.

**Two passes, both by language models.** Two labellers worked through all items alone, from the same packet and codebook. The first pass
was made by the language model that built the pipeline and wrote the codebook (claude-opus-5-6). The second was made by another language
model (claude-sonnet-5-6) that had seen neither the first labels nor the pipeline's verdicts nor this project's history. The author directed and supervised the
study. No person labelled or checked an item. The paper says so wherever the labels are used: they are called model labels, and the agreement between the
passes is agreement between two models, which may share mistakes. A check of 100 items by the author was planned and has been dropped (`DEVIATIONS.md`).
Agreement is reported as Cohen's kappa [@cohen1960kappa] with a 95% interval from resampling items, and interpreted
with the usual caution about its dependence on category prevalence [@mchugh2012kappa; @landis1977agreement].

| Agreement of the two passes | Items | Same answer | Kappa |
|---|---|---|---|
| claims when written | {{L["agreement"]["claims_label_4_categories"]["n"]}} | {{v(L["agreement"]["claims_label_4_categories"]["agreement"],0,100)}}% | {{v(L["agreement"]["claims_label_4_categories"]["kappa"])}} ({{ci(L["agreement"]["claims_label_4_categories"]["ci95"])}}) |
| claims still in a note | {{L["agreement"]["still_label_4_categories"]["n"]}} | {{v(L["agreement"]["still_label_4_categories"]["agreement"],0,100)}}% | {{v(L["agreement"]["still_label_4_categories"]["kappa"])}} ({{ci(L["agreement"]["still_label_4_categories"]["ci95"])}}) |
| history events | {{L["agreement"]["events_3_categories"]["n"]}} | {{v(L["agreement"]["events_3_categories"]["agreement"],0,100)}}% | {{v(L["agreement"]["events_3_categories"]["kappa"])}} ({{ci(L["agreement"]["events_3_categories"]["ci95"])}}) |

Both answer sheets were to be committed before any comparison. For claims and "still" items the comparison came shortly before the commit of the second
sheet, when the sheet was complete (`DEVIATIONS.md`).

**Disagreements** ({{len(L["disagreements"]["claims"])}} claims, {{len(L["disagreements"]["still"])}} "still" items, {{len(L["disagreements"]["events"])}} events) were decided by the written rule of the codebook, each with the rule and the
reason (`validation/resolved/`). The model that decided had made the first pass and had seen both answers. The codebook's first step, each labeller
reading its own disagreements again alone, was no longer possible by then and was skipped. An item no rule decides is *cannot tell* and counts against the pipeline.

**A second, harder look at every event.** The first pass had filled in the common answer, "real", for 129 of 150 events where nothing spoke against it. All 150
were therefore looked at again, against the repository before the commit and after it, as a separate record (`validation/audit-events/`). The first pass stays as it
was. {{L["pass_A"]["events"]["path"]["real"]["k"]+L["pass_A"]["events"]["command"]["real"]["k"]+L["pass_A"]["events"]["version"]["real"]["k"]}} events were real in the first pass, {{L["pass_B"]["events"]["path"]["real"]["k"]+L["pass_B"]["events"]["command"]["real"]["k"]+L["pass_B"]["events"]["version"]["real"]["k"]}} in the second, {{L["resolved"]["events"]["path"]["real"]["k"]+L["resolved"]["events"]["command"]["real"]["k"]+L["resolved"]["events"]["version"]["real"]["k"]}} after resolution and {{L["audited"]["events"]["path"]["real"]["k"]+L["audited"]["events"]["command"]["real"]["k"]+L["audited"]["events"]["version"]["real"]["k"]}} after the second look. The last is used in every correction.

**Evidence that no model judges.** A separate small program settles items from the files of one commit alone: is the path in the tree, is the script in the manifest,
which version did the lock file resolve (`pipeline/independent/settle.py`). It shares no code with the checker, uses no model, and leaves open what needs
reading. It never answers whether a sentence is a claim about the repository at all: for that question there is only the models' judgement.

| Settled without a model | Share of the items | Same as pass A | Same as pass B | Same as the checker |
|---|---|---|---|---|
| claims when written | {{of(M["packet"]["claims/all"]["settled"])}} | {{M["packet"]["claims/all"]["same_as"]["pass-A"]["k"]}} of {{M["packet"]["claims/all"]["same_as"]["pass-A"]["n"]}} | {{M["packet"]["claims/all"]["same_as"]["pass-B"]["k"]}} of {{M["packet"]["claims/all"]["same_as"]["pass-B"]["n"]}} | {{M["packet"]["claims/all"]["same_as"]["checker"]["k"]}} of {{M["packet"]["claims/all"]["same_as"]["checker"]["n"]}} |
| claims still in a note | {{of(M["packet"]["still/all"]["settled"])}} | {{M["packet"]["still/all"]["same_as"]["pass-A"]["k"]}} of {{M["packet"]["still/all"]["same_as"]["pass-A"]["n"]}} | {{M["packet"]["still/all"]["same_as"]["pass-B"]["k"]}} of {{M["packet"]["still/all"]["same_as"]["pass-B"]["n"]}} | {{M["packet"]["still/all"]["same_as"]["checker"]["k"]}} of {{M["packet"]["still/all"]["same_as"]["checker"]["n"]}} |
| history events | {{of(M["packet"]["events/all"]["settled"])}} | {{M["packet"]["events/all"]["same_as"]["pass-A"]["k"]}} of {{M["packet"]["events/all"]["same_as"]["pass-A"]["n"]}} | {{M["packet"]["events/all"]["same_as"]["pass-B"]["k"]}} of {{M["packet"]["events/all"]["same_as"]["pass-B"]["n"]}} | {{M["packet"]["events/all"]["same_as"]["checker"]["k"]}} of {{M["packet"]["events/all"]["same_as"]["checker"]["n"]}} |

The same program was run on every breaking change of the slice and the pilot sample. Of {{M["breaking_changes"]["left stale/all"]["changes"]}} claims that the pipeline calls left stale it settles {{M["breaking_changes"]["left stale/all"]["settled"]["k"]}} and
contradicts {{M["breaking_changes"]["left stale/all"]["contradicted_of_settled"]["k"]}}; of {{M["breaking_changes"]["corrected/all"]["changes"]}} that it calls corrected at once it settles {{M["breaking_changes"]["corrected/all"]["settled"]["k"]}} and contradicts {{M["breaking_changes"]["corrected/all"]["contradicted_of_settled"]["k"]}}. Version claims are its weak side: {{M["breaking_changes"]["left stale/version"]["contradicted_of_settled"]["k"]}} of the {{M["breaking_changes"]["left stale/version"]["settled"]["k"]}} it settles are contradicted.
Two limits: one author wrote both programs, and the first version of this one was corrected in its rules after its answers had been compared with the labels
(`validation/settled/README.md`). It is repeated on the held-out set with the rules it has now.

**What is reported.** Per kind and verdict: the share of verdicts confirmed, with Wilson intervals
[@wilson1927interval], from the resolved labels, from each pass alone, and from the items on which
both passes agreed before discussion. For *not checkable* verdicts: the share that are in fact
checkable claims, and of those the share false. For events: the share that are real, per kind. For
claims still in a note: the weighted share of *true* verdicts that a labeller calls false, which is the
staleness the checker misses; it is stated beside every rate of RQ2 and every recall of RQ4. The
reasons for disagreement are tabulated. Two are already known from the pilot reading and are not
corrected in the frozen grammar: sentences that say something is absent, removed or to be avoided
("there is no `tests/` folder"), and instructions to create a file.

**No filter for sentences that are no claims.** About half of what the checker calls false when it is written is no claim about the repository, and part of that a rule could
recognise: routes of an interface that look like paths, placeholders, generated or ignored files. A filter is not built. The grammar is frozen, a filter would be a new version that needs new labels on
claims never used to design it, and it would improve only the share of claims that are false, which is not a headline. The transitions, which are, hold
far fewer such sentences (section 8.2). A filter tuned on this packet and scored on it would look better than it is.

**README and CONTRIBUTING.** All 150 events above come from instruction files. H2d compares these with README and CONTRIBUTING, and the errors of the checker may differ between
the two. So path claims of README and CONTRIBUTING that the pipeline says became false get labels of their own: up to 100 from the two sets already seen, at most three per repository, introduced inside the
window (`validation/packet-docs-v1`, {{docs["items"]}} items from {{docs["repositories"]}} repositories). They are labelled in the same way: two passes by two models that do not see each other's answers, a written resolution, and the
separate program below. {{docs["status"]}} As long as such labels are not in a computation, H2d has to give the same answer with all errors on one side and with all on the other (section 8.8).

**Check on unseen repositories.** The instrument was developed on the repositories this sample comes
from, so its accuracy there may be flattering. After the collection of the full run a further sample is drawn from the held-out set: 120 claims, 60 events, and 80 claims still in a note that the checker calls true, mixed with 20 it
calls false (path and command claims, where the labels say least about missed staleness). It is labelled under the same rules; the first pass is made by a model that did not work on the pipeline.

**Which labels every correction uses.** All of them, always: the first packet, the README and CONTRIBUTING packet and the held-out packet are added up, whatever they say
(`pipeline/src/ntr/labels.py`). The held-out packet is labelled, resolved and committed before any result is computed on the held-out repositories. For events the
answers after a second look count where there was one, otherwise the resolved ones. The figures of each packet are also shown alone. No figure replaces another after a comparison.

**Recall.** 40 instruction files (one per repository, 25 to 160 lines, spread over file types, none of
them used to correct the grammar) were read end to end by the language model that built the pipeline,
which marked every statement that is a path, command or version claim about the repository. Compared
with those marks, grammar 1.1 extracts 86% of path claims (95% interval 83 to 89; 394 of 457), 66% of
command claims (52 to 78; 33 of 50) and 45% of version claims (29 to 62; 14 of 31). Sixteen of the
seventeen missed commands belong to task runners the grammar does not read (`rake`, `mise`); the largest
group of missed paths are directory trees drawn by indentation alone. The study's results describe the
claims the extractor reads. Ten of the forty files are read again by the separate second labeller; if
that reading is not done, recall rests on one reading by one model and is reported so.

**Rules.** Labels belong to one grammar version. The scoring code refuses to combine labels, key and
pipeline of different versions. If the grammar changes after labelling, the affected strata are
labelled again (section 12).

## 7. Outcomes

### 7.1 RQ1

The share of real, checkable claims at the latest commit that are false, per kind and group, corrected with the labels (section 8.2), without bare
file names (section 5.1). The raw share that the checker flags stands beside it, named as a raw reading. It is not a finding, and it
appears in no title, abstract or figure without the corrected share.

### 7.2 RQ2

Time in days from the commit that introduced a claim to the commit that made it false, with removal
while true as a competing event and the other ends as censoring (section 5.5). Commit times are
committer times. Reported: event-free survival and cumulative incidence at 30, 90, 180 and 365 days;
events per 100 claim-months (a month is 30.44 days); hazard ratios.

**Calendar period.** The slice showed that the rate is not constant, and that has to be part of the
plan. For path claims on the slice the rate of going stale was {{v(S.cell("path","before the scan")["stale_per_100_claim_months"])}} per 100 claim-months before the scan
date (95% interval {{ci(S.cell("path","before the scan")["stale_ci"])}}) and {{v(S.cell("path","after the scan")["stale_per_100_claim_months"])}} after it ({{ci(S.cell("path","after the scan")["stale_ci"])}}); for commands {{v(S.cell("command","before the scan")["stale_per_100_claim_months"])}} and {{v(S.cell("command","after the scan")["stale_per_100_claim_months"])}}, for versions
{{v(S.cell("version","before the scan")["stale_per_100_claim_months"],1)}} and {{v(S.cell("version","after the scan")["stale_per_100_claim_months"],1)}}. What was found out about the drop:

- *Most of it is a change in what happens at a breaking change, not in how often claims break.* Breaking
  changes of path claims fell only from {{v(S.cell("path","before the scan")["breaking_per_100_claim_months"])}} to {{v(S.cell("path","after the scan")["breaking_per_100_claim_months"])}} per 100 claim-months. The share of them left stale fell
  from {{v(S.cell("path","before the scan")["share_left_stale"])}} ({{ci(S.cell("path","before the scan"))}}) to {{v(S.cell("path","after the scan")["share_left_stale"])}} ({{ci(S.cell("path","after the scan"))}}). Inside the same repositories the mean change is {{est(S.cell("path","inside repositories, after minus before"),2,1,True)}}
  ({{S.cell("path","inside repositories, after minus before")["repositories"]}} repositories).
- *It is not a step at the scan date.* By quarter the share left stale is {{v(S.left("path","2025Q4"))}}, {{v(S.left("path","2026Q1"))}}, {{v(S.left("path","2026Q2"))}}, {{v(S.left("path","2026Q3"))}} and {{v(S.left("path","2026Q4"))}}
  from the last quarter of 2025 to the last of 2026. Selection by the scan date is therefore not a
  sufficient explanation.
- *The pilot sample, which has no scan date, shows the same fall.* The share left stale is {{v(P.left("path","2025Q4"))}}, {{v(P.left("path","2026Q1"))}}, {{v(P.left("path","2026Q2"))}},
  {{v(P.left("path","2026Q3"))}} and {{v(P.left("path","2026Q4"))}} over the same quarters. As a slope that is {{est(P.slope("path"),0,1,True)}} percentage points per quarter with
  claim age in the model, and {{est(P.slope("path",INSIDE),0,1,True)}} inside repositories, against {{est(S.slope("path"),0,1,True)}} and {{est(S.slope("path",INSIDE),0,1,True)}}
  on the slice. No single repository carries this: leaving out each in turn gives {{v(P.without("RQ3 slope of the share left stale, points per quarter, path, inside repositories")["lowest"],0,1,True)}} to {{v(P.without("RQ3 slope of the share left stale, points per quarter, path, inside repositories")["highest"],0,1,True)}} inside
  repositories.
- *It holds for paths and commands, not clearly for versions.* On the slice the slope inside repositories is {{est(S.slope("command",INSIDE),0,1,True)}} for
  commands and {{est(S.slope("version",INSIDE),1,1,True)}} for versions. The second interval contains zero. For versions the slope over all
  breaking changes is {{est(S.slope("version"),0,1,True)}}, but this can come from which projects break versions in which quarter. In the pilot sample both kinds have too
  few breaking changes for a slope.
- *The rate itself is less regular.* In the pilot sample it rose until the second quarter of 2026, {{est(P.qrate("path","2026Q2"))}} per
  100 claim-months, where one repository holds much of it, and was {{v(P.qrate("path","2026Q3")["est"])}} and {{v(P.qrate("path","2026Q4")["est"])}} after.
- *It is not made by the method.* An event is dated at the commit that breaks the claim, and nothing waits for
  a later observation, so neither censoring nor the short follow-up of late quarters can lower the share.
  This was tested on synthetic repositories (section 8.7): with a constant share the pipeline shows no
  slope, and when only claim age matters the model with claim age removes the false slope that a raw
  comparison shows. When the dates of the breaking commits are shuffled inside the real repositories, the slope
  disappears.
- *A good part of it is how soon the correction comes, not whether it comes.* If a correction some days later still counts, the fall is smaller, and with 60 days it is no longer
  clear inside repositories. Paths, share not corrected in time, in %:

  | Correction counts within | 2025Q4 | 2026Q1 | 2026Q2 | 2026Q3 | 2026Q4 | Slope, claim age in the model | Slope inside repositories | The same, pilot sample |
  |---|---|---|---|---|---|---|---|---|
  | the same commit | {{S.grace("path",0)}} | {{est(P.slope("path",INSIDE),1,1,True)}} |
  | 7 days | {{S.grace("path",7)}} | {{est(P.slope("path",INSIDE,"7 days"),1,1,True)}} |
  | 30 days | {{S.grace("path",30)}} | {{est(P.slope("path",INSIDE,"30 days"),1,1,True)}} |
  | 60 days | {{S.grace("path",60)}} | {{est(P.slope("path",INSIDE,"60 days"),1,1,True)}} |

  **These four rows are the planned description, for paths, commands and versions, and none is ever reported without the other three.** The headline is therefore "corrected sooner". It becomes "corrected more often" only if
  the slope with 60 days allowed lies below zero in both models on the held-out set and passes section 8.8. Rows with days allowed use only changes that were followed that long.
- *Calendar time and the age of a note cannot be told apart inside a repository.* Both advance together. With the age of the note in the model in place of the age of the claim, the slope inside repositories on the slice is
  +2.8 (-8.1 to +13.7), a number of the second reviewer. The data cannot say whether the date matters or the maturing note. The first quarter rests on 37 repositories on the slice and 12 in the pilot sample (the reviewer's count).
- *It is not a lenient checker.* A target that is found only at another place still counts as true, and that
  happens more often after the scan. Counting all of those as stale gives a rate of {{v(S.cell("path","before the scan")["stale_or_only_elsewhere_per_100_claim_months"])}} before and {{v(S.cell("path","after the scan")["stale_or_only_elsewhere_per_100_claim_months"])}} after.
- *The label "corrected at once" is right where it was read.* In 15 of 15 items the target went and the
  claim left the note in the same commit (`validation/period-check`; read by the language model that built
  the pipeline).
- *Commits that carry a trace of a coding agent do not explain it.* Among the other commits alone the share left stale fell from {{v(S.cell("path","other commit, before the scan")["share_left_stale"])}} to {{v(S.cell("path","other commit, after the scan")["share_left_stale"])}}.
  After the scan the commits with a trace left {{v(S.cell("path","agent commit, after the scan")["share_left_stale"])}} of the breaking changes stale and the others {{v(S.cell("path","other commit, after the scan")["share_left_stale"])}}; counted by commit, {{v(S.cell("path","agent commit, after the scan")["share_of_commits_leaving_one_stale"])}} and {{v(S.cell("path","other commit, after the scan")["share_of_commits_leaving_one_stale"])}} of them left
  something stale.

Why projects came to correct their notes in the breaking commit more often is **not known**. This study
does not test a cause and will not name one.

The headline rate is therefore the rate of 2026, each quarter weighted equally, given together with the
four quarterly rates and never without them. Rates before and after the cohort's scan date are given
separately. Every model includes the calendar quarter.

### 7.3 RQ3

**Corrected at once.** The share of breaking changes (section 5.5) that the same commit also
corrected in the note, per claim, per commit and with every repository weighted equally, by quarter.

**Repair of what was left stale.** A stale claim is repaired when the note stops saying it or its target comes back. A copy that left
one note while another still says it (`merged`) is not repaired: it stays in the denominator of the share, and its follow-up ends
there. Time in days from the commit that made a claim false to its repair,
censored at the end of observation. Reported: the share repaired within 1, 30 and 180 days and overall;
the route (the note changed, the note ended, the claim went to another note, or the target came back);
the median time to repair where it is reached; hazard ratios. The share of stale claims repaired is
not compared with the 61.3% of the closest study without saying that theirs includes corrections made
in the breaking commit.

### 7.4 RQ4

**Use points.** A use is a moment at which someone works in the repository and could rely on the
note. Main definition: every first-parent commit on the default branch after the claim was
introduced, while the note makes the claim; a use at a commit sees the repository as that commit
leaves it. Sensitivity definitions: (i) only commits with a visible trace of a coding agent (author
or committer name, co-author trailer or generation footer [@robbes2026perils]); (ii) those plus
commits by automation accounts; (iii) 20 moments per instruction file drawn uniformly in time between
its first version and the latest commit (or the file's deletion), with a fixed seed. A claim is **stale at a use** when it
is false at that moment. Definition (i) is shown in the same table as the main one, because it is the
closest the history comes to a use by an agent.

**Policies.** Each policy decides, at a use, whether to flag the claim as not to be relied on.

| Policy | Rule | Parameters |
|---|---|---|
| never | nothing is flagged | |
| age limit | flag when the claim's line was last written more than D days ago; no check is run | D = 7, 30, 90, 180 |
| touched | flag when any path the claim depends on changed since the line was last written; no check is run | any change; structural change only (deleted, added, renamed) |
| check at use | run the claim's check at every use | |
| scheduled | run every claim's check on a schedule; a use sees the latest result | every 10, 50, 200 commits; every 1, 7, 30 days |
| time-to-live | keep a check's result for D days, then re-check at the next use | D = 7, 30, 90 |
| combined | re-check at the next use after a path the claim depends on, or the note itself, changed | any change; structural change only |

"Paths the claim depends on" are those the checker consulted or would consult: the claimed path and
the location that made it true, or the manifests that define the command or state the version. For a
claimed directory, a change to any file beneath it counts as a change to the directory.

**Metrics**, per policy, kind and use definition:

- **recall on stale uses**: stale uses at which the claim is flagged, divided by stale uses;
- **false-alarm rate**: uses at which a true claim is flagged, divided by uses of true claims
  (zero by construction for policies that run the check);
- **checks per use**: checks executed, divided by uses;
- **stale uses not caught per 1,000 uses**.

**Two weightings, both primary.** *By use:* totals over all repositories, which answers for a use drawn
at random and is dominated by the busiest projects. *By repository:* each repository's own value,
averaged over the repositories that have one, which answers for a project drawn at random. The slice
showed that they can differ by a factor of four and even in sign, so every number of RQ4 is given in
both, with the effective number of repositories behind it and the share contributed by the largest one.
A statement about RQ4 is made without qualification only if it holds in both.

**Interest declared.** The author maintains Holdfast, an open-source tool for agent notes that is
built on checking a claim when it is used. This study compares that design with its alternatives, so
the author has an interest in the result. Three things limit it: the recall of any policy that runs the
check is stated to be true by construction and is not offered as a finding; the policies, metrics and
hypotheses are fixed here before the held-out data are processed; and all code and claim-level data are
released, so that the comparison can be repeated with other choices.

The time one check takes is measured during the run (per kind, including any file the check had to
load) and reported as a mean per kind, so that checks per use can be converted to time.

### 7.5 Secondary

The share of newly written claims that are false at the commit that introduces them, per kind and group, corrected with the labels, under the
same rule as RQ1.

## 8. Statistical analysis plan

### 8.1 General rules

- Paths, commands and versions are analysed separately throughout.
- Every interval is a 95% percentile interval from a **bootstrap that resamples repositories**
  with replacement [@field2007bootstrap], because
  claims of one repository are not independent. For a ratio of two sums over repositories (every share, rate, recall and
  difference of checks per use) the percentiles and the bootstrap p-value are computed exactly, as the values that endless drawing would
  approach (`pipeline/src/ntr/bootstrap.py`): they depend on no random seed. The rate of 2026 is a mean of four ratios and is drawn with
  200,000 replicates, curves with 500. Limits drawn that way are printed with one decimal for versions and two for the other kinds; under other seeds the last digit stays the same
  unless the limit lies at a rounding boundary.
  Validation shares use Wilson intervals.
- **Two weightings.** Every headline estimate is given twice: pooled over claims (or uses), and with
  each repository weighted equally. For a rate this means that each claim weighs one over the number of
  claims of its repository; for a share it is the mean of the repositories' own shares. Neither is called
  the main one. If they lead to different
  conclusions, that is the conclusion. The share of events from the largest repository and from the ten
  largest, and the effective number of repositories (Kish), accompany each.
- As a further check each repository's contribution is **capped**: at most 50 claims of a kind per
  repository (a seeded random subset) for prevalence, decay and repair; in the replay no repository
  counts for more than the 95th percentile of uses per repository.
- Effect sizes with intervals are always given; no result is reported as a bare p-value.
- The four confirmatory tests (section 3) are controlled together with Holm's procedure at a family-wise error rate of 5% [@holm1979sequentially]: the smallest p-value is compared
  with 0.05 / 4, the next with 0.05 / 3, then 0.05 / 2 and 0.05, and the first that fails stops the rest. The number stays four when a test has too few events to be made. Version 1.1 controlled the
  false discovery rate instead. With one test that is nearly sure to succeed (H3b), that procedure loosens the level of the uncertain ones; Holm's keeps the chance of even one false claim at 5%.
  Whether a result is *supported* is decided in section 8.8 and nowhere else. Replications and descriptive results have intervals and no test.
- Exact counts (repositories, files, claims, events) accompany every table and figure panel.

### 8.2 Label error, and how it is carried into the results

**Shares of claims that are false (RQ1 and section 7.5).**

The raw share is flagged false divided by checkable claims. Automatic "false" verdicts include
claims that are not errors or not claims at all, and "true" verdicts include a few errors. The
estimated share of real, checkable claims that are false is therefore

  corrected = [f × P(false | flagged false) + (1 − f) × P(false | flagged true)]
              / [f × P(real | flagged false) + (1 − f) × P(real | flagged true)],

where f is the flagged share and the four probabilities are shares for that kind from the labelled sample:
"false" and "real" (a statement about this repository whose truth could be decided) as labelled in
the resolved validation samples of section 6, all packets together. For the cross-section, the flagged claims are split
into those false since they were written (validated by the claim sample) and those that became false
later (validated by the event sample), each with its own shares, and P(false | flagged true) comes from
the claims still in a note. Bare file names are outside this estimate. The interval carries both sources
of uncertainty: each bootstrap replicate over repositories is paired with one draw of each stratum's
label shares from a Dirichlet distribution with a Jeffreys prior given the validation counts. The
simpler estimate f × P(false | flagged false), the correction used in the closest study, is reported
beside it for comparison. The *not checkable* stratum is not folded into the estimate: the share of
it that is in fact checkable, and the share of that which is false, are reported next to it. Shares
are tabulated by file type, primary language, popularity band and sample; a logistic regression of
"flagged false" on these covariates with repository-clustered errors is exploratory.

*When a corrected share says something.* If the upper end of its 95% interval is more than three times the lower end, the share is reported as too
uncertain to state, and only the interval is given. This rule was written after the numbers of the slice were known. On the slice:

| Real claims that are false, % | path | command | version |
|---|---|---|---|
| at the latest commit, corrected | {{est(S.real_false("path"),1,100)}} | {{est(S.real_false("command"),1,100)}} | {{est(S.real_false("version"),1,100)}} |
| raw reading of the checker | {{est(S.false("path"),1,100)}} | {{est(S.false("command"),1,100)}} | {{est(S.false("version"),1,100)}} |
| when written, corrected | {{est(S.study["born_corrected"]["path"],1,100)}} | {{est(S.study["born_corrected"]["command"],1,100)}} | {{est(S.study["born_corrected"]["version"],1,100)}} |
| raw reading of the checker | {{est(S.study["born"]["agent/path"]["flagged_false_of_checkable"],1,100)}} | {{est(S.study["born"]["agent/command"]["flagged_false_of_checkable"],1,100)}} | {{est(S.study["born"]["agent/version"]["flagged_false_of_checkable"],1,100)}} |

**One label.** Every number corrected with labels is also computed without each single label. If one label moves it by more than a tenth, both values are given and the number supports no
statement. On the slice that is so for paths: the share at the latest commit falls from {{v(S.study["one_label_out"]["share false at the latest commit"]["path"]["est"],1,100)}}% to {{v(S.study["one_label_out"]["share false at the latest commit"]["path"]["lowest"],1,100)}}% without one label of the claims still in a note, and the share when written from {{v(S.study["one_label_out"]["share false when written"]["path"]["est"],1,100)}}% to
{{v(S.study["one_label_out"]["share false when written"]["path"]["lowest"],1,100)}}%. No number for commands or versions and no rate of going stale moves that much ({{one_label()}}).

For paths and commands nothing useful can be said about the share at the latest commit; for versions the interval is usable. The uncertainty comes from the few labels among the many claims
called true, so more repositories do not cure it. The corrected share of paths is higher than the raw one because the codebook is stricter than the checker: a path that
exists only at another place is false for a reader of the codebook.

**The rate of going stale, corrected in both directions.** Events that are not real leave, and staleness that the checker missed comes in: claims it still calls true at the latest commit and a labeller calls false. *Only a claim that was
found at the very place the note names when it was written can have been missed.* A claim that was accepted from the start on a weaker match (a file of that name somewhere else, a longer path that ends in it) never was true in the
strict sense, so it did not go stale; it belongs to the share of false claims above. The rule is applied to all claims and all labels alike ({{strict["weak"]}} of the {{strict["all"]}} labelled claims still in a note began on a weaker match).
Corrected rates over all follow-up, per 100 claim-months:

| | path | command | version |
|---|---|---|---|
| counted by the checker | {{est(S.study["decay"]["agent/path"]["stale_per_100_claim_months"])}} | {{est(S.study["decay"]["agent/command"]["stale_per_100_claim_months"])}} | {{est(S.study["decay"]["agent/version"]["stale_per_100_claim_months"],1)}} |
| corrected | {{est(S.study["decay_corrected"]["path"])}} | {{est(S.study["decay_corrected"]["command"])}} | {{est(S.study["decay_corrected"]["version"],1)}} |
| corrected, claims that began on a weaker match included (not used) | {{est(S.study["decay_corrected"]["path"]["all claims, also those never matched at the named place"])}} | {{est(S.study["decay_corrected"]["command"]["all claims, also those never matched at the named place"])}} | {{est(S.study["decay_corrected"]["version"]["all claims, also those never matched at the named place"],1)}} |

Version 1.1 gave the last row for paths and concluded that the rate may be more than twice as high. That rested on a single label, of a bare file name that had never been at the named place. What can be said is this: the labels show no
missed staleness of paths in the large strata, but **so few labels cannot exclude a higher rate**; the upper end of the interval says how much higher. It stands beside the rate. The held-out packet adds labels exactly there (section 6).

**Is a transition immune to sentences that are no claims?** The idea behind the headline is that a sentence that was never a claim does not first turn out true and then
false. The labels test it. Among claims the checker found *true* when written, the labels call {{of(nonclaims("true"),1)}} no claim at all; among those it found *false*, {{of(nonclaims("false"))}}; among the
transitions, {{of(nonclaims("events"))}}. So the assumption does not hold strictly: transitions carry fewer such sentences than claims false from the start, but more than claims that are true. Counting
every reason, {{of(wrong_events())}} of the transitions are not real. This error is carried into every result:

**Every main result under the measured event error** (`python -m ntr.robust`). The labels say how many events are wrong, not which. So events are undone at random, commit by commit, the whole
analysis is repeated, and the repetitions are combined with Rubin's rule. An undone event leaves the data, counts as still true, or counts as corrected in the
breaking commit, in the proportions the labels show. The scenarios:

- E1: the error as measured per kind, drawn anew in each of 20 repetitions; E2: the upper end of its interval ({{v(E.d["errors_used"]["path"][2],0,100)}}% for paths, {{v(E.d["errors_used"]["command"][2],0,100)}}% for commands, {{v(E.d["errors_used"]["version"][2],0,100)}}% for versions), 20 repetitions.
- E3a: the same upper end on average, falling evenly from twice that in the last quarter of 2025 to none in the last of 2026; E3b: rising in the same way.
- E4a and E4b: all errors in repositories above 1,000 stars, or all in the others, at twice the upper end; E4c: all in instruction files, none in the comparison documents; E4d: the reverse.
- E5: E3a, and in addition up to 10% of the changes called corrected at once were no breaking changes, rising from none in the first quarter.

Of {{E.n()}} main results on the slice (RQ1 left out, which carries the labels itself), so many change:

| Scenario | other direction | other conclusion (interval against the null value or margin) | moves by more than 10% |
|---|---|---|---|
{{E.table()}}

The results that change their direction or conclusion:

| Result | Claims | Main analysis | Under the error |
|---|---|---|---|
{{E.hit()}}

*The rule for the main study.* All scenarios are computed for every main result on the held-out set, from intervals that are widened by the factors of section 8.7 like those of the main analysis. A result
whose answer changes under E1 is **not established** (section 8.8); in a computation without the labels of README and CONTRIBUTING events, as here on the slice, the same holds for H2d under E4c and E4d. One that changes
under another scenario only is reported with that scenario named beside it. These rules were written after the numbers of the slice were known.

### 8.3 RQ2: decay

1. **Curves.** Kaplan-Meier estimates [@kaplan1958] of the probability that a claim has not become
   false, treating removal as censoring, and Aalen-Johansen cumulative incidence functions for
   "became false" and "removed while true" as competing events [@putter2007competing;
   @austin2016competing]. Both are shown: the first describes how fast the repository moves under a
   note that nobody edits, the second the share of claims that actually end each way. Pointwise
   intervals from the repository bootstrap. Horizons at which fewer than 30 claims remain at risk are
   not reported.
2. **Rates.** Events per 100 claim-months by calendar quarter; the mean of the four quarters of 2026 as
   the headline; and in three age bands: days 0 to 30, 31 to 180, beyond 180.
3. **Main models.** Piecewise-exponential models of the cause-specific hazard of going stale: each
   claim's follow-up is split at claim ages of 7, 30, 90, 180 and 365 days and at quarter boundaries,
   and the events are fitted by Poisson regression with the time at risk as offset, with robust standard
   errors clustered by repository. Claim age and calendar quarter are both in every model, so that a
   rate that changes over calendar time is not mistaken for ageing.
   - *Kinds (version against path as a replication, command against path as an estimate):* instruction-file claims; covariates: kind
     (reference: path), log10(stars + 1), file type (`AGENTS.md`, `CLAUDE.md`, Copilot instructions,
     other), age of the file when the claim was written (with the file; in its first 90 days; later),
     sample.
   - *Groups (H2d):* path claims (the same model for the other kinds is descriptive); covariates: group,
     log10(stars + 1), sample.
   - *Early age (replication for paths, descriptive for the others):* the first 30 days against days 31 to 180, among claims written at least
     180 days before the end of the data; covariates: log10(stars + 1), sample, calendar quarter.
   A hazard ratio between kinds also contains differences between the rules that check them: a version
   claim can fail on any release, a command only when its name goes. It is therefore described as a
   difference between kinds of claims *as checked here*.
   - *Calendar trend of the rate:* the quarter as a number, with claim age, for each kind.
   - *Few events:* a comparison is fitted only with at least 100 events in total and 30 in the smallest group compared (section
     4.6). "Copilot" are all files whose type names Copilot, `*.instructions.md` included. An age band or quarter with fewer than 5
     events joins the next lower one, the lowest joins the next higher.
4. **Checks.** (a) The same comparison inside repositories, by a conditional Poisson model that gives
   each repository its own baseline; (b) hazard ratios per age band, reported whether or not they look
   constant; (c) only claims matched exactly when written; (d) Cox models [@cox1972] with clustered
   robust errors [@lin1989robust] and tests on scaled Schoenfeld residuals [@grambsch1994], without
   calendar period; (e) the difference in restricted mean time-to-event and in cumulative incidence at
   180 days, with bootstrap intervals, since a single hazard ratio is an average that depends on
   follow-up [@hernan2010hazards]. If (a) or (c) reverses a main result, the result is reported as not
   robust. If a main model does not converge, the result is reported as "not fitted" with the reason; no other model takes its place.
5. **Competing risk.** Subdistribution-hazard regression [@fine1999] is not planned: the questions here
   concern how fast claims break while they exist, which the cause-specific hazard answers.

### 8.4 RQ3: repair

The share of breaking changes corrected at once is given with repository-bootstrap intervals, per
quarter, before and after the cohort's scan date, and inside the repositories that have breaking
changes in both periods. Its trend is the slope of a linear probability model of "left stale" on the calendar
quarter of the break (from the last quarter of 2025 on), with claim age at the break in five bands and errors
clustered by repository; once over all breaking changes and once with one level per repository. It is given with at least 100 breaking changes, 30
of them left stale and 30 corrected. The first is the main
number, the second has to agree with it for the word "fell" to be used without qualification. Both are given for the four periods of grace of section 7.2.

*Could the fall of the share left stale be an error?* On the slice the share for paths fell from {{v(S.left("path","2025Q4"),0,100)}}% to {{v(S.left("path","2026Q4"),0,100)}}% over five quarters. Two errors could imitate that, and both were tested.

- *Younger claims had less time.* Whether a change is corrected at once is decided in the breaking commit. No later observation enters, so a late quarter cannot look better for lack of time.
  The variants that do allow time use only breaks that were followed that long (S17).
- *The checker's errors changed over time.* For the share to have been flat at its last level, {{v(E.d["needed_to_explain_the_fall"]["path"]["wrong_events_needed_if_they_were_corrections"],0,100)}}% of the paths called left stale in the first quarter would have to be corrections in truth, or {{v(E.d["needed_to_explain_the_fall"]["path"]["wrong_events_needed_if_they_were_no_claims"],0,100)}}% no
  claims at all ({{v(E.d["needed_to_explain_the_fall"]["command"]["wrong_events_needed_if_they_were_corrections"],0,100)}}% and {{v(E.d["needed_to_explain_the_fall"]["command"]["wrong_events_needed_if_they_were_no_claims"],0,100)}}% for commands, {{v(E.d["needed_to_explain_the_fall"]["version"]["wrong_events_needed_if_they_were_corrections"],0,100)}}% and {{v(E.d["needed_to_explain_the_fall"]["version"]["wrong_events_needed_if_they_were_no_claims"],0,100)}}% for versions). The labels put the error at no more than {{v(E.d["errors_used"]["path"][2],0,100)}}%, {{v(E.d["errors_used"]["command"][2],0,100)}}% and {{v(E.d["errors_used"]["version"][2],0,100)}}%, and it does not
  fall over time: {{eq("2025Q4")}}, {{eq("2026Q1")}}, {{eq("2026Q2")}}, {{eq("2026Q3")}} and {{eq("2026Q4")}} labelled path events of the five quarters were not real (all kinds together: {{eq("2025Q4","all")}}, {{eq("2026Q1","all")}}, {{eq("2026Q2","all")}}, {{eq("2026Q3","all")}} and {{eq("2026Q4","all")}}). Even with twice the upper end in the first quarter, falling to none (E3a), the slope for paths is
  {{est(E.get("RQ3 trend","path","E3a"),0,1,True)}} points per quarter instead of {{est(E.get("RQ3 trend","path"),0,1,True)}}. The other versions of this slope are less safe: inside repositories, and with 30 or 60 days allowed for the correction, the interval reaches zero in that worst case (table in section 8.2).
  **For commands and versions this is not so:** under E3a their slopes are {{est(E.get("RQ3 trend","command","E3a"),0,1,True)}} and {{est(E.get("RQ3 trend","version","E3a"),0,1,True)}}, and zero is inside both intervals. Their fall
  is stated only together with this limit.
- *Without the checker.* Counting only the changes that the separate program confirms from the files alone (slice and pilot sample), the share of paths left stale is {{ml("path","2025Q4")}}, {{ml("path","2026Q1")}}, {{ml("path","2026Q2")}}, {{ml("path","2026Q3")}} and {{ml("path","2026Q4")}}%.
- *Planted data.* On synthetic repositories whose true share is flat, errors that fall to none by the last quarter were put in on purpose (section 8.7). With {{", ".join(k[1:] for k in planted["injected_errors"])}}% wrong in the
  first quarter the slope for paths is {{", ".join(v(x["adjusted_for_claim_age"],1,1,True) for x in planted["injected_errors"].values())}} points per quarter. So a fall nearly as steep as the one on the slice can be made by error alone, but only if about half
  of the first quarter's stale claims are wrong and hardly any of the last. The labels found {{eq("2025Q4")}} path events wrong in that quarter (upper end of the interval {{v(E.d["event_errors_by_quarter"]["path"]["2025Q4"]["wilson95"][1],0,100)}}%).

For claims left stale: Kaplan-Meier curves of time to repair per kind, with claims still false at the
end of observation censored; cumulative incidence of the repair routes; the share repaired on the day
of the break. H3a and H3b are tested with piecewise-exponential models of time to repair with kind, file
type, age of the file when the claim was written, log10(stars + 1), sample, time since the break and calendar quarter, clustered by
repository, with the within-repository check of 8.3. These are the covariates of the comparison of kinds in 8.3: a new
file and an old one are looked after differently, and kinds of claims are not spread evenly over the two, for repair as for decay. The model without the
age of the file is sensitivity analysis S18.

### 8.5 RQ4: policy replay

For each claim of the population the replay computes, by interval arithmetic over the commit
sequence, the number of uses, the number of stale uses and, for each policy, the stale uses flagged,
the true uses flagged and the checks executed. Totals over repositories give the four metrics;
intervals come from the repository bootstrap; differences between two policies are computed within
each bootstrap replicate.

- **H4** (a test for paths, an estimate for commands and versions): the difference in checks per use between the structural trigger and the
  7-day time-to-live, by use and by repository, each with a bootstrap p-value against the margin of
  0.02. For commands checked in a manifest there is no structural change to see, and any change of the manifest triggers. If both differences are below the margin, the p-value of the
  hypothesis is the larger of the two. If at least one is above it, the p-value is twice the smallest of those above, and it speaks against the hypothesis. Section 3 says what follows.
  Both estimates and their intervals are reported in every case.
- **Replications:** the recall of the 30-day time-to-live and of a check every 50 commits; the false-alarm
  rate and the recall of the structural touch flag against age limits of 30 and 90 days; the checks
  per use of the structural trigger. All in both weightings with intervals.

A bootstrap p-value is twice the smaller share of replicates on either side of the null value, computed exactly (section 8.1).

The policy frontier (stale uses not caught against checks per use) is drawn for all policies and
parameters, in both weightings. Every replay table carries, in its caption, the validated share of
events of that kind that are real, the weighted share of staleness the checker misses, and the largest
repository's share of the stale uses. Version tables also give the share of version claims that are
not checkable.

### 8.6 Sensitivity analyses

Each is run for the headline results of RQ1 to RQ4. All of them are shown together in one figure
(section 8.9).

| # | Choice varied | Alternative |
|---|---|---|
| S1 | repository weight | at most 50 claims of a kind per repository, drawn at random, in every analysis; by repository instead of by claim or use |
| S2 | sample | cohort alone (a); fresh sample alone (b); the slice and the pilot sample added (c) |
| S3 | copies across repositories | threshold 60% and 95% instead of 80%; all copies kept |
| S4 | use points (RQ4) | the three alternative definitions of section 7.4 |
| S5 | claims that became not checkable | counted as events; counted as the competing event |
| S6 | strictness of "true when written" | only claims matched exactly at the stated location (no match by suffix, base name or letter case) |
| S7 | tree-diagram entries | excluded |
| S8 | prevalent claims of comparison documents | included, with entry at the start of the window |
| S9 | minimum history | only repositories whose first instruction file is at least 90 days old |
| S10 | generated notes | instruction files with a generator marker in their first lines excluded |
| S11 | interval method | bias-corrected and accelerated intervals for the headline estimates |
| S12 | labels | the corrected shares recomputed from pass A alone (a), pass B alone (b), the items both passes agree on (c), and the resolved labels without the second look at the events (d) |
| S13 | comparison documents (RQ4) | the replay repeated on the comparison documents |
| S14 | notes that ended | excluded: only files that exist at the latest commit, the population a study anchored at one snapshot would see |
| S15 | repair by the end of the note | not counted as a repair |
| S16 | loose matches along history | a claim found only at another place than the note names counts as stale from then on |
| S17 | time allowed for the correction (share left stale) | a claim corrected within 1, 7, 30 or 60 days of the breaking commit does not count as left stale; only breaks followed that long are used |
| S18 | repair model | without the age of the file |

### 8.7 Controls with a known answer

**Planted truth.** Before any real number is believed, the whole chain is run on repositories made for the
purpose, whose answer is known: git histories are generated with claims, breaking commits, repairs, renames,
deleted notes and shallow clones at chosen rates, and go through the same clone, history walk, replay and
final tables as real ones (`python -m ntr.planted_report`). Five plans are used: one with planted ratios
between kinds, age bands and groups; one with no effect of any kind; one with a constant share left stale;
one with a share that falls by quarter; one where only claim age matters. The rules for passing were written
before the data sets were made and stand at the top of the program. In the sets with a constant share, errors of the checker are also put in on purpose, large in the first quarter and falling to
none: with 30% wrong in the first quarter they make a slope of {{v(planted["injected_errors"]["I30"]["adjusted_for_claim_age"],1,1,True)}} points per quarter for paths, with 50% one of {{v(planted["injected_errors"]["I50"]["adjusted_for_claim_age"],1,1,True)}}, against {{est(S.slope("path"),0,1,True)}} on the slice. {{([r[0] for r in planted["rules"] if not r[1]] == ["R3"] and "All rules passed but one") or 1/0}}.

*The rule that failed* allows a significant confirmatory test in at most 10% of the sets without any effect. {{rule["R3"][2].split("; ")[1].split(" data sets")[0]}} sets have one. Eighteen sets are too few to judge by: a procedure that errs in exactly 5% of all sets breaks the rule in 23% of such trials. So the limit was kept and the number raised, which
was written down before it was computed. Of {{fa["new_data_sets"]}} new sets without any effect {{v(fa["share"],1,100)}}% have a significant test (95% interval {{v(fa["wilson95"][1],1,100)}} to {{v(fa["wilson95"][2],1,100)}}), and {{v(fa["only_sets_with_all_three_tests"]["share"],1,100)}}% of those with enough events for all three tests ({{v(fa["only_sets_with_all_three_tests"]["wilson95"][1],1,100)}} to {{v(fa["only_sets_with_all_three_tests"]["wilson95"][2],1,100)}}). The tests are used as they are.

*The rule for a constant share* passed narrowly: a slope of {{v(pslope("flat share","crude")["mean"],1,1,True)}} points per quarter where none was planted (limit 1.0), in the direction opposite to the real one. That slope is chance: 9,000 new data sets of the same plan, made
from the generator without git, have a mean slope of -0.02 (standard error 0.02), and 1,500 made by the second reviewer +0.03 (0.04). The results are in
`validation/planted-truth/`. If a later change to the code breaks a rule, no result is reported until it is
repaired; R3 is judged by the larger number of sets from now on.

**Controls in the real data.** The expected results of N1 to N4 and P2 were written here before they were computed on any
real repository. That of P1 is meant for the held-out cohort repositories; its result on the slice was known from the
calibration.

| # | Control | Expected | If it fails |
|---|---|---|---|
| N1 | *Claims that cannot break.* Path claims whose target is the note itself, or a folder that holds the note, matched exactly when written, in notes the claim never left. While the note exists, its target exists. | No such claim goes stale (0 of 188 on the slice, 0 of 70 in the pilot sample). A real exception needs the note or its folder to have been absent for a while and to have come back; each case is read | The instrument invents staleness. The share is an estimate of how often, and is reported beside every rate. Above 1% no result is computed: the error is looked for, repaired, and the whole held-out set is processed again, which is listed as a deviation |
| N2 | *Shuffled dates.* Inside each repository the dates of the breaking commits are dealt out again at random, 5,000 times; claims broken by one commit stay together. | The slope of the share left stale inside repositories is zero on average (within 0.5 points per quarter of what the calendar mix of repositories alone produces, which is zero by construction). The real slope lies outside the central 95% of the shuffled ones if there is a trend | The slope is made by the model and is not reported |
| N3 | *Repositories split at random.* The repositories are divided into two halves by a coin, 20,000 times, and the halves are compared with the model of section 8.3, for the rate of going stale of path claims. | The hazard ratio is 1 on average (0.95 to 1.05 as geometric mean) and p < 0.05 in about 5% of the splits. Up to 10% is accepted, since few repositories hold many of the events | The standard errors are too small. Those of all comparisons are multiplied by the factor defined below, and the change is stated |
| N4 | *Claims split at random inside repositories.* The path claims of each repository are divided in two by a coin for each top-level folder they point into, 20,000 times, and compared in the same way. | As for N3 | As for N3 |
| N5 | *The same coin splits for the bootstrap.* The two halves of N3 are compared in three numbers whose intervals come from the bootstrap, for each kind of claim: the rate of going stale over all follow-up, the recall of the 30-day time-to-live by use, and the difference of H4 by use. | p < 0.05 in at most 10% of the splits for each number of the path claims | The interval of the number is widened around its estimate by the factor defined below; for H4 the p-value as well |
| P1 | *The published table, positive control.* The replication mode (section 5.6) is run on the 2,000 held-out cohort repositories, whose published outcomes were not looked at. | At least 95% of the published claims are found, at least 98% of those have the same outcome, and the share missing is within 0.6 percentage points of the published one on the same repositories | The differences are listed by cause, and the failure is named in the abstract. Nothing in the instrument is changed because of it |
| P2 | *Two ends of the scale, positive control.* The replay's policy that checks at every use, and the one that never flags. | Recall exactly 1 at exactly 1 check per use, and recall exactly 0 at 0 checks | The replay is wrong and RQ4 is not reported |

N1 to N5 and P2 are computed on the slice and the pilot sample first, and again on the held-out set, with the
same expected results.

**The correction factor.** For one comparison and one set of repositories:

1. Split the data by the coin 20,000 times. For split *i* take the estimate *e* of the difference between the halves, on a scale where no
   difference is 0 (the logarithm of a hazard ratio; the difference of two rates, recalls or costs), and the distance *r* from *e* to the end of its 95%
   interval on the side of 0 (1.96 standard errors for a hazard ratio; the percentile interval for the others).
2. The split is significant when |*e*| / *r* exceeds 1. The factor is the 95th percentile of |*e*| / *r* over the splits: with every interval widened by
   it, 5% of the splits stay significant.
3. A factor below 1 is set to 1.

All hazard ratios get one factor, the larger of N3 and N4. N5 gives one factor per number and kind of claim: that of the rate over all follow-up is used for all rates pooled by claim,
that of the 30-day time-to-live for all recalls by use, that of H4 for H4 by use. An interval is widened
around its estimate: an end *c* becomes *e* + factor × (*c* − *e*), on the logarithmic scale for hazard ratios; a p-value is the one that belongs to the widened
interval. The program's seed is fixed. With 20,000 splits another seed changes a factor by up to about 0.03; with 400, as in an earlier draft, by about 0.1. The error of the factor is small
against what it corrects. For N5 each half is given
4,000 bootstrap draws, shared by all splits.

**What the controls showed on the data already seen, and what follows.** N5 was added after the others had been
computed, and its expected result was written down before it was computed itself. The number of splits and shuffles was raised after the second
computation (`RESPONSE-TO-RECOUNT.md`), and N5 was then extended to commands and versions; the limits stayed as they were.

| Share of splits with p < 0.05 / factor | Slice | Pilot sample | Both |
|---|---|---|---|
| N3, repositories, hazard ratio | {{v(S.splits("N3"),1,100)}}% / {{v(S.factor("N3"))}} | {{v(P.splits("N3"),1,100)}}% / {{v(P.factor("N3"))}} | {{v(B.splits("N3"),1,100)}}% / {{v(B.factor("N3"))}} |
| N4, folders inside repositories, hazard ratio | {{v(S.splits("N4"),1,100)}}% / {{v(S.factor("N4"))}} | {{v(P.splits("N4"),1,100)}}% / {{v(P.factor("N4"))}} | {{v(B.splits("N4"),1,100)}}% / {{v(B.factor("N4"))}} |
| N5, rate of going stale, path | {{(S.n5("rate of going","path") is not None and v(S.n5("rate of going","path"),1,100) + "% / " + v(S.n5("rate of going","path","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(P.n5("rate of going","path") is not None and v(P.n5("rate of going","path"),1,100) + "% / " + v(P.n5("rate of going","path","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(B.n5("rate of going","path") is not None and v(B.n5("rate of going","path"),1,100) + "% / " + v(B.n5("rate of going","path","factor_on_intervals_for_5_percent"))) or "too few repositories"}} |
| N5, rate of going stale, command | {{(S.n5("rate of going","command") is not None and v(S.n5("rate of going","command"),1,100) + "% / " + v(S.n5("rate of going","command","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(P.n5("rate of going","command") is not None and v(P.n5("rate of going","command"),1,100) + "% / " + v(P.n5("rate of going","command","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(B.n5("rate of going","command") is not None and v(B.n5("rate of going","command"),1,100) + "% / " + v(B.n5("rate of going","command","factor_on_intervals_for_5_percent"))) or "too few repositories"}} |
| N5, rate of going stale, version | {{(S.n5("rate of going","version") is not None and v(S.n5("rate of going","version"),1,100) + "% / " + v(S.n5("rate of going","version","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(P.n5("rate of going","version") is not None and v(P.n5("rate of going","version"),1,100) + "% / " + v(P.n5("rate of going","version","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(B.n5("rate of going","version") is not None and v(B.n5("rate of going","version"),1,100) + "% / " + v(B.n5("rate of going","version","factor_on_intervals_for_5_percent"))) or "too few repositories"}} |
| N5, recall of the 30-day time-to-live, by use, path | {{(S.n5("recall of the 30","path") is not None and v(S.n5("recall of the 30","path"),1,100) + "% / " + v(S.n5("recall of the 30","path","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(P.n5("recall of the 30","path") is not None and v(P.n5("recall of the 30","path"),1,100) + "% / " + v(P.n5("recall of the 30","path","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(B.n5("recall of the 30","path") is not None and v(B.n5("recall of the 30","path"),1,100) + "% / " + v(B.n5("recall of the 30","path","factor_on_intervals_for_5_percent"))) or "too few repositories"}} |
| N5, recall of the 30-day time-to-live, by use, command | {{(S.n5("recall of the 30","command") is not None and v(S.n5("recall of the 30","command"),1,100) + "% / " + v(S.n5("recall of the 30","command","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(P.n5("recall of the 30","command") is not None and v(P.n5("recall of the 30","command"),1,100) + "% / " + v(P.n5("recall of the 30","command","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(B.n5("recall of the 30","command") is not None and v(B.n5("recall of the 30","command"),1,100) + "% / " + v(B.n5("recall of the 30","command","factor_on_intervals_for_5_percent"))) or "too few repositories"}} |
| N5, recall of the 30-day time-to-live, by use, version | {{(S.n5("recall of the 30","version") is not None and v(S.n5("recall of the 30","version"),1,100) + "% / " + v(S.n5("recall of the 30","version","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(P.n5("recall of the 30","version") is not None and v(P.n5("recall of the 30","version"),1,100) + "% / " + v(P.n5("recall of the 30","version","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(B.n5("recall of the 30","version") is not None and v(B.n5("recall of the 30","version"),1,100) + "% / " + v(B.n5("recall of the 30","version","factor_on_intervals_for_5_percent"))) or "too few repositories"}} |
| N5, H4 difference, by use, path | {{(S.n5("H4 difference","path") is not None and v(S.n5("H4 difference","path"),1,100) + "% / " + v(S.n5("H4 difference","path","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(P.n5("H4 difference","path") is not None and v(P.n5("H4 difference","path"),1,100) + "% / " + v(P.n5("H4 difference","path","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(B.n5("H4 difference","path") is not None and v(B.n5("H4 difference","path"),1,100) + "% / " + v(B.n5("H4 difference","path","factor_on_intervals_for_5_percent"))) or "too few repositories"}} |
| N5, H4 difference, by use, command | {{(S.n5("H4 difference","command") is not None and v(S.n5("H4 difference","command"),1,100) + "% / " + v(S.n5("H4 difference","command","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(P.n5("H4 difference","command") is not None and v(P.n5("H4 difference","command"),1,100) + "% / " + v(P.n5("H4 difference","command","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(B.n5("H4 difference","command") is not None and v(B.n5("H4 difference","command"),1,100) + "% / " + v(B.n5("H4 difference","command","factor_on_intervals_for_5_percent"))) or "too few repositories"}} |
| N5, H4 difference, by use, version | {{(S.n5("H4 difference","version") is not None and v(S.n5("H4 difference","version"),1,100) + "% / " + v(S.n5("H4 difference","version","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(P.n5("H4 difference","version") is not None and v(P.n5("H4 difference","version"),1,100) + "% / " + v(P.n5("H4 difference","version","factor_on_intervals_for_5_percent"))) or "too few repositories"}} | {{(B.n5("H4 difference","version") is not None and v(B.n5("H4 difference","version"),1,100) + "% / " + v(B.n5("H4 difference","version","factor_on_intervals_for_5_percent"))) or "too few repositories"}} |

On the slice N1 to N5, P1 and P2 came out as expected: {{S.controls["N1 claims that cannot break"]["went_stale"]}} of {{S.controls["N1 claims that cannot break"]["claims"]}} claims that cannot break went stale; shuffled dates gave mean slopes of
{{v(S.n2("path")["mean_slope"],2,1,True)}}, {{v(S.n2("command")["mean_slope"],2,1,True)}} and {{v(S.n2("version")["mean_slope"],2,1,True)}} points. The real slope lies outside the shuffled ones for paths and commands, and inside them for versions ({{v(S.n2("version")["real_slope"],1,1,True)}} against
{{ci(S.n2("version")["middle_95"],1,1,True)}}). On the pilot sample N3 and N4 failed: few repositories hold
most of the events there, and the clustered standard errors are too small. N1, N5, P2 and N2 for paths came out as expected; N2 for the other two kinds has too few breaking changes.

What follows, fixed here whatever the held-out set shows: **every standard error of a hazard ratio is multiplied by the factor for hazard ratios,
and the intervals of rates, recalls and H4 pooled by claim or use are widened by their own factors, all measured on the same data and never below 1.** The confirmatory
p-values and intervals are the corrected ones; the uncorrected ones are shown beside them. The numbers in section 2 are uncorrected. With the
correction H2d on the pilot sample is {{est(P.corrected_test("H2d"))}} instead of {{est(P.hr("group/path","doc"))}}. The power calculation of section 4.6 allows for a factor of 1.25. A
larger one on the held-out set would mean less power than planned, and the report will say so.

*The limit of N2.* With the 500 shuffles of the first computation the mean slope for versions in the pilot sample was outside the limit of 0.5 points. The mean of so few
shuffles of few breaking changes has an error of its own that the limit did not allow for. The limit is therefore 0.5 points or three
standard errors of the mean, whichever is larger; this was decided after seeing that result.

### 8.8 From numbers to verdicts

Only one program calls a result supported, contradicted, alike, replicated or not established (`pipeline/src/ntr/verdict.py`). It computes nothing new. It reads the results of the programs named below, applies the rules of this section, and
stops if a result it needs is missing. No other program prints these words, and a test checks that. It was tried on made-up results: one that a single repository decides, one that only the label error decides, and one
in which the two samples disagree. All come out as not established (`pipeline/tests/test_verdict.py`).

**For each confirmatory test:**

1. *The answer.* Supported, contradicted, alike or undecided, as in section 3, from the p-value and the interval with the factors of section 8.7, at the level that Holm's procedure gives this test.
2. *Without any single repository.* The estimate, its interval and its p-value are computed again with each repository left out, and the answer is given again at the same level.
3. *With the label error.* The answer is given again from the combined repetitions of E1 (section 8.2). H2d compares two groups of files. In the full run each group's error comes from its own labels
   (section 6). Where a computation lacks the labels of README and CONTRIBUTING events, as the one on the slice does, H2d also has to give the same answer under E4c and E4d.
4. *In the two samples.* The cohort and the fresh sample are analysed alone. If their estimates differ from each other at the 5% level and lie on opposite sides of the null value, the samples contradict each
   other. If they differ and lie on the same side, the answer stands, the two values are given and no pooled size.

If step 2, 3 or 4 gives another answer, the verdict is **not established**, and the reason is named: the repository, the label error, or the samples. This holds in both directions: an effect that one repository carries is not claimed, and
"alike" that depends on one repository is not claimed either. A result that is not established is not a finding: it does not appear in the title, the abstract or the conclusion, and stands in the results section only under this name.
Its p-value stays in Holm's procedure as it is. A result that was undecided stays undecided, whatever the steps say.

**For each finding of the slice** (section 3, replications) the answer is *replicated* when all its intervals lie on the expected side, *the opposite* when one lies on the other side, and *not replicated* otherwise. Steps 2 to 4 apply in the same way.

**For numbers without a null value** (rates, shares, recalls): if leaving out one repository, or E1, moves the estimate outside its own 95% interval, the number is not established. It is then given only with the value it moves to.

**How a repository is left out** (`python -m ntr.influence`). Shares, rates, recalls, checks per
use and the slopes are computed again exactly without each repository. Hazard ratios are computed by the one-step approximation for every
repository, and fitted again for the ten that pull hardest and for every other one that would carry the interval across the null value at any level a test can get. For each number the report gives the lowest and the
highest value reached, the repository that moves it most, and the value without the five strongest
together. If only leaving out those five changes the answer, the result stands and is said to **rest on few**; the five are picked because they pull hardest, so this is a stress test and not an estimate.

*On the data already seen* the program gives, for the slice:

| | Verdict on the slice alone | Notes |
|---|---|---|
{{verdict_rows()}}

"Replicated" in this table only says that the rule is met on the data the finding came from. The notes name what would change an answer; an undecided answer stays undecided.

{{slice_note()}}

On the pilot sample H2d for paths, {{est({"est": P.without("H2d hazard ratio, comparison documents against instruction files, path")["estimate"], "ci": P.without("H2d hazard ratio, comparison documents against instruction files, path")["ci"]})}}, turns on
{{P.turns("H2d hazard ratio, comparison documents against instruction files, path",3)}}. The two samples gave different answers there: {{est(S.corrected_test("H2d"))}} on the slice and {{est(P.corrected_test("H2d"))}} in the pilot sample. By the rule of step 4 {{h2d_samples()}}.

These answers on the data already seen are a reason to ask the questions of more data and not to drop them. Section 4.6 gives the power at 4,000 repositories with these rules applied.

### 8.9 When analyses disagree

One figure shows every headline result under every choice of section 8.6, one column per result and one row
per choice, with the main estimate as a line through all rows. It is part of the paper, not of a supplement.
A result is called **robust** if its direction and its conclusion (which side of the null value or margin its
interval lies on) are the same under every choice and in both weightings. For a number without a null value (a share, a
rate, a recall) a row is said to differ when it lies outside the main 95% interval. Otherwise the rows that differ are
named in the text beside the result, and the abstract does not state it without that qualification. No choice is
dropped from the figure, and no choice is added after the held-out data are seen without being marked as such.

*On the slice* {{robust}} of {{len(sens["results"])}} results are robust. The others, with the choices that change them:

| Result | Claims | Differs under |
|---|---|---|
{{differing()}}

"By repository" and "inside repositories" are the second weighting and the stratified model. Most changes come from the weighting and from what is counted as a use, not from how claims are read or
copies are treated. A table for the main study in this form stands beside its figure.

The label error has scenarios of its own, E1 to E5 (section 8.2). They are reported in a table beside the figure.

### 8.10 Could a careful reader have known it?

Before the counted run two readers, both language models that have seen nothing of the project, get {{forecast["questions"]}} questions whose answers the run will give, with the definitions and no result
(`forecast/packet-forecast-v1`). Their sheets are sealed by hash before anything is compared. How they are scored was fixed before a reader had the packet
(`forecast/SCORING.md`). The paper reports for each question whether it was foreseen. What a reader foresaw is called measured, never surprising.

## 9. Planned figures and tables

Figures, one palette, readable in greyscale, exact n on every panel:

1. Sampling funnel for both samples, with every exclusion of section 4.3.
2. The claim taxonomy with one real example per type.
3. Calibration: published values, replication mode and main instrument on the same projects.
4. RQ1: the corrected share of false claims per kind with its interval, the raw reading as a small mark beside it.
5. RQ2: event-free survival per kind with intervals, and the quarterly rates.
6. RQ2: cumulative incidence of "became false" and "removed while true" per kind.
7. RQ2: hazard ratios (forest plot) for the models of 8.3.
8. RQ3: breaking changes per quarter, corrected at once against left stale; time to repair per kind.
9. RQ4: the policy frontier per kind in both weightings, stale uses not caught per 1,000 uses against
   checks per use.
10. RQ4: recall against false-alarm rate for the policies that run no check.
11. Validation: verdicts confirmed per kind and verdict, both model passes, and what the separate program settles without a model.
12. One claim's life in one well-known repository, as a timeline.
13. Every headline result under every choice of section 8.6 (section 8.9). The version for the slice is
    `figures/protocol/sensitivity_calib.png`.

Tables: sample description; claim counts by type, verdict and reason; validation results with kappa;
decay and repair estimates; model coefficients with diagnostics; the full replay table for every
policy, parameter and use definition; the controls of section 8.7 with expected and found results; every
headline number without its strongest repository and without the five strongest (section 8.8); the list of deviations.

## 10. Threats to validity

**Construct.** "False" means that a static check fails, not that an agent was harmed. A command
claim is checked for the existence of its target, not for whether the command succeeds. A claim can
be true and still misleading, and false and harmless. A use is approximated by a commit; real agents
read notes at moments the history does not record. The alternative use definitions bound this, but
none is a record of actual reads.

**Measurement.** The extractor misses claims (recall is measured and reported) and the checker's
"false" verdicts include non-errors (precision is measured per kind). Restricting the main analyses
to claims verified true when written removes most extraction errors from decay, repair and replay,
at the price of leaving out claims that were wrong from the start; these are reported separately.
Events can still be artefacts: a target that moved to a place the note's wording still covers. The
event sample measures how often, and the sample of claims still in a note measures the opposite error.
All labels were made by language models, and no label was checked one by one by a person: two models can
agree and both be wrong. The separate program of section 6 settles only part of the items, and not whether a sentence is a claim. The items on which the
passes disagreed were decided by the model that had built the pipeline. Not-checkable claims are excluded from rates; if they go stale at a
different rate, the rates do not describe them.

**Internal.** Squash merges and rewritten history hide intermediate states; first-parent history is
what the default branch showed, not everything that happened. Commit times can be wrong or reordered;
times are made non-decreasing along the history for the replay. Rename following can lose a file's
early history; such claims appear as introduced later than they were. A claim that is reworded while it
moves to another note is counted as one removed and one new. In a date-limited clone only notes that
ended inside the clone's window are seen. The rate of going stale changed during the study period for
reasons this study can describe but not explain (section 7.2); results are therefore dated, and no
rate is projected forward. Claims of one repository
fail together; all inference is by repository. The comparison documents differ from instruction files in
age and purpose; the comparison is restricted to claims added during the same window, and remains
observational.

**External.** Public GitHub repositories with instruction files in 2026; no private code. The cohort
over-represents projects that adopted agent tooling early; the fresh sample is stratified, not
proportional, so pooled figures describe these 4,000 repositories and no wider population; every result is also given for each sample alone. Repositories that were deleted
between the cohort's scan and this study are lost, which may favour maintained projects. The largest
repositories are analysed from a date-limited history or excluded by the size and time limits; both
counts are reported.

**Analysis.** The hypotheses, policies and models were settled after seeing the pilot and the
calibration slice; the tests are therefore run on the held-out set, and what the slice had already
answered is listed in section 2 and not tested. Many descriptive comparisons are made; only the four
listed tests are confirmatory. Two of them are more likely than not to end as undecided if the truth is what the slice shows (section 4.6).

**Interest.** The author maintains a tool built on one of the compared policies (section 7.4).

## 11. Ethics and data release

Only public data are used. Repositories are cloned read-only without file contents; nothing is
checked out and no code from a studied repository is executed. Text inside studied repositories,
including text addressed to AI agents, is treated as data. Nothing is posted to any repository,
issue tracker or person as part of the study. API use stays within GitHub's rate limits and every
response is cached so that no request is repeated.

No personal data are collected. Commit author and committer names and addresses are read only to set
two flags per commit (automation account; visible agent trace) and are never stored.

Released with the paper: the pipeline and its tests (MIT licence); this protocol, the grammar and the
codebook; the repository lists with commit hashes; the claim-level tables (repository, file, line,
claim type, target, verdicts, commit hashes, durations); the validation items with both answer sheets
and the resolved labels; and the code that produces every figure and table (data and text under CC
BY 4.0). The released tables contain the short strings that are the claims (a path, a command, a
version) and identify their source by repository and commit; whole files are not redistributed. The
cohort list is derived from the dataset of Galster et al. under its CC BY 4.0 licence, with
attribution. The replication package of Ghimire and Damian carries no licence; none of its code or
data is redistributed, and only aggregate comparisons with its published numbers are reported. A
repository owner can ask for removal from the released tables.

## 12. Deviations

A deviation is any change, after the date of the public copy of this document, to: a research question or hypothesis;
a sampling or exclusion rule; a population definition; the grammar or the checks; an outcome
definition; a policy or its parameters; a model, test, interval method or the confirmatory family;
or the validation design.

Each deviation is recorded in `DEVIATIONS.md` in the same repository, in the commit that makes the
change, with: the date; what was planned; what was done; why; whether the affected results had been
seen when the decision was taken; and the effect on the results, shown by reporting the planned
analysis next to the changed one wherever the planned one can still be run.

Specific rules:

- A change to the grammar or the checks raises the grammar version. All data are re-processed under
  the new version, the validation strata affected by the change are labelled again, and results
  under the version it replaces are reported in an appendix.
- Fixing a defect in code that does not change any definition (a crash, a performance problem) is
  not a deviation; it is listed in the change log with the commit.
- Analyses added after seeing results are labelled exploratory and never enter the confirmatory
  family.

## References

Citation keys in the text (`[@key]`) refer to these entries, which are generated from `references.bib`.

- <a id="aghajani2019unveiled"></a>[aghajani2019unveiled] Emad Aghajani, Csaba Nagy, Olga Lucero Vega-Marquez, Mario Linares-Vasquez, Laura Moreno, Gabriele Bavota, et al. (2019). Software Documentation Issues Unveiled. *2019 IEEE/ACM 41st International Conference on Software Engineering (ICSE)*, 1199–1210. https://doi.org/10.1109/icse.2019.00122
- <a id="austin2016competing"></a>[austin2016competing] Peter C. Austin, Douglas S. Lee and Jason P. Fine (2016). Introduction to the Analysis of Survival Data in the Presence of Competing Risks. *Circulation* 133(6), 601–609. https://doi.org/10.1161/circulationaha.115.017719
- <a id="baltes2022sampling"></a>[baltes2022sampling] Sebastian Baltes and Paul Ralph (2022). Sampling in software engineering research: a critical review and guidelines. *Empirical Software Engineering* 27(4). https://doi.org/10.1007/s10664-021-10072-8
- <a id="chakrabarti2026growing"></a>[chakrabarti2026growing] Kushal Chakrabarti (2026). Why Does CLAUDE.md Keep Growing? Catastrophic Remembering in Agentic Coding. arXiv:2608.11095.
- <a id="chao2026stale"></a>[chao2026stale] Hanxiang Chao, Yihan Bai, Rui Sheng, Tianle Li and Yushi Sun (2026). STALE: Can LLM Agents Know When Their Memories Are No Longer Valid?. arXiv:2605.06527.
- <a id="chatlatanagulchai2026readmes"></a>[chatlatanagulchai2026readmes] Worawalan Chatlatanagulchai, Hao Li, Yutaro Kashiwa, Brittany Reid, Kundjanasith Thonglek, Pattara Leelaprute, et al. (2026). Agent READMEs: An Empirical Study of Context Files for Agentic Coding. *ACM Transactions on Software Engineering and Methodology* 35(11), 1–38. https://doi.org/10.1145/3840295
- <a id="cohen1960kappa"></a>[cohen1960kappa] Jacob Cohen (1960). A Coefficient of Agreement for Nominal Scales. *Educational and Psychological Measurement* 20(1), 37–46. https://doi.org/10.1177/001316446002000104
- <a id="cox1972"></a>[cox1972] D. R. Cox (1972). Regression Models and Life-Tables. *Journal of the Royal Statistical Society Series B: Statistical Methodology* 34(2), 187–202. https://doi.org/10.1111/j.2517-6161.1972.tb00899.x
- <a id="denisovblanch2026markdown"></a>[denisovblanch2026markdown] Yegor Denisov-Blanch, Shyam Agarwal, Pavel Azaletskiy, Hao He, Rylan Schaeffer, Brando Miranda, et al. (2026). A Few Pages of Markdown: Committed AI Configuration and Lower Quality Cost after Coding-Agent Adoption. *Proceedings of the 41st IEEE/ACM International Conference on Automated Software Engineering*, 3176–3187. https://doi.org/10.1145/3832783.3837546
- <a id="field2007bootstrap"></a>[field2007bootstrap] C. A. Field and A. H. Welsh (2007). Bootstrapping Clustered Data. *Journal of the Royal Statistical Society Series B: Statistical Methodology* 69(3), 369–390. https://doi.org/10.1111/j.1467-9868.2007.00593.x
- <a id="fine1999"></a>[fine1999] Jason P. Fine and Robert J. Gray (1999). A Proportional Hazards Model for the Subdistribution of a Competing Risk. *Journal of the American Statistical Association* 94(446), 496–509. https://doi.org/10.1080/01621459.1999.10474144
- <a id="galster2026configuring"></a>[galster2026configuring] Matthias Galster, Seyedmoein Mohsenimofidi, Jai Lal Lulla, Muhammad Auwal Abubakar, Christoph Treude and Sebastian Baltes (2026). Configuring Agentic AI Coding Tools: An Exploratory Study. *Proceedings of the 3rd ACM International Conference on AI-Powered Software*, 11–20. https://doi.org/10.1145/3805760.3814887
- <a id="galster2026dataset"></a>[galster2026dataset] Matthias Galster, Seyedmoein Mohsenimofidi, Levi Böhme, Jai Lal Lulla, Muhammad Auwal Abubakar, Christoph Treude, et al. (2026). A Dataset of Agentic AI Coding Tool Configurations. *Proceedings of the 3rd ACM International Conference on AI-Powered Software*, 314–322. https://doi.org/10.1145/3805760.3814922
- <a id="ghimire2026map"></a>[ghimire2026map] Bachan Ghimire and Daniela Damian (2026). Does the Agent's Map Match the Territory? Architectural Claims in AI Agent Context Files and Their Fit with the Code. arXiv:2611.29916.
- <a id="grambsch1994"></a>[grambsch1994] Patricia M. Grambsch and Terry M. Therneau (1994). Proportional hazards tests and diagnostics based on weighted residuals. *Biometrika* 81(3), 515–526. https://doi.org/10.1093/biomet/81.3.515
- <a id="hernan2010hazards"></a>[hernan2010hazards] Miguel A. Hernán (2010). The Hazards of Hazard Ratios. *Epidemiology* 21(1), 13–15. https://doi.org/10.1097/ede.0b013e3181c1ea43
- <a id="holm1979sequentially"></a>[holm1979sequentially] Sture Holm (1979). A Simple Sequentially Rejective Multiple Test Procedure. *Scandinavian Journal of Statistics* 6(2), 65–70. https://www.jstor.org/stable/4615733
- <a id="hsu2026eagraph"></a>[hsu2026eagraph] Hwai-Jung Hsu, Cheng-Jan Chi and Hanna Everett (2026). EA-Graph: Artifact-Anchored Verification Memory for Coding Agents under Upstream Drift. arXiv:2608.04278.
- <a id="hu2026trustgap"></a>[hu2026trustgap] Jundong Hu and Shekar Ramachandran (2026). The Memory Trust Gap: Reliance on Stale Evidence Across Model Scales in LLM Agents. arXiv:2609.01852.
- <a id="kaplan1958"></a>[kaplan1958] E. L. Kaplan and Paul Meier (1958). Nonparametric Estimation from Incomplete Observations. *Journal of the American Statistical Association* 53(282), 457–481. https://doi.org/10.1080/01621459.1958.10501452
- <a id="landis1977agreement"></a>[landis1977agreement] J. Richard Landis and Gary G. Koch (1977). The Measurement of Observer Agreement for Categorical Data. *Biometrics* 33(1), 159. https://doi.org/10.2307/2529310
- <a id="lin1989robust"></a>[lin1989robust] D. Y. Lin and L. J. Wei (1989). The Robust Inference for the Cox Proportional Hazards Model. *Journal of the American Statistical Association* 84(408), 1074–1078. https://doi.org/10.1080/01621459.1989.10478874
- <a id="liu2026concord"></a>[liu2026concord] Yingying Liu, Junzhou Fang and Chenxiong Qian (2026). When Agent Context Goes Stale: Incoherence in Volatile Agent Context. arXiv:2610.05281.
- <a id="lopes2017dejavu"></a>[lopes2017dejavu] Cristina V. Lopes, Petr Maj, Pedro Martins, Vaibhav Saini, Di Yang, Jakub Zitny, et al. (2017). DéjàVu: a map of code duplicates on GitHub. *Proceedings of the ACM on Programming Languages* 1(OOPSLA), 1–28. https://doi.org/10.1145/3133908
- <a id="mchugh2012kappa"></a>[mchugh2012kappa] Mary L. McHugh (2012). Interrater reliability: the kappa statistic. *Biochemia Medica*, 276–282. https://doi.org/10.11613/bm.2012.031
- <a id="mehtiyev2026stale"></a>[mehtiyev2026stale] Tural Mehtiyev, Biruk Tadesse, Lawrence Arkoh and Wesley Assunção (2026). When Instruction Files Go Stale: Documentation Debt and Hidden Cost in Coding Agents. arXiv:2611.09802.
- <a id="mohsenimofidi2026context"></a>[mohsenimofidi2026context] Seyedmoein Mohsenimofidi, Matthias Galster, Christoph Treude and Sebastian Baltes (2026). Context Engineering for AI Agents in Open-Source Software. *Proceedings of the 23rd International Conference on Mining Software Repositories*, 194–198. https://doi.org/10.1145/3793302.3793350
- <a id="putter2007competing"></a>[putter2007competing] H. Putter, M. Fiocco and R. B. Geskus (2007). Tutorial in biostatistics: competing risks and multi‐state models. *Statistics in Medicine* 26(11), 2389–2430. https://doi.org/10.1002/sim.2712
- <a id="ren2026certificate"></a>[ren2026certificate] Dawei Ren and Yan Zhang (2026). When Nothing Announces the Change: Derivation-Certificate Memory under Silent Environment Drift. arXiv:2611.40585.
- <a id="robbes2026perils"></a>[robbes2026perils] Romain Robbes, Théo Matricon, Thomas Degueule, Andre Hora and Stefano Zacchiroli (2026). Promises, Perils, and (Timely) Heuristics for Mining Coding Agent Activity. *Proceedings of the 23rd International Conference on Mining Software Repositories*, 496–507. https://doi.org/10.1145/3793302.3793375
- <a id="sheikh2026carrier"></a>[sheikh2026carrier] Rayaan Sheikh (2026). Same Stale Fact, Different Carrier: Where Outdated Repository Context Misleads Coding Agents. arXiv:2612.33355.
- <a id="singh2026churnbench"></a>[singh2026churnbench] Vivek Kumar Singh, Preeti Priyam and Gautam Bhowmick (2026). ChurnBench: A Drift-Aware Benchmark Demonstrating That Refresh Scheduling, Not Cache Age, Governs Staleness in Agentic AI. arXiv:2609.11515.
- <a id="tan2024docer"></a>[tan2024docer] Wen Siang Tan, Markus Wagner and Christoph Treude (2024). Detecting outdated code element references in software repository documentation. *Empirical Software Engineering* 29(1). https://doi.org/10.1007/s10664-023-10397-6
- <a id="treude2026contextrot"></a>[treude2026contextrot] Christoph Treude and Sebastian Baltes (2026). Context Rot in AI-Assisted Software Development: Repurposing Documentation Consistency for AI Configuration Artifacts. arXiv:2606.09090.
- <a id="wang2026amvguard"></a>[wang2026amvguard] Yiqi Wang, Yifei Wang, Jiaqi Zhang, Zhangkai Wu, Yiqun Duan, Taotao Cai, et al. (2026). When Is a Memory Safe Enough to Act On? Action-Conditioned Verification for Long-Lived Agents. arXiv:2610.31446.
- <a id="wang2026tether"></a>[wang2026tether] Yiqi Wang, Jinqian Ju, Jiaqi Zhang, Zhangkai Wu, Yiqun Duan, Zequn Sun, et al. (2026). Memories That Outlive Their Reasons: Dependency-Tethered Memory for Tool-Using LLM Agents. arXiv:2610.25123.
- <a id="wen2019inconsistencies"></a>[wen2019inconsistencies] Fengcai Wen, Csaba Nagy, Gabriele Bavota and Michele Lanza (2019). A Large-Scale Empirical Study on Code-Comment Inconsistencies. *2019 IEEE/ACM 27th International Conference on Program Comprehension (ICPC)*, 53–64. https://doi.org/10.1109/icpc.2019.00019
- <a id="wilson1927interval"></a>[wilson1927interval] Edwin B. Wilson (1927). Probable Inference, the Law of Succession, and Statistical Inference. *Journal of the American Statistical Association* 22(158), 209–212. https://doi.org/10.1080/01621459.1927.10502953
- <a id="wu2026contracts"></a>[wu2026contracts] Michael Wu and Arquimedes Canedo (2026). Invalidation Contracts for Cross-Episode Agent Memory. arXiv:2609.00243.
- <a id="wu2026errand"></a>[wu2026errand] Beining Wu, Zihao Ding and Jun Huang (2026). ERRAND: Budgeted Maintenance of Agent Memory. arXiv:2609.29545.
- <a id="xu2026override"></a>[xu2026override] Xiaonan Xu and Wenjing Wu (2026). Stale Instruction Files Override the Code in Coding Agents: A One-Sentence Fix. arXiv:2610.30571.
- <a id="zarzycki2026census"></a>[zarzycki2026census] Pawel Zarzycki (2026). What Open-Source Projects Tell Their Coding Agents: A Census of AGENTS.md and CLAUDE.md. arXiv:2610.31715.
