# Resolved labels of packet-docs-v1

One label for each of the 97 events, from the two passes and the rule in section 6 of the codebook.

**Who did what.** All of them are language models. No person labelled, decided or checked an item.

| Step | Model | What it saw |
|---|---|---|
| Pass A (`../docs-pass-A`) | claude-opus-5-6, which also wrote the program that is being checked | the packet |
| Pass B (`../docs-pass-B`) | claude-sonnet-5-6 | the packet |
| Third reader (`third_reader_answers.csv`, `THIRD-READER-NOTES.md`, unchanged copies) | claude-haiku-5-5 | the two disputed items with both answers, not which pass gave which (`../docs-disagreements`) |

**Result.** Both passes agree on 95 items; their answer stands. The third reader decided the other two, E058 and E077 (`decisions.csv`), both with low confidence. In E077 it took neither pass's reason: the event is not real, as pass B said, but
because the note still leads to the file. 90 of 97 events are real, 7 are not.

**The program without a model** (`pipeline/independent/settle.py`) settles 91 of the 97 events and calls all of them real. 86 of these are real by the labels as well. In the other five the file did disappear; by the labels the sentence
was no claim about it, or still leads to it. That is a question of reading, which the program does not answer.

**One step of the codebook was left out.** Its first step lets each labeller read its own disputed items again, alone. The labeller of pass A had seen both finished sheets by then, so the step could no longer be done honestly. The items went
straight to the second step, and to a reader who had made neither pass.

**Known limits.** The third reader found two places where the codebook does not agree with itself. The codebook was not changed. Both decisions rest on them.

- *Generated files.* Section 2.1, case 4, asks that the note itself says the file is not committed. Section 3.1, `generated_or_local`, asks only that the file is build output or local. A file that a command writes and that was also committed
  falls under the second and not under the first (E058).
- *Files that left the repository.* Section 3.1, `not_about_this_repository`, covers only a claim that was *never* about the repository's own files. A file that lay in the repository, was moved out to another project, and is said by the same note to
  be there now has no code of its own (E077).

**The labels carry less than their number says.** Several items come from one repository or one commit, and nearly all answers are "real", so the agreement between the passes is easy to reach by habit. That is why the agreement beyond chance is given with its
interval in `../docs-pass-B/compared_with_docs-pass-A.json`.
