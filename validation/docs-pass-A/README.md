# Labelling pass A of packet-docs-v1

First-pass labels of the 97 events in `../packet-docs-v1`: claims in `README.md` and `CONTRIBUTING.md` files, and the commit after which the program calls them wrong.

**Who made them.** A language model (claude-opus-5-6), the same one that wrote the study's program. No person labelled an item. The pass is therefore not independent of the program. The second pass is made
by another model that sees neither these answers nor the program's.

**How.** For every item the labeller read four things, fetched through GitHub's read-only interface: the lines around the claim when it was written, the file after the commit, and the list of files before and after the commit.
A script fetched them and put them side by side; it decided nothing. Where that left a doubt, further files were read at the item's commit. No answer was filled in as a default. Nothing from a repository was run.

**What it did not see.** The key (`../packet-docs-v1-key.jsonl`) and the results of the program without a model for these items. The commit that adds this folder comes before any comparison.

**Weak points.**

- The labeller knows how the program reads a note, and knew the resolved labels of `packet-v1`.
- Items of one repository often come from one commit, so the 97 answers are fewer independent observations than their number suggests.
- Three items (E018, E054, E078) name folders in which results are to be saved. They are labelled real because the note shows the folders in its picture of the repository; a reader who takes only the sentence would say "not a claim".

Format check: `cd pipeline && ./run.sh validate check ../validation/docs-pass-A/answers_events_passA.csv`.
