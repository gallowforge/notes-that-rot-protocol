# Labelling pass A of packet v1

These are the first-pass labels of the 695 items in `../packet-v1` (420 claims, 150 events, 125 claims
still in a note).

**Who made them.** A language model (claude-opus-5-6), the same one that wrote the extraction program.
No person labelled these items. The pass is therefore not independent of the program: the labeller knew
how it reads a note. The second pass is made by a different model on a sealed copy of the packet.

**How.** The labeller read the codebook, then each item in a shortened display (the text around the
claim and the raw lookups, with long lines cut). Where that did not settle an item, it read the named
file at the item's commit through GitHub's read-only interface. Nothing from a repository was run.
Items were not all opened on GitHub: most labels rest on the packet's own excerpt and lookups.

**What it did not see.** The key (`../packet-v1-key.jsonl`) and the second pass were not opened during
the labelling. The commit that adds this folder comes before any comparison.

**Weak points.**

- Claims whose first reading was too uncertain were read a second time in the same pass; only the last
  label is in the sheet.
- For "still" and "event" items the labeller filled in the common answer (claim is true; event is real)
  where nothing spoke against it. A labeller doing this can overlook an error of the program, which
  would make the program look better than it is.
- A bare file name with no folder named near it is labelled "false, but elsewhere yes", with low
  confidence. The codebook has no rule of its own for this case.

Format check: `cd pipeline && ./run.sh validate check ../validation/pass-A/answers_*.csv`.
