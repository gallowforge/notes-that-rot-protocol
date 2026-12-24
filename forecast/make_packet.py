"""make_packet.py: writes the empty sheet and the hashes of packet-forecast-v1 from QUESTIONS.md. Run once, before a reader gets it."""
import csv, hashlib, re
from pathlib import Path

P = Path(__file__).resolve().parent / "packet-forecast-v1"


def options(text: str) -> dict[str, list[str]]:
    """question -> its options, in the order of QUESTIONS.md (the last column holds nothing else in back-ticks)"""
    out = {}
    for line in text.splitlines():
        if m := re.match(r"\| `(Q\d\d)` \|", line):
            out[m.group(1)] = re.findall(r"`([^`]+)`", line.rstrip(" |").rsplit(" | ", 1)[1])
    return out


if __name__ == "__main__":
    with open(P / "answers_TEMPLATE.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["question", "answer", "why"])
        w.writerows([q, "", ""] for q in options((P / "QUESTIONS.md").read_text()))
    names = ["QUESTIONS.md", "README.md", "answers_TEMPLATE.csv", "check_answers.py"]
    (P / "SHA256SUMS").write_text("".join(f"{hashlib.sha256((P / n).read_bytes()).hexdigest()}  {n}\n" for n in names))
