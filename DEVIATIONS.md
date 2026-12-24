# Deviations from the protocol

Changes made after the date of the public copy of `PROTOCOL.md` are listed here, one entry per change,
in the form set by section 12: date, what was planned, what was done, why, whether the affected results
had been seen, and the effect.

None so far: the plan has no public date yet.

## Events before the public date

**24 December 2026, about 17:50. The two labelling passes were compared before both were complete and committed.**

- *Planned (section 6):* no comparison of the passes before both are finished and locked by a commit.
- *What happened:* the coordinator of the project compared pass A with the second pass for the claims and the "still" items. Both of those second sheets were complete at that time (last written
  17:19 and 17:21) but not yet committed, and the second labeller was still working on the events. The event labels were not compared. The second labeller was told nothing.
- *What was done:* the two finished sheets were copied without change and committed with their SHA-256 (`validation/pass-B/`), and the comparison was computed again by the project's own program. The
  event sheet stayed unopened until the second labeller reported that it was finished, at about 17:55.
- *Whether results had been seen:* yes, for claims and "still" items, by the coordinator and then by the author of the program. The labels themselves were final in both passes, so the agreement and the measured error rates
  are not affected. **Every rule written after this point about how label error is carried into a result was written with those numbers known.** Each such rule says so.

**24 December 2026, about 17:55. The check of 100 items by the author was dropped.**

- *Planned (section 6 until then):* a blind subset of 100 items for the author to label by hand. If it was not completed, the abstract-level limitations would say so.
- *What happened:* the author decided not to do it. The subset and its page are out of the plan and out of the repository's current state.
- *What was done:* every report says at the level of the abstract that the labels were made by language models and that no label was checked one by one by a person. The author directed and
  supervised the study; no text says or implies more. A separate program without a model was added, which settles from the files alone what they decide (`pipeline/independent/settle.py`,
  `validation/settled/`).
- *Whether results had been seen:* yes, the comparison of the two passes for claims and "still" items. No analysis depended on the subset.

**24 December 2026, after 18:00. How disagreements were resolved, and what was added after the passes had been compared.**

- *Planned (codebook, section 6):* each labeller first reads its own disagreements again, alone; what remains is decided with both notes side by side.
- *What was done:* the first step was skipped, because the labeller of pass A had by then seen both sheets. All 66 disagreements were decided in the second step, by the model that made pass A
  (`validation/resolved/`). Twenty-one went its own way and 44 the other's.
- *Added:* a second, harder look at all 150 events (`validation/audit-events/`), after the first pass was found to have filled in the common answer for 129 of them. It lowers the share of real events, and it is the
  one used.
- *Added, all with the results of the slice known:* the rule that a corrected share with a wide interval is not stated, the scenarios E1 to E5 and the rule on results that change under them
  (section 8.2), and the rule that a result which turns on one repository is no finding (section 8.8). All were written before any held-out repository was processed.

**24 December 2026, about 20:00. The history rules went from version 2 to version 3.**

- *How it was found:* the second review had not read the program that follows claims through history, so the author of that program read it again line by line, as somebody who wants to find a fault, and wrote a test
  for every branch that had none.
- *What was wrong:* (1) a version claim confirmed by a manifest in a subfolder did not become true again when that manifest was put back; (2) a stale path that came back only at another place counted
  as restored only if the note happened to be edited; (3) a file that could not be downloaded was read as empty or absent instead of stopping the repository; (4) the manifest that had confirmed a claim could drop out of the
  list of manifests that are read, which is capped; (5) when several claims about the same target left a note in the commit that brought one of them into another note, the one that went on was picked in the order of a Python set,
  which changes from one process to the next, and it could be another claim than the one that says exactly the same; (6) the histories of very large repositories are cut at a date, and git adds the time of day of the run to a bare date, so two
  runs cut at slightly different commits. The last two were seen only when two readings of the same repositories were compared claim by claim.
- *What was done:* the six faults were repaired, and the slice and the pilot sample were processed again from the start. What moved is in `RESPONSE-TO-REVIEW-2.md`.
- *Whether results had been seen:* yes, those of the slice and the pilot sample. No repository of the main study had been processed. The claim grammar did not change.

**24 December 2026, about 20:00. The program that draws the fresh sample was rewritten before its first use.**

- *What was wrong:* repositories found by code search were not checked for the date of their last push, for being mirrors, disabled or templates; a renamed repository could have entered twice; new queries would have been
  sent. 13 repositories of the pilot sample stood in the list of the cohort, four of them in another spelling (upper and lower case), so that they would not have been recognised as seen.
- *What was done:* the lists were drawn again with these faults repaired, before the date of this plan, and their hashes are in section 4.2.

**24 December 2026. The labels of README and CONTRIBUTING events** were added to the plan with the results of the slice and the pilot sample for H2d known.
The second pass was first started with the model that had made the first one; it was stopped before it had labelled an item, and started again, in a fresh copy, with another model (claude-sonnet-5-6).
The first step of the codebook's rule for disagreements, each labeller reading its own disputed items again alone, was left out: the labeller of the first pass had seen both finished sheets by then. The two disputed items went
to a third reader (claude-haiku-5-5), who saw both answers but not which pass gave which. It found two places where the codebook does not agree with itself; they are named in `validation/docs-resolved/README.md`, and the codebook was left as it is. The numbers in this plan were computed without these labels.

**24 December 2026, 22:33. Rule R3 of the planted-truth trial failed in its last repetition.** The rule allows a significant test in at most 10% of the data sets without any effect.

- *What happened:* in the repetition with the final code 2 of 18 such sets have one (11%); before it was 1 of 18. The p-values are the same as before. The family of confirmatory tests had been cut from six to four, which makes Holm's
  thresholds less strict, and a second set with p = 0.012 for H3a now falls under them.
- *What is wrong with the rule:* 18 sets cannot carry it. A procedure that errs in exactly 5% of all sets breaks it in 23% of all trials.
- *What is done, written down before it was computed:* the limit stays at 10%. The three tests are computed on 5,000 new data sets without any effect, by the study's own functions from the claims as they were drawn
  (`validation/planted-truth/false_alarms.py`; on the 18 sets of the trial it gives the p-values of the full pipeline up to small differences). If more than 10% of the 5,000 have a significant test, the tests are not used as they are. The failed line stays in the
  table of the trial, with the new result beside it.
- *Result:* 263 of the 5,000 have a significant test (5.3%, 95% interval 4.7 to 5.9). Among the 3,455 with enough events for all three tests it is 239 (6.9%, 6.1 to 7.8). The limit is kept, and the tests are used as they are.
