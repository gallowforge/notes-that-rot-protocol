"""Builds the folder for the dated public copy of the protocol: public-record/notes-that-rot-protocol-vX.Y/.

    python -m ntr.record

Only committed files go in. Files that would unblind a labeller or that contain whole texts of studied repositories stay
out; their SHA-256 hashes are listed instead, so that it can be shown later that they already existed and did not change.
Nothing is uploaded by this program.
"""

from __future__ import annotations

import getpass
import hashlib
import json
import re
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

from . import numbers
from .extract import GRAMMAR_VERSION
from .history import HISTORY_VERSION
from .paths import DATA_DIR, ROOT

OUT = ROOT / "public-record"
TITLE = "Notes That Rot: how instruction files for coding agents go stale, and what each way of noticing it costs. Study protocol"
PUBLIC = ("PROTOCOL.md", "RESPONSE-TO-REVIEW.md", "RESPONSE-TO-RECOUNT.md", "RESPONSE-TO-REVIEW-2.md", "results/", "DEVIATIONS.md", "CALIBRATION.md", "PILOT.md", "DATA-DICTIONARY.md", "references.bib", "figures/", "pipeline/", "validation/packet-v1/CODEBOOK.md",
          "validation/packet-v1/README.md", "validation/packet-v1/SAMPLE.json", "validation/recall-v1/README.md", "validation/recall-v1/results.json", "validation/recall-v2/README.md",
          "validation/recall-v2/results.json", "validation/recall-v2/draw.py", "validation/recall-v2/score.py", "validation/period-check/README.md", "validation/pass-A/", "validation/pass-B/", "validation/resolved/",
          "validation/audit-events/", "validation/settled/", "validation/codebook-amendments.md", "validation/packet-v1-results.json",
          "validation/packet-docs-v1/README.md", "validation/packet-docs-v1/CODEBOOK.md", "validation/packet-docs-v1/SAMPLE.json", "validation/packet-docs-v1-results.json", "validation/packet-v1-still-match.json", "forecast/",
          "validation/planted-truth/", "validation/controls/README.md", "validation/controls/controls_slice.json", "validation/controls/controls_pilot.json",
          "validation/controls/controls_both.json")
HELD_BACK = ("validation/",)  # everything else under it is hashed, not copied
DOCS_ANSWERS = ("validation/docs-pass-A/", "validation/docs-pass-B/", "validation/docs-disagreements/", "validation/docs-disagreements-key.json", "validation/docs-resolved/")
if (ROOT / "validation" / "docs-resolved").exists():  # the answers of one labeller come out only when the other has finished; until then their hashes do
    PUBLIC += DOCS_ANSWERS
INTERNAL = ("GATE-A.md", "TEN-QUESTIONS.md", "FULL-RUN.md", "review-2-prep/", "EXPLAINED.md", "pipeline/text/EXPLAINED.md", "RELATED-WORK.md", "BRIEF.md", ".gitignore")
MUST_BE_COMMITTED = ("PROTOCOL.md", "RESPONSE-TO-REVIEW.md", "RESPONSE-TO-RECOUNT.md", "RESPONSE-TO-REVIEW-2.md")
SAMPLE_OF = ("half are a random draw from the projects of a published dataset that had a context file for coding agents when it was scanned, between September 2025 and March 2026; "
             "half are drawn in fixed shares by popularity and language from what GitHub's search returned in December 2026, among projects that then held an instruction file. "
             "The two halves are reported apart as well as together, and together they stand for no wider population")

MIT = """MIT License

Copyright (c) 2026 Ali Husain

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation
files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy,
modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE,
ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def private_words() -> dict[str, re.Pattern]:
    """What must not stand in the folder, read from this machine when the program runs, so that this file names none of it."""
    user, home, host = getpass.getuser(), str(Path.home()), socket.gethostname().split(".")[0]
    word = lambda w: rf"(?<![A-Za-z0-9]){re.escape(w)}(?![A-Za-z0-9])"
    conf = Path.home() / ".ssh" / "config"
    hosts = {h for line in re.findall(r"^\s*Host(?:Name)?\s+(.+)$", conf.read_text() if conf.exists() else "", re.M | re.I) for h in line.split() if re.search(r"[-.\d]", h) and not re.search(r"[*?]|github|gitlab", h)}  # one plain word would hit names of repositories
    return {"home path": re.compile(re.escape(home)), "login name": re.compile(word(user), re.I), "host name": re.compile(word(host), re.I),
            "name of another machine": re.compile("|".join(map(word, sorted(hosts))) or r"(?!)", re.I)}


def check_folder(dest: Path) -> list[str]:
    """Everything in the folder that a stranger should not read, and the folder's own checksum test in a fresh copy elsewhere."""
    out, pats = [], private_words()
    mail, fine = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}"), re.compile(r"example\.|@v?\d|\.(md|js|ts|invalid)$|users\.noreply")
    for p in sorted(x for x in dest.rglob("*") if x.is_file()):
        t, name = p.read_bytes().decode("utf-8", "replace"), str(p.relative_to(dest))
        out += [f"{what} in {name}" for what, rx in pats.items() if rx.search(name) or p.suffix != ".png" and rx.search(t)]
        if p.suffix != ".png" and any(not fine.search(m) for m in mail.findall(t)):
            out.append(f"looks like an e-mail address: {name}")
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "copy"
        shutil.copytree(dest, copy)
        r = subprocess.run(["sha256sum", "-c", "--strict", "--quiet", "SHA256SUMS"], cwd=copy, capture_output=True, text=True)
        listed = {line.split("  ", 1)[1] for line in (copy / "SHA256SUMS").read_text().splitlines()}
        there = {str(p.relative_to(copy)) for p in copy.rglob("*") if p.is_file()} - {"SHA256SUMS"}
        if r.returncode or listed != there:
            out.append(f"SHA256SUMS fails in a fresh copy: {(r.stdout + r.stderr).strip()[:200] or sorted(listed ^ there)[:3]}")
    return out


def main() -> None:
    protocol = (ROOT / "PROTOCOL.md").read_text()
    version = re.search(r"Version (\d+\.\d+)", protocol).group(1)
    dest = OUT / f"notes-that-rot-protocol-v{version}"
    assert dest.parent == OUT and OUT.parent == ROOT
    if dest.exists():
        assert (dest / "SHA256SUMS").exists(), f"{dest} was not made by this program"
        shutil.rmtree(dest)  # only this program writes here
    dest.mkdir(parents=True)
    (dest / "SHA256SUMS").write_text("")  # marks the folder as made by this program, also when it is interrupted
    tracked, commit = git("ls-files").split("\n")[:-1], git("rev-parse", "HEAD").strip()
    internal = lambda f: f in INTERNAL or any(x.endswith("/") and f.startswith(x) for x in INTERNAL)
    dirty = [f for f in git("diff", "--name-only", "HEAD").split() if not internal(f)]
    copied = set(tracked) | {"references.bib"}
    missing = [f for f in MUST_BE_COMMITTED if f not in tracked]
    problems = [f"not committed: {f}" for f in dirty + missing]
    problems += [f"open token in {f}" for f in PUBLIC if f.endswith(".md") and (ROOT / f).exists() and "⟦" in (ROOT / f).read_text()]
    ns = numbers.names()
    problems += [f"numbers out of date: {d.name} (python -m ntr.numbers --write)" for s, d in numbers.documents().items() if d.read_text() != numbers.build(s.read_text(), ns)]
    held = {}
    for f in sorted(copied | set(missing)):
        p = ROOT / f
        if internal(f) or not p.exists():
            continue
        if f in PUBLIC or any(x.endswith("/") and f.startswith(x) for x in PUBLIC):
            (dest / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dest / f)
        elif f.startswith(HELD_BACK):
            held[f] = sha(p.read_bytes())
    for p in (*(ROOT / "validation").glob("packet-*-key.jsonl"), *(DATA_DIR / "sample" / f for f in ("full_cohort.jsonl", "fresh_candidates.jsonl"))):  # hashed whether or not they are committed
        held[str(p.relative_to(ROOT))] = sha(p.read_bytes())
    (dest / "sample").mkdir()
    for f in ("calibration_slice.jsonl", "fresh_pilot.jsonl", "full_cohort.jsonl"):
        rows = [json.loads(x) for x in (DATA_DIR / "sample" / f).open()]
        (dest / "sample" / f.replace(".jsonl", ".txt")).write_text("".join(r["full_name"] + "\n" for r in rows))
    (dest / "LICENSE-CODE.txt").write_text(MIT)
    (dest / "LICENSE-TEXT.txt").write_text("The text, data and figures of this record are licensed under the Creative Commons Attribution 4.0 International licence (CC BY 4.0):\n"
                                           "https://creativecommons.org/licenses/by/4.0/legalcode\n\nThe code under pipeline/ and the .py files under validation/ are under the MIT licence (LICENSE-CODE.txt).\n\n"
                                           "The lists calibration_slice.txt and full_cohort.txt are derived from the dataset of Galster et al., A Dataset of Agentic AI Coding\n"
                                           "Tool Configurations (https://doi.org/10.1145/3805760.3814922), under its CC BY 4.0 licence.\n")
    (dest / "HELD-BACK.sha256").write_text("".join(f"{h}  {f}\n" for f, h in sorted(held.items())))
    (dest / ".zenodo.json").write_text(json.dumps({
        "title": TITLE, "upload_type": "publication", "publication_type": "other", "version": version, "creators": [{"name": "Husain, Ali"}], "access_right": "open", "license": "cc-by-4.0",
        "description": "<p>Study protocol, measuring instrument, calibration report and sample lists of a study of how instruction files for coding agents go stale in 4,000 public repositories: " + SAMPLE_OF + ". "
                       "Registered before the full data run. The code is under the MIT licence, the text under CC BY 4.0.</p>",
        "keywords": ["coding agents", "software documentation", "mining software repositories", "survival analysis", "study protocol"]}, indent=1) + "\n")
    (dest / "README.md").write_text(f"""# Notes That Rot: study protocol, version {version}

This is the dated public copy of the plan of a study of instruction files for coding agents: how often
their statements about a repository stop being true, how they are corrected, and what each way of
noticing it would have caught and cost. It was fixed before the full data run. Section 2 of
`PROTOCOL.md` says what had already been seen.

What the 4,000 repositories are a sample of: {SAMPLE_OF}.

| File | What it is |
|---|---|
| `PROTOCOL.md` | The plan: questions, hypotheses, samples, definitions, analyses, threats |
| `RESPONSE-TO-REVIEW.md` | What a review of version 1.0 found and what was changed |
| `RESPONSE-TO-RECOUNT.md` | What a second computation of the results found and what was changed |
| `RESPONSE-TO-REVIEW-2.md` | What a review of version 1.1 found and what was changed |
| `results/seen/` | The results on the data already seen (aggregates), from which every measured number in the documents is filled in: `python -m ntr.numbers --check` |
| `DEVIATIONS.md` | What departed from the plan before this date, and where any later change will be listed |
| `CALIBRATION.md`, `PILOT.md` | What was measured before the plan was fixed |
| `DATA-DICTIONARY.md` | Every field of the raw records and every rule needed to compute the main results again |
| `pipeline/` | The instrument (grammar {GRAMMAR_VERSION}, history rules {HISTORY_VERSION}), its rules in `GRAMMAR.md` and its tests |
| `pipeline/text/` | Not a second copy of the documents: the same texts with a formula in place of every measured number, from which the documents are built |
| `forecast/` | Questions to readers who have not seen any result, and how their answers will be scored |
| `validation/` | The labelling codebook, both labelling passes, their resolution, the second look at the events, what a separate program settles without a model, the recall readings, the test on synthetic repositories with a known answer, and the controls |
| `sample/` | The repositories of the calibration slice, the pilot and the cohort part of the full run. The new repositories are taken in order from a list of candidates that was drawn and hashed before this date (section 4.2 of the plan); the hash is in `HELD-BACK.sha256`, and the list comes out with the data |
| `HELD-BACK.sha256` | Hashes of files that exist but are not here: the two lists drawn for the full run with their details, the labelling items with excerpts of studied files, the program's verdicts on them, and sheets with whole texts of studied files |
| `SHA256SUMS` | Hashes of everything in this folder |

The reviews themselves are working notes and are not here; each response states every finding it answers.

The labels that measure the instrument's accuracy were made by language models. No label was checked one by one by a person
(`PROTOCOL.md`, section 6). `validation/packet-v1/README.md` is unchanged since the labellers worked from it; the folder `../owner-subset` that it names was dropped (`DEVIATIONS.md`).

Source commit: `{commit}`.

The author maintains Holdfast, a tool built on one of the policies this study compares
(`PROTOCOL.md`, section 7.4).

Code: MIT. Text and data: CC BY 4.0 (`LICENSE-TEXT.txt`).
""")
    files = sorted(p for p in dest.rglob("*") if p.is_file() and p != dest / "SHA256SUMS")  # the list cannot hold its own hash
    (dest / "SHA256SUMS").write_text("".join(f"{sha(p.read_bytes())}  {p.relative_to(dest)}\n" for p in files))
    problems += check_folder(dest)
    print(f"{dest}: {len(files) + 1} files, {len(held)} held back")
    print("ready to publish" if not problems else "NOT READY:\n  " + "\n  ".join(problems))


if __name__ == "__main__":
    main()
