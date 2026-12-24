# Notes That Rot: study protocol, version 1.2

This is the dated public copy of the plan of a study of instruction files for coding agents: how often
their statements about a repository stop being true, how they are corrected, and what each way of
noticing it would have caught and cost. It was fixed before the full data run. Section 2 of
`PROTOCOL.md` says what had already been seen.

What the 4,000 repositories are a sample of: half are a random draw from the projects of a published dataset that had a context file for coding agents when it was scanned, between September 2025 and March 2026; half are drawn in fixed shares by popularity and language from what GitHub's search returned in December 2026, among projects that then held an instruction file. The two halves are reported apart as well as together, and together they stand for no wider population.

| File | What it is |
|---|---|
| `PROTOCOL.md` | The plan: questions, hypotheses, samples, definitions, analyses, threats |
| `RESPONSE-TO-REVIEW.md` | What a review of version 1.0 found and what was changed |
| `RESPONSE-TO-RECOUNT.md` | What a second computation of the results found and what was changed |
| `RESPONSE-TO-REVIEW-2.md` | What a review of version 1.1 found and what was changed |
| `results/seen/` | The results on the data already seen (aggregates), from which every measured number in the documents is filled in: `python -m ntr.numbers --check` |
| `DEVIATIONS.md` | What departed from the plan before this date, and where any later change will be listed |
| `CALIBRATION.md`, `PILOT.md` | What was measured before the plan was fixed |
| `DATA-DICTIONARY.md` | Every field of the raw records and every rule needed to compute the main results again |
| `pipeline/` | The instrument (grammar 1.1, history rules 3), its rules in `GRAMMAR.md` and its tests |
| `pipeline/text/` | Not a second copy of the documents: the same texts with a formula in place of every measured number, from which the documents are built |
| `forecast/` | Questions to readers who have not seen any result, and how their answers will be scored |
| `validation/` | The labelling codebook, both labelling passes, their resolution, the second look at the events, what a separate program settles without a model, the recall readings, the test on synthetic repositories with a known answer, and the controls |
| `sample/` | The repositories of the calibration slice, the pilot and the cohort part of the full run. The new repositories are taken in order from a list of candidates that was drawn and hashed before this date (section 4.2 of the plan); the hash is in `HELD-BACK.sha256`, and the list comes out with the data |
| `HELD-BACK.sha256` | Hashes of files that exist but are not here: the two lists drawn for the full run with their details, the labelling items with excerpts of studied files, the program's verdicts on them, and sheets with whole texts of studied files |
| `SHA256SUMS` | Hashes of everything in this folder |

The reviews themselves are working notes and are not here; each response states every finding it answers.

The labels that measure the instrument's accuracy were made by language models. No label was checked one by one by a person
(`PROTOCOL.md`, section 6). `validation/packet-v1/README.md` is unchanged since the labellers worked from it; the folder `../owner-subset` that it names was dropped (`DEVIATIONS.md`).

Source commit: `71295023db7305e614a1d8fdb888c1a68a02e63a`.

The author maintains Holdfast, a tool built on one of the policies this study compares
(`PROTOCOL.md`, section 7.4).

Code: MIT. Text and data: CC BY 4.0 (`LICENSE-TEXT.txt`).
