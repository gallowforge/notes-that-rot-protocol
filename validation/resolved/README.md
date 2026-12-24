# Resolved labels of packet v1

One label per item, from the two passes and the rule in section 6 of the codebook.

**Who decided.** A language model (claude-opus-5-6), the one that made pass A and wrote the program that is being
checked. It had seen both answers of every item it decided. No person decided or checked an item. So the resolved labels
are not a third independent opinion: they are the two passes, with 66 disagreements settled by one side of them.

**How.**

- Both passes agree (629 items): their answer stands.
- They disagree (47 claims, 6 "still" items, 13 events): the item was read again with both answers and notes side by side,
  against the repository where the notes did not settle it. `decisions.csv` holds both answers, the decision, the rule of the
  codebook it rests on, and the reason in one line. An item that no rule decides is *cannot tell* and counts against the program.
- 44 decisions agree with pass B, 21 with pass A, 1 with neither.

**One step of the codebook was skipped.** Its first step lets each labeller read its own disagreements again alone, without
the other's answer. By the time the event sheet was finished, the labeller of pass A had already seen both sheets. The step could
no longer be done honestly, and all disagreements went straight to the second step.

**"The note is still right" (8 events in pass B, none in pass A).** This was the one systematic difference between the
passes. Read from the repositories, pass B is right in all eight. Five are path claims and three are commands, so it does not concern
paths only. There are two causes:

- In five (E006, E051, E070, E072, E131) the breaking commit rewrote the sentence, so that it now says that the thing is gone or
  where it went. The program saw the old name in the new sentence and counted a stale claim.
- In three (E075, E091, E132) the breaking commit moved the text to another note, where it stands unchanged and wrong. The
  program follows a claim that moves (PROTOCOL.md, section 5.5), so by the study's own rule these are stale claims. By the codebook,
  which asks about the note that the item names, they are not. The codebook decides here, against the program.

**Files.** `answers_*_resolved.csv` have the columns of the answer sheets, and `how` (both passes agree / decided).
Points of the codebook that turned out unclear are in `../codebook-amendments.md`. They hold for later labelling only.
