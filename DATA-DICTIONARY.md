# Data dictionary of the raw records

For anyone who wants to compute the main results again without reading the analysis code. It needs this
file and `PROTOCOL.md`, nothing else. Section numbers with § point to the protocol. Where the protocol leaves
a detail open (which side of a boundary counts, how a tie is broken), section 5 fixes it.

Records: grammar 1.1, history rules 3. A first second computation from this file found places where it left a choice open or
differed from the program; they are settled below, and `RESPONSE-TO-RECOUNT.md` says what each choice changed.

## 1. Files

One gzip-compressed JSON object per repository:

    data/stream/<run>/repos/<owner>__<name>.json.gz

| Run | Contents |
|---|---|
| `calib` | the calibration slice, 500 projects of the published cohort (already seen) |
| `fresh215` | the pilot sample, 215 repositories (already seen) |
| `cohort`, `fresh` | the 2,000 + 2,000 held-out repositories (they do not exist before the full run) |

The held-out set leaves out every repository whose name (compared in lower case) is in `calib` or in the
pilot sample, `data/sample/calibration_slice.jsonl` and `data/sample/fresh_pilot.jsonl` (§4.5).

Times are Unix seconds in UTC (committer time) unless the name ends in `_at` or says otherwise. "Position"
means the index of a commit in the first-parent history of the default branch as it was cloned, oldest = 0 (for the few very large repositories whose clone is cut by date, the
oldest visible commit). A field that does not
apply is `null`.

## 2. Top level of a record

| Field | Meaning |
|---|---|
| `meta` | the sampling record: `full_name`, `source` (`cohort` or `fresh`), `branch`, `stars`, `language`, `size_kb`, and for the cohort `gd` with `scanned_at` (ISO time of the published scan) |
| `gv`, `hv` | version of the grammar (1.1) and of the history rules (3); never mix versions |
| `last_day` | the last day of the data, `2026-12-23` (UTC): nothing committed after it was read. The analysis of the held-out set stops if a record has another day |
| `error` | present when the repository could not be processed (`gone: ...`, `clone_too_large`, `clone_timeout`, ...). Such a record counts in the funnel and nowhere else |
| `head` | the claims at the latest commit (section 3) |
| `history` | the life of every claim (section 4) |
| `history_error` | the history walk failed; the repository stays in RQ1 and is out of RQ2 to RQ4 |
| `replication`, `snapshot` | only for calibration (§5.6); not used by any main result |

## 3. `head`: the latest commit (RQ1)

`head.files`, one entry per living note (`group` = `agent`) or comparison document (`group` = `doc`):

| Field | Meaning |
|---|---|
| `path`, `type`, `group` | file; `type` is `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, ... |
| `norm_hash` | hash of the text in lower case with white space collapsed: equal hashes = identical texts |
| `sketch` | the 64 smallest 56-bit hashes of the text's word 5-grams (fewer for a short text). Similarity of two texts = share of the 64 smallest values of the union of both sketches that lie in both |
| `mirror_of` | set when the note repeats an earlier note of the same repository (§4.3, 4): leave the file out |
| `generated_marker` | a generator's mark in the first 15 lines (S10) |

`head.claims`, one entry per distinct claim per file:

| Field | Meaning |
|---|---|
| `file`, `group` | where the claim stands |
| `ctype` | `path`, `version`, or a command type starting with `cmd_`. **Kind** = `path`, `version`, everything else = command |
| `subtype` | form of the claim: `inline`, `link`, `import`, `tree`, `listing`, `cmdarg`, `prose`, `bare` for paths; for commands how strictly the text names one; for versions the tool or package source |
| `target` | what is claimed: a path, a command name, `tool@version` |
| `verdict` | `true`, `false`, `nc` (not checkable) |
| `reason` | why; `exact` = found exactly where the note says |
| `attrs` | details of the extraction. A path claim is a **bare file name** (§5.1) if `attrs.pre_nc` is absent or false and one of these holds: `subtype` = `bare`; `attrs.bare` is true; or `target` has no `/`, `attrs.explicit` is absent or false, and `subtype` is not `link`, `import`, `explicit` or `tree` |

`head.stats`: counts of links, files over the cap and mirrors, for the funnel.

## 4. `history`: from the first note to the latest commit (RQ2 to RQ4)

`history.stats.timeout` = true: leave the repository out of RQ2 to RQ4. `history.rows` empty: the same.

### 4.1 `history.rows`: one row per life of a claim

A claim that comes back to a file after leaving it has no second row.

| Field | Meaning |
|---|---|
| `group`, `ctype`, `subtype`, `target`, `attrs` | as in section 3 |
| `file`, `fid` | the file the claim was first written in. `fid` identifies the file: its path, and for a note that ended the path plus `#` and the ending commit |
| `file_ended` | that file has ended (deleted, replaced by a link, cut to a pointer) |
| `moves` | `[position, fid]` for every move to another note in one commit (§5.5) |
| `last_fid`, `last_file_ended` | the same for the file the claim was in at the end |
| `file_type` | type of the first file |
| `prevalent` | comparison documents only: the claim was already there when the window opened |
| `truncated` | the clone is cut by date and the claim stood in the oldest visible version |
| `carried` | the same claim left another note in the commit that wrote it here, and that note's copy could not be continued as a move: not newly written (matters only for the secondary question) |
| `born_idx`, `born_time`, `born_sha` | position, time and commit that introduced the claim |
| `born_verdict`, `born_reason` | the verdict at that commit |
| `event` | for claims true when written: `became_false`, `removed_true`, `censored_nc` (became not checkable), `still_true`. `null` when `born_verdict` is not `true` |
| `event_days` | days from `born_time` to the event (for `still_true`: to the latest commit) |
| `removal_verdict` | for `removed_true`: what the check says right after the removing commit. `false` = the same commit broke the claim |
| `removed_with_file` | the claim left because its note ended in that commit |
| `moved` | when the claim left, another note still made it |
| `false_idx`, `false_sha`, `false_reason` | when and why it became false (also set, at the introducing commit, for claims false when written) |
| `repair` | for false claims: `removed` (the note no longer says it), `target_restored`, `merged` (this copy left, another note still says it), `still_false` |
| `repair_idx`, `repair_days` | position of the repair, and days since the claim became false (for `still_false`: to the latest commit) |
| `end_idx` | position at which the observation of the claim ends: the removing, restoring or uncheckable commit, else the latest one |
| `observed_days` | days from `born_time` to the latest commit |
| `loose_idx`, `loose_days` | first commit after which a claim matched exactly when written is found only elsewhere (S16) |
| `line_touch` | positions at which the claim's line was written or edited (the first is `born_idx`) |
| `target_touch` | positions at which something the claim depends on changed in any way |
| `struct_touch` | the subset in which something was deleted, added or renamed |
| `line`, `span`, `ltext`, `false_changes`, `false_subject`, `head_direct`, `head_reason`, `cochange`, `touch_capped` | evidence for reading single cases; no main result uses them |

### 4.2 `history.files` and `history.ended_files`

`files`: every note and comparison document that was followed: `fid`, `group`, `first_time`, `ended_sha` (null while it lives),
`end_kind` (`deleted`, `link`, `cut_to_pointer`), `version_idx` (positions of the commits that changed it; for a note that ended the
last one is the end); for comparison documents also `norm_hash` and `sketch` of the last text (section 3). Records written before the last two fields were added, the slice and the pilot
sample, lack them; section 5.1 says what follows.

`ended_files`: the ended notes with `fid`, `norm_hash`, `sketch` and `mirror_of`, for the exclusion of copies.

### 4.3 `history.chain`

`offset` = position of the first commit in the lists; `times` = commit times from there to the latest commit; `trace` = a number per
commit: 1 is added for an automation account, 2 for a visible trace of a coding agent. Every other position in the record is
counted from the start of the history: subtract `offset` to index these lists.

## 5. Rules the protocol leaves to the implementer

### 5.1 Which files count

1. Drop every file with `mirror_of`.
2. Put all remaining living and ended notes and comparison documents of **all repositories the study has collected** in one list: the runs being
   analysed, and always also `calib` and `fresh215`, whichever run is analysed. A repository present in two runs is one repository. Two files of *different*
   repositories with equal `norm_hash`, or with a sketch similarity of at least 0.8, are copies: drop **every** member of such a pair.
   (The program finds pairs through the 16 smallest values of each sketch and skips a value shared by more than 400 files; for this
   to matter two near-copies would have to share no such value.) Ended notes are identified by `fid`, living files by `path`.
3. A repository with no note left, living or ended, is dropped entirely, its comparison documents included.
4. A row belongs to the file of its `fid` (the file it was first written in). For a repository whose notes have all ended, the comparison
   documents are judged by the copy rule alone.
5. A comparison document whose text has no fingerprint in the record cannot be judged by rule 2 and is kept. This concerns 33 documents (32 in
   `calib`, 1 in `fresh215`), all in repositories without a living note at the latest commit. Records of the main study carry the fingerprint in
   `history.files`, so there the rule covers every document.

### 5.2 Population of RQ2 to RQ4

Rows with `born_verdict` = `true`, not `truncated`, not `prevalent`, in a file that counts.

- *Follow-up* in days = `event_days`; a claim-month is 30.44 days.
- **Gone stale** = `event` is `became_false`. **Competing end** = `removed_true` with `moved` false. Everything else, also
  `removed_true` with `moved` true, is censored.
- **Corrected at once** = competing end with `removal_verdict` = `false` and `removed_with_file` false. With `removed_with_file` true it
  is the third category (the note ended in the breaking commit), counted apart.
- **Breaking change** = gone stale or corrected at once. **Share left stale** = gone stale / breaking changes.
- **Repaired** = gone stale with `repair` `removed` or `target_restored`. `merged` is not a repair: it is censored at `repair_days` in the curves and
  models and stays in the denominator of the share repaired (repaired / gone stale).

### 5.3 Rates

- The end of follow-up is `born_time` + `event_days` × 86,400. An interval that lies partly in a quarter gives that quarter the part
  that overlaps; follow-up shorter than 0.01 day counts as 0.01 day. Quarters are calendar quarters in UTC; an event at time *t* belongs to
  the quarter with start < *t* ≤ end.
- Rate of 2026 = the plain mean of the four quarterly rates (events / claim-months × 100, all repositories pooled).
- *By repository*: each claim weighs 1 / (number of claims of that kind and group of its repository that have follow-up in the
  quarter), in events and in claim-months.
- A share or a recall *by repository* is the mean of the repositories' own shares, over the repositories with a denominator above zero.

### 5.4 Models (§8.3)

Follow-up is cut at claim ages 7, 30, 90, 180 and 365 days and at quarter boundaries (everything before 1 October 2025 is one period).
Poisson regression of events with log(claim-months) as offset; indicators for age band and quarter; the level with most events is the reference
(a level with fewer than 5 events joins the next lower one, and the lowest joins the next higher one, until none is left).
Covariates as listed in §8.3: log10(stars + 1); the sample when both are present; for the comparison of kinds also the file type
(`AGENTS.md`, `CLAUDE.md`, Copilot = every type whose name contains "copilot", so `copilot-scoped` too, other) and the age of the file when the claim was written (up to half a day; up to 90 days;
more), from `files.first_time`. Errors: sandwich estimator with repositories as clusters, factor *k*/(*k* − 1).
*First 30 days*: only claims with at least 180 days between `born_time` and the latest commit; follow-up cut at 180 days; covariates
log10(stars + 1), the sample, and the quarter; no age indicators besides the one tested. *Repair*: time since the claim became false takes the place of
claim age; the other covariates, the age of the file included, are those of the comparison of kinds.

**Too few events.** One rule for every comparison of hazards (kinds, groups, first 30 days, repair): it is fitted only with at least 100 events in total and at
least 30 in the smallest group compared, the reference group included, counted in the follow-up the model uses. For repair, an event is a repair. For
the slope below: at least 100 breaking changes, 30 left stale and 30 corrected at once. A comparison below that is reported as "too few events".

**Slope of the share left stale**: least squares on the breaking changes since 1 October 2025; outcome 1 if left stale; explanatory
variable the quarter as a number 0, 1, 2, ...; with indicators for claim age at the break (cut at 7, 30, 90, 180 days); the variant
inside repositories adds one level per repository. Errors clustered by repository. Result times 100 = percentage points per quarter.

### 5.5 Replay (§7.4)

Work with positions. *b* = `born_idx`; *f* = `false_idx` (if the claim became false); the claim is in the note up to
*last* = `end_idx` − 1 if it ended (`removed_true`, `censored_nc`, or repaired or merged), else the latest commit. Rows with *last* ≤ *b* are
in no table.

- **Uses** (main definition): every position from *b* + 1 to *last*. **Stale uses**: those at or after *f*.
- Commit times are not always increasing. For every rule in days, first replace each time by the largest time up to that position.
- *Age limit D*: flagged at a use if more than D days (strictly) have passed since the last entry of `line_touch` at or before it.
- *Touched*: flagged from the first `target_touch` (or `struct_touch`) strictly after the last `line_touch`, until the line is
  edited again.
  For commands that are checked in a manifest and for versions there is no structural variant: `target_touch` takes its place. (Structural
  touches are used for `path`, `cmd_script`, `cmd_go`, `cmd_pymodule`.)
- *Check at use*: one check per use; catches every stale use.
- *Every N commits*: runs at positions that are multiples of N (counted from the start of the history), from *b* to *last* inclusive;
  a stale use is caught from the first run at or after *f*.
- *Every N days*: runs at multiples of N × 86,400 seconds since 1970, from *b*'s time to *last*'s time inclusive; a stale use is caught from the
  first commit at or after the first run at or after *f*'s time.
- *Time-to-live D*: the claim is verified at *b*. The next check is at the first use more than D days after the last check, and so on. A
  stale use is caught from the first check at or after *f*.
- *Combined*: triggers are the entries of `target_touch` (or `struct_touch`) and of the note's `version_idx` after *b*; each trigger causes one check at the
  first use at or after it (several triggers before the same use cause one). For a claim that moved, the note's versions are those of
  the first file up to the move and of the second from it on.
- **Checks per use** counts checks of claims in the table over their uses. The verification at *b* is not counted, except by the two
  scheduled policies when a run falls on *b* itself.
- **Recall** = stale uses flagged or caught / stale uses. **False-alarm rate** = uses at which a true claim is flagged / uses
  of true claims.

### 5.6 Intervals

Repositories are drawn with replacement, percentiles 2.5 and 97.5, the numerator and the denominator summed in every draw. The
draw contains **all** analysed repositories, also those without a claim of the kind; for a number *by repository* each repository with a denominator
contributes its own share and a count of one, the others zero and zero. Draws without a denominator are left out. The program does not draw: it computes the
percentiles and the p-value of endlessly many draws, so there is no seed. To check it, draw at least 200,000 times. Only the rate of 2026, a mean of four
ratios, is drawn (200,000 replicates).

*p-value against a null value*: twice the smaller of the shares of draws at or below, and above, the null.

### 5.7 Correction factors (§8.7)

The definition is in the protocol. Details: the coin gives each repository (N3), or each pair of repository and folder (N4), to one of two halves with
probability 1/2. The folder of a path claim is the part of `target` before the first `/`, slashes at the ends removed, in lower case (the whole target when it has no `/`). N3 is the model of 5.4 for groups (age bands, quarters, log10(stars + 1), sample) with
the coin as the tested variable, on the path claims of instruction files; N4 is the conditional model inside repositories (events per repository fixed; age bands and quarters) with the coin.
Standard errors are clustered by repository in both. For N5 a split needs a denominator in both halves, and in at least 95% of the bootstrap draws; other
splits are left out, and with fewer than half of the splits left there is no factor. A missing factor is 1.

### 5.8 Labels (§6, §8.2)

`validation/packet-v1-results.json` holds the counts that every correction uses: `resolved` for claims when written and claims still in a note, `audited` for events. The sheets behind
them are `validation/resolved/answers_claims_resolved.csv`, `answers_still_resolved.csv` and `validation/audit-events/answers_events_audit.csv`; the stratum and the checker's verdict of each
item are in `validation/packet-v1-key.jsonl`.

- RQ1 corrected: claims flagged false since they were written use the labels of the stratum `<kind>/false`, claims that turned false later the event labels (false = `real`, real claim = `real` or `not_real`),
  claims called true the `still` items, each stratum weighted by its size. Intervals: every bootstrap replicate over repositories is paired with one draw of the label shares (Dirichlet or Beta, Jeffreys prior).
- Event error (E1 to E5, `pipeline/src/ntr/labelerror.py`): the share not real of a kind is drawn from Beta(not real + 0.5, real + 0.5); *cannot tell* counts as not real. All claims broken by one commit are
  undone together. An undone event is dropped, or goes on as true until it leaves the note, or counts as corrected in the breaking commit, in the proportions of the `why_not` codes over all kinds
  (`not_a_claim`, `not_about_this_repository` and *cannot tell*: dropped; `moved_note_still_right`: corrected; all others: still true).

## 6. What a second computation should reproduce

Counts must agree exactly: repositories analysed, claims, claims gone stale, corrected at once, repaired, uses, stale uses, and for every policy the
stale uses caught, the false alarms and the checks. Point estimates of rates, shares and recalls must agree to rounding. Hazard ratios should agree
to about 1% and intervals to about 5% of their width. Compare the results on `calib` and `fresh215`, in `data/stream/<run>/study.json`, only
**after** the second computation is finished. Every larger difference is explained in writing, whichever side it comes from.

Main results, in this order: claims and events per kind; rate of 2026 in both weightings; hazard ratios of H2a, H2b, H2d and of the first 30 days; share
corrected at once and the slope of the share left stale, with 0, 7, 30 and 60 days allowed; share repaired, H3a, H3b; stale uses per 1,000; recall and
checks per use of every policy in both weightings; H4.
