# Notes That Rot: pilot report (Gate 1)

Snapshot: 23 December 2026. Sample: 215 public repositories, 574 instruction files, 10,077 extracted
claims. Extraction grammar version 0.3 (`pipeline/GRAMMAR.md`).

**Every number in this file is a pilot estimate.** The sample is small and stratified, not
representative; the checker is a first version; every check by reading was made by one language model,
the same one that built the pipeline, and by no person. Nothing here is a result of the study. The pilot exists to find out whether the method works and what to fix.

**Added on 24 December 2026.** The shares of claims that are false (lines 1 and 2 below, and section 4) are readings of a small sample with
uncertain corrections. They are no finding, and must not be quoted as one. With more labels, compared later, the share could not be stated for
paths and commands at all (`PROTOCOL.md`, section 8.2).

Results for file paths are always reported separately from results for commands and for stated
versions, because false paths in these files have already been measured by others (Treude and Baltes,
arXiv 2606.09090; Ghimire and Damian, arXiv 2611.29916) while commands and versions have not been
reported in that work.

## 1. Headline numbers

1. **False at HEAD, as flagged by the checker** (share of the claims it is able to call false; interval
   is a bootstrap over repositories): paths 237 of 4,841 = 4.9% (3.1 to 7.2; 180 repos); commands 20 of
   712 = 2.8% (1.3 to 4.9; 118 repos); stated versions 28 of 118 = 23.7% (12.4 to 33.9; 35 repos).
2. **False at HEAD after a language model read the flagged claims.** Only part of what the checker flags is a
   real error. Commands: 11 of 20 flagged are real, which is 1.5% of 712 (6 repos). Versions: 15 of 28
   real, 12.7% of 118 (6 repos). Paths: 10 of a random 40 real (25%, Wilson 14 to 40), which scales to
   about 59 real errors, 1.2% of 4,841 (0.7 to 2.0 from the sample share alone).
3. **Going stale over time** (claims that were true when written; rate per 100 claim-months, bootstrap
   over repositories): paths 182 of 8,528 became false, 0.62 (0.32 to 0.96); commands 22 of 1,206, 0.37
   (0.16 to 0.62); versions 27 of 132, 4.27 (2.49 to 6.18). 198 repositories with history.
4. **Repair.** Of claims that became false, the note was later fixed or the claim removed for 105 of
   182 paths (58%, Wilson 50 to 65), 20 of 22 commands (91%), 12 of 27 versions (44%, 28 to 63). Half
   of all repairs happen within about 2 days; a false claim that survives the first month mostly stays.
5. **Policy replay, first test** (claims true when written, 9,300 simulated uses of 465 files): a rule
   that re-checks every line older than 30 days must re-check 57% of path claims to catch 78% of the
   stale ones; a scheduled check every 10 commits catches 95% of stale paths, every 50 commits 68%,
   every 200 commits 47%. Rules based on age are only slightly better than checking at random.

How good is the checker (section 5): a "true" verdict was right in 40 of 42 cases checked by reading (95%); a
"false" verdict in only 13 of 34 (38%) under grammar 0.2, and in 36 of the 88 read under grammar 0.3 (41%). The
raw "false" numbers in line 1 therefore overstate real errors by a factor of two to four, and line 2 is
the number to use.

## 2. What was built

A pipeline in `pipeline/` (Python, about 4,300 lines, 53 tests, all passing):

- **Sampling** (`sample.py`, `gh.py`): two frames, both through the GitHub API with every response
  cached on disk. Frame A: code search by file name and size slice (5,200 hits in 4,856 repositories).
  Frame B: repository search by language and star slice (12 languages, six star slices from 50 upward,
  not archived, not a fork, recently pushed), then a look at each repository's file tree (6,741
  repositories listed, 864 probed, 238 with a usable instruction file). 215 repositories were drawn:
  75 with 0 to 49 stars, 65 with 50 to 1,000, 75 above 1,000; 110 from frame B, 105 from frame A;
  12 to 16 per language. Removed as near-duplicates: 39 files with the same content as a file in
  another repository, 18 whole repositories, 3 template repositories.
- **Fetching** (`fetch.py`, `gitrepo.py`): bare clones without file contents (`--filter=blob:none`).
  Nothing is ever checked out and nothing from a studied repository is ever run. 215 of 215 cloned.
- **Extraction** (`extract.py`): deterministic rules, no model. Paths (inline code, links, imports,
  arguments of commands, listing lines), commands (make targets, package scripts for npm, pnpm, yarn
  and bun, just and Task recipes, cargo aliases and packages, Go package paths, script files, Python
  modules, composer scripts, deno tasks), and stated versions of tools and dependencies.
- **Checking** (`check.py`, `manifests.py`): each claim gets `true`, `false` or `not checkable` with a
  reason. Static only: the file tree and manifest files of the commit. A missing target is called
  `false` only when the claim is specific enough; otherwise it is `not checkable`.
- **History** (`history.py`): for each instruction file, every version on the default branch; for each
  claim, the commit where it was born, whether it was true then, the first commit where it became
  false, and whether and how it was repaired. The result at HEAD is compared with the direct HEAD check
  as a self-test (1 mismatch in 14,183 claim histories).
- **Analysis** (`analyze.py`, `stats.py`, `policy.py`, `validate.py`): Wilson intervals, bootstrap over
  repositories, Kaplan-Meier with `lifelines`, the policy replay, and the sampling and scoring of the
  checks by reading.

Instruction file types covered: `AGENTS.md` (154 files with claims), `CLAUDE.md` (115),
`.cursor/rules/*.mdc` (66), scoped Copilot instruction files (55), `.github/copilot-instructions.md`
(41), `GEMINI.md` (30), `.cursorrules` (17), `.clinerules` (15), `.windsurfrules` (12).

## 3. What is in the files

10,077 claims in 574 files: 8,966 paths, 979 commands, 132 stated versions. Verdicts: 7,126 true,
2,666 not checkable, 285 false.

| | true | not checkable | false |
|---|---|---|---|
| Paths | 6,189 | 2,540 | 237 |
| Commands | 847 | 112 | 20 |
| Stated versions | 90 | 14 | 28 |

A file that has any path claim has a median of 9; any command, 2; any version, 1. 490 files have at
least one path claim, 245 at least one command, 62 at least one stated version. Stated versions are
rare: all version numbers in this report rest on 35 repositories.

Most common reasons for "not checkable": a bare file name that matches nothing (567), a placeholder
(440), a wildcard (359), an absolute path (332), a path covered by `.gitignore` (299), a missing path
that the text does not tie to this repository firmly enough (274).

Files or repositories with at least one claim the checker flags false: paths 94 of 425 files and 58 of
180 repositories; commands 14 of 199 files and 12 of 118 repositories; versions 15 of 52 files and 10
of 35 repositories. After that reading these fall to 6 repositories for commands and 6 for versions
(complete), and 6 repositories among the 40 sampled path claims.

(A figure of the flagged share stood here. It was withdrawn on 24 December 2026, because it showed a raw reading as if it were a result.)

## 4. Paths: comparison with the published numbers

Ghimire and Damian report, for 41,090 path claims in 3,602 files: 5.3% missing, about 2.2% real errors
(1.9 to 2.6) after reading 300 of the missing ones, 0.99 claims going stale per 100 claim-months, 61%
of stale claims later fixed, and a median observation window of 67 days.

| | published | this pilot | same range? |
|---|---|---|---|
| Real path errors at HEAD | about 2.2% (1.9 to 2.6) | about 0.9% of 6,426 decided claims (0.5 to 1.5); 1.2% of the 4,841 the checker can call false | **No, lower** |
| Going stale, per 100 claim-months | 0.99 | 0.62 (0.32 to 0.96) | Close, lower |
| Stale claims later fixed or removed | 61% | 58% (50 to 65) | **Not comparable** (see the correction below) |
| Median days a claim is followed | 67 (per file) | 62 (per claim) | Yes |

**Correction, 24 December 2026.** An earlier version of this table called 58% and 61% "the same range".
That comparison is withdrawn. Ghimire and Damian count a claim as stale and fixed also when the commit
that broke it corrected the note at once; most of their fixes are of this kind. This pilot counted such
a claim as removed while true, neither stale nor fixed. The two shares therefore describe different
things, and so do the two rates of going stale in the row above: 0.99 includes breaks that were
corrected at once, 0.62 does not. The full study reports both parts (PROTOCOL.md, section 7.3).

The pilot does **not** reproduce the published share of real path errors. Likely reasons, from reading
their method section, in order of how much each probably matters:

1. **Tree diagrams.** Their extractor reads directory trees drawn in the file; these are 26% of their
   claims. Grammar 0.3 skips them. In the 15 files read end to end here, tree diagrams were the largest
   group of missed claims (24 of 46 missed paths).
2. **A stricter "false".** Here a missing path is called false only when the text ties it to this
   repository; otherwise it is "not checkable" (828 path claims are in the two "missing but not sure"
   groups). Real errors are hiding there: in the sample checked by reading, 1 of 20 "not checkable" path
   verdicts should have been "false". The pilot figure is therefore a lower bound.
3. **A different sample.** Their projects have a median of 530 stars and files of at least 20 lines.
   This sample is stratified, with a third of the repositories below 50 stars and no minimum length.
4. **A small check by reading.** 40 path claims here, 300 there.

The stale rate is closer, with two caveats. First, 76 of the 182 path events come from two
repositories, so the rate depends heavily on which repositories are in the sample (the interval already
reflects this). Second, this pilot counts a path that disappears and later comes back as an event; they
do not. Without those 17 events the rate is 0.56 and the repaired share is 88 of 165 (53%).

Before the full study the calibration should be settled directly: run this pipeline on a slice of their
repository list (their replication package is public, section 9) and compare claim by claim.

## 5. Commands and stated versions

These are the claim types the published work has not reported. The numbers are small.

**Commands at HEAD.** 20 of 712 flagged false; 11 real after reading all 20 (1.5% of 712; 1.3% of the
867 decided). Named targets and scripts (`make x`, `npm run x`, `task x`): 8 flagged, 7 real, of 457.
Script files named in commands: 12 flagged, 4 real, of 255. Two of the 11 are borderline (a
`composer run dev` line in a block of generated boilerplate that appears in two files of one
repository).

**Versions at HEAD.** 28 of 118 flagged false; 15 real after reading all 28 (12.7%). Two of the 15 are
small drifts (a patch or minor version). The real ones are of one kind: the note names a major version
("Laravel 12", "Vite 7", "React 18.3.1") and the manifest has moved on.

**Over time** (claims true when written):

| | followed | became false | per 100 claim-months | later fixed or removed |
|---|---|---|---|---|
| Paths | 8,528 | 182 (2.1%) | 0.62 (0.32 to 0.96) | 105 of 182 (58%) |
| Commands | 1,206 | 22 (1.8%) | 0.37 (0.16 to 0.62) | 20 of 22 (91%) |
| Stated versions | 132 | 27 (20.5%) | 4.27 (2.49 to 6.18) | 12 of 27 (44%) |

Kaplan-Meier share still true after 90, 180 and 365 days: paths 97.7%, 95.9%, 95.7%; commands 97.9%,
97.5%, 96.9%; versions 91%, 77%, 65% (median life of a stated version about 460 days). Few claims are
followed for a full year (334 paths at risk at 365 days), so the right-hand end of each curve is weak.

The pattern worth testing in the full study: **commands go stale about as rarely as paths but are
fixed quickly; stated versions go stale several times faster and are fixed least often.** With 22 and
27 events in 12 and 10 repositories this is a hypothesis, not a finding.

Claims that were already false when written: 394 of 7,805 (5.0%, 3.1 to 7.6), of which 287 paths and
80 versions. These "born false" verdicts carry the same checker errors as the HEAD verdicts and were
not read separately.

Repair timing, all types together: of 231 claims that became false, 137 were fixed or removed (59%).
Among those, the quartiles of the delay are 0.02, 1.9 and 21 days. Claims still false at the end had
been false for a median of 39 days (upper quartile 169).

Figures: `figures/pilot/survival_by_type.png`, `figures/pilot/time_to_repair.png`.

## 6. Verified examples

Each was traced with git in the clone: the line in the note, the commit that added it, and the
commit that made it false. Dates are commit dates.

1. **redpanda-data/connect** (8,832 stars), `CLAUDE.md` line 87: `task vuln  # Run vulnerability
   scanner`. The file was added on 2025-11-04 in `6bc29a87cd51`, when `Taskfile.yml` had a `vuln`
   task. The task was removed on 2026-02-27 in `031c470792da` ("taskfiles: remove vuln task target").
   The line is still in the note at HEAD `193f788437fb` (2026-12-23): false for about ten months.
2. **comet-ml/opik** (23,704 stars), `.github/copilot-instructions.md` lines 229 to 231: "TypeScript
   5.4.5, React 18.3.1, Vite 5.2.11", added 2025-08-13 in `3412fc4cfbcf`. The frontend manifest
   `apps/opik-frontend/package.json` moved from React `^18.3.1` to `^19.3.1` on 2026-11-16 in
   `686ec02d8930` ("upgrade the frontend to React 19"). At HEAD `64079f414697` the manifest has React
   `^19.3.1`, TypeScript `^7.0.2`, Vite `^8.3.8`; the note still states the old versions.
3. **NeoLabHQ/context-engineering-kit** (1,912 stars), `CLAUDE.md` line 91: "See
   `plugins/customaize-agent/commands/create-agent.md` command for…". Added 2026-01-04 in
   `992b0f6bd3ec`. The file was deleted on 2026-02-08 by the merge `5ce05e7f7b9a`; the folder now holds
   only `.claude-plugin`, `README.md` and `skills`. Still referenced at HEAD `bc38fd47415d`.
4. **HaishinKit/HaishinKit.swift** (3,092 stars), `AGENTS.md` line 3 links to
   `HaishinKit/Sources/Docs.docc/platform-support.md`. Added 2026-11-23 in `4f6abf809a16`. That file has
   never existed on any branch or tag in the clone: false since the day it was written. HEAD
   `f1ab490260b6`.
5. **microsoft/libHttpClient** (298 stars), `.github/copilot-instructions.md` lines 140 to 143:
   `bash Utilities/Pipelines/Scripts/openssl_Linux.bash` and three similar commands, added 2026-03-23
   in `4f2bd4ade08f`. No script has ever been at that path; the scripts have been in
   `Build/libHttpClient.Linux/` since 2023. False since written. HEAD `6240847ef7ae`.

Full commit ids are in `validation/pilot_census_labels.jsonl` and the history output.

## 7. Validation by reading

One labeller did all of this: a language model, the same one that built the pipeline. There was no second
labeller, so there is no agreement figure, and no person labelled anything.

**7.1 Sample of 120 claims** (grammar 0.2, stratified by claim type and verdict, 72 repositories: 54
paths, 54 commands, 12 versions; 66 of 120 are command or version claims). Three questions per claim.

| | all | paths | commands | versions |
|---|---|---|---|---|
| Is it a claim about this repository? | 87 of 120 (72%, 64 to 80) | 35 of 54 | 43 of 54 | 9 of 12 |
| Is the type right? | 104 of 120 (87%, 79 to 92) | | | |
| Verdict "true" is right | 40 of 42 (95%, 84 to 99) | 18 of 19 | 19 of 19 | 3 of 4 |
| Verdict "false" is right | 13 of 34 (38%, 24 to 55) | 4 of 15 | 6 of 15 | 3 of 4 |
| Verdict "not checkable" is justified | 33 of 44 (75%, 61 to 85) | 13 of 20 | 16 of 20 | 4 of 4 |

The sample is stratified, so these are not shares of all claims. The direction of the errors matters:
17 wrong "false" verdicts should have been "not checkable" and 4 should have been "true"; 8 "not
checkable" should have been "true" and 3 should have been "false". The checker errs towards calling
too much false, not too little.

**7.2 Why "false" verdicts were wrong.** Most common: a placeholder inside a path (`src/your-module/`,
6 cases); a relative link written from a tool directory (5); a `just` recipe with a default parameter
(3); link syntax inside a code span (2). Then one each of about twenty others, among them: generic
advice that is not about this repository, text pasted from another project's documentation, an API
route read as a file path, a negated or conditional sentence, a version number that describes a CI job.

**7.3 Grammar 0.3.** Twelve of these patterns were fixed (listed in `pipeline/GRAMMAR.md` section 6).
Re-scoring the same 120 claims gives 105 of 120 right, but that is not an independent test because the
fixes were written from these very claims.

**7.4 Independent check of 0.3: every "false" verdict for commands and versions, and 40 random ones
for paths** (88 claims, none used to write the fixes):

| | flagged false | read | real error |
|---|---|---|---|
| Paths | 237 | 40 (random) | 10 (25%, Wilson 14 to 40) |
| Commands | 20 | 20 | 11 (55%) |
| Stated versions | 28 | 28 | 15 (54%) |

What the wrong ones were: generic templates and boilerplate; files that live on another branch; a
historical mention ("since Laravel 11"); the product's own version number; API routes; module names;
package, repository and image names; documentation pasted from elsewhere; type names without an
extension; placeholders the list does not know; hypothetical or negated sentences.

**7.5 What the extractor misses.** 15 files were read end to end and every checkable claim listed.
Paths: 84 real ones extracted, 46 missed (65% found). Commands: 12 extracted, 8 missed (60%). Versions:
1 extracted, 3 missed. Missed forms: tree diagrams (24, in two files), a bare name under a directory
named in the sentence (14), melos scripts (7), paths in plain text without code formatting (4), bare
directory names (3), versions of tools outside the vocabulary (3). Checkable kinds outside the grammar
altogether: Maven properties and profiles (5), "the project depends on X" (4), a branch name, an entry
point, a glob in front matter.

**7.6 History events.** 30 "became false" events were read (14 paths, 8 commands, 8 versions, spread
over repositories): 28 are real (93%, Wilson 79 to 98). Paths 12 of 14; commands 8 of 8; versions 8 of
8. The two that are not: a directory that vanished only because its last file was deleted and came
back the same day, and a relative link in a mirrored rule file that never resolved from where the file
sits. Events are much more reliable than HEAD "false" verdicts because a claim must first have been
true, which removes placeholders and generic advice. This is a small sample and it was not stratified
by repository size.

All labels are in `validation/`.

## 8. Policy replay: first feasibility test

**Setup.** For each instruction file with history, 20 random moments between its first version and
HEAD stand for "an agent reads the file now" (465 files, 9,300 uses). At each use, every claim then in
the file is true or false according to the history. A policy decides, using only what is known at that
moment, which claims to flag as "do not trust without checking". Recall is the share of false claims
flagged; precision is the share of flags that are false claims.

Policies: never check; flag lines last touched more than 30, 90 or 180 days ago; flag a claim when a
file it mentions changed after its line was written; run the static check at the use (this is the
ground truth, so it scores 100% by construction and only its cost is informative); run all checks on a
schedule every 10, 50 or 200 commits and flag what the last run found.

**Claims that were true when written** (so "false" means the note rotted). Recall, with the share of
all claim uses the policy flags in brackets:

| Policy | Paths (819 stale of 95,169 uses, 33 repos) | Commands (57 of 14,987, 6 repos) | Versions (120 of 1,789, 8 repos) |
|---|---|---|---|
| Never check | 0% | 0% | 0% |
| Line older than 180 days | 17% [flags 10%] | 47% [17%] | 33% [11%] |
| Line older than 90 days | 44% [29%] | 86% [42%] | 62% [34%] |
| Line older than 30 days | 78% [57%] | 98% [72%] | 88% [68%] |
| Mentioned file changed since | 86% [63%] | 96% [78%] | 99% [78%] |
| Scheduled, every 200 commits | 47% | 74% | 48% |
| Scheduled, every 50 commits | 68% | 96% | 91% |
| Scheduled, every 10 commits | 95% | 100% | 98% |
| Check at every use | 100% [checks 100%] | 100% | 100% |

Intervals are wide (for example paths, line older than 30 days: 61 to 89; commands, every 200 commits:
20 to 95). The full table with intervals is in `data/out/pilot_numbers.json` under `policy`.

What this first test suggests, as hypotheses for the full study:

- **Age is a weak signal.** To catch 78% of stale paths by age you re-check 57% of everything; to
  catch 44% you re-check 29%. Precision is about 1% for paths and commands, 9 to 20% for versions.
- **"A mentioned file changed" is not much sharper as defined here**, because manifests such as
  `package.json` and directories change all the time. A narrower trigger (the path was deleted or
  renamed; the named script or version line changed) should be tested: it may get close to the check
  itself at a fraction of the cost.
- **A scheduled check is precise but its recall depends on the interval**, and the right interval
  differs by claim type.
- **Cost of checking at every use is small.** About 12 static checks per use of a file. Across the
  history run, 221,982 static checks took 1,192 seconds of summed run time, about 5 ms each including
  the git calls around them; the whole HEAD run (10,077 claims, 215 repositories) takes under 100
  seconds. Scheduled checks over the whole history: 542,098 at every 10 commits, 108,681 at every 50,
  26,963 at every 200, against 115,564 for checking at 20 uses per file. Which is cheaper depends
  entirely on how often files are read, which the pilot does not know.

Including claims that were false from the day they were written changes the picture for paths (3,948
false of 98,298 uses): age rules catch 50% at 30 days and "mentioned file changed" only 18%, because a
path that never existed is never changed. Born-false and rotted claims need separate reporting.

**What would make the replay rigorous.**

1. Ground truth that has been validated: the replay inherits every checker error. Use validated
   events, or report results on the validated subset next to the full set.
2. Use moments that are defended, not uniform in time: weight by commit activity, or use real traces
   of agent sessions if a public source exists; show how results move under each choice.
3. Report exposure as well as recall at use points: how many claim-days a false claim stays unflagged
   under each policy.
4. Fix the policies and their parameters in the protocol before the run, including narrower "changed"
   triggers and combinations (schedule plus trigger).
5. A cost model in the same unit for all policies (checks and seconds per repository per month) under
   stated usage rates.
6. Enough events: this test has stale commands in 6 repositories and stale versions in 8. The policy
   comparison for those types needs several hundred events, which means thousands of repositories.
7. Intervals that respect clustering by repository (done here) and a held-out set of repositories for
   any tuning.

Figure: `figures/pilot/policy_replay.png`.

## 9. Existing datasets and replication packages

Neither is used or needed by this pipeline.

- **Galster dataset.** "A Dataset of Agentic AI Coding Tool Configurations" (Baltes, Mohsenimofidi,
  Böhme, Lulla, Abubakar, Treude, Galster), Zenodo, https://doi.org/10.5281/zenodo.19375881, open,
  CC BY 4.0, published 2026-04-22. Downloadable. `repos.csv` lists 40,585 repositories with the scan
  date and branch; 4,741 have agent configuration files. `context_files.csv` has 9,491 instruction
  files in 4,466 repositories with repository name, file path, snapshot time, branch, first and last
  commit id, creation date, number of commits and line count. Snapshots run from 2025-09-17 to
  2026-03-30 (median 2026-03-27). File types: `AGENTS.md` 3,720, `CLAUDE.md` 3,397,
  `copilot-instructions.md` 1,183, `GEMINI.md` 220, `.cursorrules` 107. 1,257 are pointer files; 7,372
  have at least 20 lines. The file contents are included (`repos_data.7z`, 45,126 files). **Usable as a
  cohort to follow for longer**: the repository list and snapshot commit ids are there. 25 of the 215
  pilot repositories are in it.
- **Ghimire and Damian replication package.** https://github.com/bachan48/github-context-mining/
  is public (last pushed 2026-11-23, about 7.5 MB). It holds the extractor and history scripts, the
  data, the review sheets with a codebook, and result files. **It has no licence file**, so it can
  be read and compared against but not redistributed or built into this pipeline without asking the
  authors. It was inspected through the API only; it was not cloned or run.

## 10. Feasibility

**Measured on this machine, at most 3 parallel workers, memory capped at 6 GB.**

| Step | Measured for 215 repositories | Per repository |
|---|---|---|
| Sampling: API calls | 788 core, about 60 code search, about 89 search | 3.7 core |
| File history lookups: API calls | 1,049 core | 4.9 core |
| Cloning | 366 s wall; median 1.4 s, slowest 21 s | 1.7 s wall |
| Disk after cloning | 895 MB; median 1.1 MB, 90th percentile 12.7 MB | 4.2 MB mean |
| HEAD extraction and checks | under 100 s wall | under 0.5 s |
| History walk | 973 s wall first run, 408 s once contents are fetched (then median 0.5 s, slowest 155 s per repository) | 4.5 s wall |
| Disk after history | 6.3 GB; median 4.5 MB, 90th percentile 62 MB, largest 902 MB | 29 MB mean |

**Real disk use of the pilot: 6.4 GB** (6.3 GB of clones, 0.13 GB of outputs and API cache), against a
limit of 15 GB. No git operation timed out in the final runs.

**How many repositories have instruction files.** GitHub code search reports these file counts:
`AGENTS.md` 1,468,416; `CLAUDE.md` 1,171,456; `.cursor/rules/*.mdc` 198,656;
`.github/copilot-instructions.md` 169,728; `GEMINI.md` 75,520; `.cursorrules` 32,256; `.clinerules`
5,320; `.windsurfrules` 5,008. Caveats: these count files, not repositories; the totals are GitHub's
own approximations; code search covers default branches only and skips forks and large files; many
hits are copies of templates. In frame B (12 languages, at least 50 stars, active, 229,160
repositories by GitHub's count), 238 of 864 probed repositories had a usable instruction file (27.5%;
20.6% in the 50 to 1,000 star band, 34.5% above 1,000). That points to the order of 60,000 such
repositories in that frame alone, as a rough figure. There is no shortage of material.

**Usable history.** Of 636 instruction files with history, 423 (67%) have at least two versions and
419 (66%) are at least 90 days old; the median file is 161 days old with 2 versions. Of 215
repositories, 158 have an instruction file at least 90 days old, 112 at least 180 days, 49 at least a
year; 137 (64%) have a file both at least 90 days old and changed at least once. 21 repositories were
cloned with a date limit because of their size, and 9 files have a history cut off by that limit.

**Extrapolation** (straight scaling; the history tail is heavy, so treat as rough):

- **5,000 repositories at HEAD (RQ1):** about 43,000 core API calls if sampled and probed the same way
  (the rate limit is 5,000 an hour, so about 9 hours of quota, spread out; near zero if the repository
  list comes from an existing cohort); cloning about 2.4 hours wall; checks about 40 minutes; disk 21
  GB after cloning and more once manifest files are fetched. To stay well under the 60 GB project
  limit, process a repository and move its clone to the trash before the next one.
- **1,000 repositories with history:** about 75 minutes wall for the walk; about 29 GB of disk at the
  pilot's mean, with single repositories near 1 GB. Roughly 64% of sampled repositories have enough
  history, so about 1,600 must be sampled to get 1,000.
- **Expected events at that size**, scaling the pilot: about 900 path, 110 command and 140 version
  events in 1,000 repositories. That is enough for paths, thin for commands and versions; the policy
  comparison for those types needs a larger history sample or a sample enriched for files that contain
  commands and versions.

## 11. What went wrong and what was surprising

- **"False" verdicts were wrong more often than right.** The largest single lesson. A missing target
  is weak evidence on its own: instruction files are full of generic advice, templates, examples,
  placeholders and pasted documentation. Validation of every reported "false" stays necessary
  until this is fixed.
- **Rename detection downloads file contents.** On a clone without contents, `git log` with rename
  detection fetches every file it compares. The history walk now runs with `--no-renames`, so a moved
  file is seen as a deletion plus an addition.
- **Clones grow.** 895 MB after cloning became 6.3 GB after the history runs, because manifests and
  instruction files of every examined commit are fetched on demand.
- **The search API is slow and coarse.** Code search returns at most 1,000 results per query and its
  totals are approximate; the sampler had to be restarted more than once and now resumes from its
  cache.
- **Copies.** The same instruction text often sits in several files of one repository (27 mirrored
  files) and in unrelated repositories (39 files, 18 repositories and 3 templates dropped). Counting
  them as independent would inflate every number.
- **Events are concentrated.** Two repositories give 76 of the 182 path events. Per-claim intervals
  would be far too narrow; all intervals here resample repositories.
- **A fix that removed a true claim.** Grammar 0.3 skips version mentions on lines about CI; one
  correct claim ("Node.js >= 26.2.0 … CI runs Node 26") is no longer extracted, and one known false
  alarm of the same kind is still there.
- **Stated versions are rare.** 132 claims in 62 files. The vocabulary of tools is narrow and tools
  such as Terraform, Tauri and JUnit were missed.
- **A memory limit was added mid-pilot.** Every heavy step now runs through `pipeline/run.sh`, which
  caps memory at 6 GB, lowers priority and refuses to start when little memory is free.

## 12. Recommended changes to the method

1. **Settle the path calibration first.** Run this pipeline on a few hundred repositories from the
   published cohort and compare with the published per-claim results; add tree-diagram parsing before
   doing so. Do not proceed to the full run while the path numbers disagree without a known reason.
2. **Separate "is it a claim about this repository" from "is it true".** Add a first step that drops
   generic advice, templates, pasted documentation, examples and hypotheticals, and validate that step
   on its own. This is where most wrong "false" verdicts come from.
3. **Report validated numbers as the main result**, with the raw checker share beside them, and
   state the precision and recall of the checker by claim type. Plan for at least 300 checked
   "false" verdicts per claim type and a second, independent labeller with an agreement figure.
4. **Extraction:** tree diagrams; bare names under a directory named in the sentence; paths in plain
   text; other-branch and submodule paths as their own "not checkable" reason; filters for API routes,
   module names and package names; melos, Maven, Gradle and more manifests; a wider tool vocabulary for
   versions with a rule that tells "the project uses X 3" from "since X 3".
5. **History:** validate events by reading on a stratified sample of at least 200; treat "directory
   emptied" separately from "path deleted"; decide in the protocol whether a path that comes back
   counts as an event (it does here, it does not in the published work).
6. **Policy replay:** the seven points in section 8.
7. **Sampling:** use the Galster cohort for the long follow-up, plus a fresh stratified sample; enrich
   the history sample for files with commands and versions; keep the deduplication of copies.
8. **Operations:** one repository at a time with its clone removed afterwards; keep every API response
   cached; keep the memory cap.

## 13. Not done in the pilot

- Configured values (ports, environment variable names, default settings) are not extracted.
- Tree diagrams are not parsed.
- No comparison group (README files).
- No second labeller, and no label made by a person.
- "Born false" verdicts and the policy replay's ground truth were not checked beyond the samples
  described in section 7.
- The labelled sample of 120 was drawn under grammar 0.2; under 0.3 only the "false" verdicts were
  re-checked independently, not the "true" and "not checkable" ones.
- The published replication package was not run, and this pipeline was not run on the published cohort.
- Who changes instruction files and whether those changes are reviewed was not looked at.

## 14. Files

- Code: `pipeline/src/ntr/`, tests `pipeline/tests/` (`cd pipeline && uv run pytest`), grammar
  `pipeline/GRAMMAR.md`, runner `pipeline/run.sh`.
- Labels made by a language model: `validation/` (`pilot_labels.jsonl`, `pilot_census_labels.jsonl`, `pilot_recall.jsonl`,
  `pilot_event_labels.jsonl`, with the sampled claims and the sheets they were read from).
- Figures: `figures/pilot/` (`survival_by_type`, `time_to_repair`,
  `policy_replay`; PNG and SVG).
- Data (not in git): `data/out/pilot_numbers.json` holds every number in this report; claim-level
  output is in `data/out/claims_head.jsonl` and `data/out/claims_history.jsonl`.
