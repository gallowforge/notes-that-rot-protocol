# What can be settled without a model

`pipeline/independent/settle.py` answers from the files of one commit alone: is the path in the tree, is the script in the manifest, which
version did the lock file resolve. It uses no model and shares no code with the study's checker (a test checks that).
What needs reading it calls *unsettled*. It never answers whether a sentence is a claim about the repository at all.

It has two weaknesses that a reader should know. It was written by the author of the checker, with separate code but the same head. And its first
version was corrected in rules (not item by item) after its answers had been compared with the labels: shorthand file names, workspace commands,
notes that are links, lines reworded earlier. So its agreement with the labels is partly fitted. Its rules were fixed before its last run over the breaking changes.

- `packet_answers.jsonl`: its answer for each of the 695 items of packet v1.
- `results.json`: the share it settles, and how often each labelling pass and the checker say the same (`packet`); and the same for all
  breaking changes of the calibration slice and the pilot sample (`breaking_changes`), by kind, quarter and popularity.

Made by `python -m ntr.settled items`, the settling program, and `python -m ntr.settled score`.

Where it is wrong itself: versions installed under another name (`"@typescript/native": "npm:typescript@7"`, three claims, one mistake shared with the checker),
a tool that comes with a package of another name (`pnpm changeset`), and a library that a lock file still resolves for another package (E149).
