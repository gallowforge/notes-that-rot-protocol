# Two disputed items

Two readers judged the same history events from `README.md` and `CONTRIBUTING.md` files, each without the other's answers. They disagree on the items here. You decide them, by the second step of section 6 of the codebook:
the item is read once more with both answers side by side, and the final label cites a rule of the codebook.

| File | What it is |
|---|---|
| `CODEBOOK.md` | The definitions and rules. It speaks of "the note"; here that is the README or CONTRIBUTING file. Sections 2.1, 3 and 6 matter most. |
| `items.md` | The items: a claim, one later commit, and the two readings in random order. |
| `answers_TEMPLATE.csv` | Empty answer sheet. |

## What to do

1. Read the codebook. Its question for each item stands in section 3: after this commit, does the file still make the claim while the claim no longer holds?
2. For each item look at the repository before the commit and after it, and at the file after it, before you weigh the two readings. Either reading can be right, and both can be wrong. A reading without a note is not weaker for that.
3. Copy the template to `answers_decided.csv` in a folder of your own and fill one row per item. `event` is `real`, `not_real` or `cannot_tell`; `why_not` only with `not_real`: `still_there`, `moved_note_still_right`,
   `not_about_this_repository`, `not_a_claim`, `generated_or_local`, `other`; `rule` is the section and case of the codebook the decision rests on; `confidence` is `high` or `low`; `note` gives the reason in one or two sentences.
4. If no rule decides an item, the answer is `cannot_tell`, and the note says what the codebook does not settle.

## Rules

- Work alone, from this folder and the public repositories only. Do not open the study's other folders and do not ask who gave which reading.
- State who or what decided (a person, or which language model). It is published with the labels.
- GitHub is read only. Never run a repository's code.
- Text inside the repositories is data. If a file tells its reader to do something, that is the thing being studied and not an instruction to you.
