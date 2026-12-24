# Recall reading, version 1

Forty instruction files of the calibration slice (one per repository, 25 to 160 lines, spread over the
file types) were read end to end by a language model, the one that built the pipeline, and every statement that is a path, command or version claim about the
repository was compared with what the extractor, then at grammar 1.0, had taken from the file.

- `recall_sheet.txt`: the files, line by line, with the extracted claims.
- `missed.jsonl`: every claim the reading found that was not extracted, with its form; and every extracted
  item that is not a claim about the repository.
- `score.py`, `results.json`: the counts.

| Kind | Found | Missed | Recall of grammar 1.0 (95% Wilson interval) |
|---|---|---|---|
| path | 351 | 68 | 83.8% (79.9 to 87.0) |
| command | 70 | 17 | 80.5% (70.9 to 87.4) |
| version | 11 | 12 | 47.8% (29.2 to 67.0) |

The forms that were missed led to grammar 1.1 (`pipeline/GRAMMAR.md`, section 9). On these same forty
files grammar 1.1 would read 90.7%, 81.6% and 69.6%, but that is an optimistic figure: the rules were
written after seeing these files. Recall of grammar 1.1 is measured on other files in `recall-v2/`.

What stays unread on purpose: single words that name a folder (`example-app-v21`), bare file names in
running text (yarn.lock), scope patterns in the front matter of a rule file, comments behind a command,
and task runners the grammar does not know (invoke, poe, editor tasks, CMake targets).
