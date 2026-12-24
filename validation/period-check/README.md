# A small reading behind the calendar-period finding

On the calibration slice the share of breaking changes that were *left stale* fell through 2026
(`PROTOCOL.md`, section 7.2). Before writing that down, two groups of 15 path claims each were drawn at
random from the slice, after the scan date, and read against the repository's history. The reading was
made by the language model that built the pipeline. It is a check of the program's labels, not a
validation sample, and no estimate uses it. One line per item is in `items.jsonl`.

**Group 1: the program says the claim left the note in the commit that removed its target.** All 15 are
right: the target went and the claim left in that commit.

| What happened | Items |
|---|---|
| the note was corrected and lives on | 12 |
| the whole note was deleted together with its folder | 3 |

The three in the second row led to a change. A note that ends in the breaking commit was neither
corrected nor left stale, so such claims are now counted apart (`PROTOCOL.md`, section 5.5). On the slice
736 of the 942 path claims concerned came from one repository that removed many packages.

**Group 2: the exact target is gone and the program still says true, because it found the name at another
place.**

| What happened | Items | Is the claim stale? |
|---|---|---|
| the target had moved under another folder | 8 | yes by the codebook, no by the checker |
| the name matched something unrelated | 4 | yes: missed by the checker |
| the target was gone; the program recorded it as stale at a later commit | 3 | yes, counted later |

So the checker misses some staleness. The amount is bounded by sensitivity analysis S16, which counts every
claim of this group as stale, and is measured by the third sheet of the labelling packet. It does not
explain the fall: with all of group 2 counted, the rate for paths is 0.78 per 100 claim-months before the
scan date and 0.27 after it.
