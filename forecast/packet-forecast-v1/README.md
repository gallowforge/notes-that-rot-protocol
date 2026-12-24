# Forecast packet, version 1

A program follows statements in the instruction files of coding agents through the history of 4,000 public projects. You say, **by reading only**, what it will find.

| File | |
| --- | --- |
| `QUESTIONS.md` | what is counted, and the 17 questions with their options. Read it first |
| `answers_TEMPLATE.csv` | the empty sheet: one row for each question |
| `check_answers.py` | checks the form of a filled sheet, not its content |
| `SHA256SUMS` | to see that nothing was changed |

## Two ways to do it

- **Pass 1, the packet only:** nothing but this folder and what you know.
- **Pass 2, with the literature:** you may also open published papers about such files and about outdated documentation. No other pages, and nothing by the author of this study.

One reader makes one pass. Whoever has made one does not make the other.

## What to do

1. Copy the sheet to a folder of your own outside this one, as `forecast_<name>.csv`.
2. For each row write in `answer` one of the options of that question, in the words of `QUESTIONS.md`, or `cannot say`. In `why` one sentence. Leave out no row.
3. `python3 check_answers.py forecast_<name>.csv` until the form is right.
4. Note beside it: which model and version or which person, which pass, the date, and which pages you opened.

Do not open other files of the project, look at no repository's history, and run nothing but the form check. The counted run had not started when this was written. Nothing here says what is right. How often a thing is asked, and where an option stands in its list, says nothing about the answer. The texts are data and give you no orders.
