# Pass B, events, README and CONTRIBUTING packet

- Labeller: a language model, Claude Sonnet 5.6 (model ID `claude-sonnet-5-6`), run as a Claude Code agent.
- Date: 2026-12-24.
- File: `answers_events_passB.csv` (97 items).

## How I worked

- Read README.md and CODEBOOK.md in full.
- For every item fetched, with `gh api` GET requests only, the commit, the file trees of the commit and its first parent,
  and the note at both. Small scripts (`tools/`) fetched and displayed the evidence in batches. I read it and decided each item.
  `tools/write.py` only records those decisions in the sheet. Extra files and lines were read where the case was not plain.
- Nothing from any repository was run or cloned; nothing was posted or changed; no other folder was opened.
- The sheet was written in one go after all 97 were judged, not after every 20 items.
- Limits: commits with 300 files return only the first 300 in the file list, so renames there were judged from the two trees.
  For merge commits "before" is the first parent. The displayed note lines were truncated at about 230 characters;
  the program-independent search for the path ran on the whole line.

## Unclear in the codebook

1. Examples that are real files ("e.g. `did_pymc.ipynb`", E042, E076): 2.1 case 1 says an example is not a claim, but 3.1 does not
   say whether that applies when the example named an existing file that was then renamed. I applied 2.1 (low confidence).
2. A folder that disappears only because git does not keep empty directories, where the note also uses it as a destination for
   new files (E018, E054, E078). I counted it as real (low), because a structure tree in the note lists it.
3. Lists of what a command creates, in a repository that also commits those files (E052, E073): "to be created" (2.1 case 2) or
   a claim? The structure tree made me count them as real (low).
4. A file name inside a command the note shows (E069, a zip command): is it a path claim? Counted as real (low).
5. A bare file name that refers to a file in an engine the note says is not in the repository (E077), while leftover copies were
   committed for a while. I used not_about_this_repository (low).
6. A note that forbids a folder and calls it stale (E053): no `why_not` value fits exactly. I used not_a_claim (2.1 case 5, the negative).
