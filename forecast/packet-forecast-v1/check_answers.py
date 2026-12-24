"""check_answers.py SHEET.csv: looks only at the form of a filled forecast sheet."""
import csv, pathlib, re, sys


def options(text):
    out = {}
    for line in text.splitlines():
        m = re.match(r"\| `(Q\d\d)` \|", line)
        if m:
            out[m.group(1)] = re.findall(r"`([^`]+)`", line.rstrip(" |").rsplit(" | ", 1)[1])
    return out


def faults(rows, allowed):
    if [r.get("question") for r in rows] != list(allowed):
        yield "the questions are not those of the empty sheet, in its order"
        return
    for r in rows:
        q = r["question"]
        if r["answer"] not in allowed[q] + ["cannot say"]:
            yield f"{q}: answer = {r['answer']!r}, allowed: {', '.join(allowed[q])}, cannot say"
        if not (r["why"] or "").strip():
            yield f"{q}: why is empty"


if __name__ == "__main__":
    allowed = options((pathlib.Path(__file__).resolve().parent / "QUESTIONS.md").read_text())
    with open(sys.argv[1], newline="") as fh:
        f = list(faults(list(csv.DictReader(fh)), allowed))
    print("\n".join(f) or "form is right")
    sys.exit(bool(f))
