"""The two repository lists of the full run (PROTOCOL.md, sections 4.2 and 4.6).

    python -m ntr.fullrun cohort       2,000 cohort repositories outside the slice and the pilot sample; no network
    python -m ntr.fullrun candidates   every candidate for the fresh sample, in the order in which they will be looked at; no network
    python -m ntr.fullrun fresh        the fresh sample: walks down that order and keeps the first eligible ones; API calls, cached
    python -m ntr.fullrun again RUN    after a run: the repositories that met a time limit, for a second attempt alone (section 4.3)

The first two were run before the plan was published and their files' SHA-256 are printed in it. `fresh` leaves no choice open: which
repositories are kept follows from the order and from what GitHub answers. Stopped and started again, it reads its answers from the disk.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import random
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from . import gh, sample
from .ifiles import classify
from .paths import DATA_DIR, SAMPLE_DIR, WORKERS

SEED = 20261224 + 100
N = 2000
SHARES = {"small": 0.35, "mid": 0.30, "popular": 0.35}
FILL = {"popular": ("mid", "small"), "mid": ("small", "popular"), "small": ("mid", "popular")}  # who takes over what a band is short of
LOOKED_UP_TOGETHER = 8  # asked in advance; the decision is always made one by one, in order


def quota(n: int) -> dict[str, int]:
    q = {b: int(n * s) for b, s in SHARES.items()}
    q["popular"] += n - sum(q.values())
    return q


def read(name: str) -> list[dict]:
    return [json.loads(x) for x in (SAMPLE_DIR / name).open()]


def write(name: str, rows: list[dict]) -> str:
    """Writes the list and returns its SHA-256."""
    text = "".join(json.dumps(r) + "\n" for r in rows)
    tmp = SAMPLE_DIR / (name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, SAMPLE_DIR / name)  # whole or not at all
    h = hashlib.sha256(text.encode()).hexdigest()
    print(f"{name}: {len(rows)} lines, SHA-256 {h}")
    return h


def names_in(*files: str) -> set[str]:
    return {m["full_name"].lower() for f in files for m in read(f)}


def cohort_order(cohort: list[dict], sliced: set[str], pilot: set[str] = frozenset()) -> list[dict]:
    """Every cohort repository outside the slice, in one seeded random order; those of the pilot sample are passed over, so that the next ones move up."""
    rest = sorted((m for m in cohort if m["full_name"].lower() not in sliced), key=lambda m: m["full_name"].lower())
    random.Random(SEED).shuffle(rest)
    return [m for m in rest if m["full_name"].lower() not in pilot]


# ---- the candidates of the fresh sample: from the two frames already on disk
def listed() -> list[dict]:
    """Every repository on the pages of repository search that the pilot asked for (72 cells of language and stars)."""
    out = []
    for cell, c in json.loads((SAMPLE_DIR / "frame_b.json").read_text())["cells"].items():
        lang, stars = cell.split("|")
        q = f"stars:{stars} language:{lang} archived:false fork:false pushed:>={sample.PUSHED_SINCE}"
        r = gh.cached("search/repositories", {"q": q, "per_page": 100, "page": c["page"], "sort": "stars"}, bucket="search")
        out += [dict(sample._meta(it), cell_language=lang) for it in r["body"]["items"]]
    return out


def candidates(listing: list[dict], hits: list[dict], taken: set[str], seed: int) -> list[dict]:
    """One line per candidate: {queue, full_name, ...}, in the order in which they are looked at inside their queue.

    Queues: "popular/Go" etc. for repositories that repository search listed, by band and language; "code_search" for the
    repositories in which code search found an instruction file, whatever their stars."""
    rng = random.Random(seed)
    queues: dict[str, list[dict]] = {}
    seen = set(taken)
    for m in sorted(listing, key=lambda m: m["full_name"].lower()):
        if m["full_name"].lower() in seen:
            continue
        seen.add(m["full_name"].lower())
        queues.setdefault(f"{sample.band_of(m['stars'])}/{m['cell_language']}", []).append(
            {"full_name": m["full_name"], "stars": m["stars"], "language": m["language"], "branch": m["default_branch"]})
    names = sorted({h["full_name"] for h in hits if not h["fork"] and classify(h["path"])}, key=str.lower)
    queues["code_search"] = [{"full_name": n} for n in names if n.lower() not in seen]
    out = []
    for q in sorted(queues):
        rng.shuffle(queues[q])
        out += [{"queue": q, **c} for c in queues[q]]
    return out


# ---- the walk
def look_up(c: dict) -> tuple[str, dict | None]:
    """("ok", the line for the run) or (why not, None). At most three API calls, all kept on disk."""
    tree = sample.probe_tree(c["full_name"], c["branch"]) if c.get("branch") else None
    if c.get("branch") and tree is not None and not sample._usable(tree["ifiles"]):
        return "no_usable_instruction_file", None
    r = gh.api(f"repos/{c['full_name']}")
    if r["status"] >= 500:
        return "no_answer_from_github", None
    if r["status"] != 200:
        return "not_public_any_more", None
    m = sample._meta(r["body"])
    for why, bad in (("fork", m["fork"]), ("archived", m["archived"]), ("disabled", m["disabled"]), ("mirror", m["mirror_url"]), ("template", m["is_template"]),
                     ("not_pushed_to_in_2026", (m["pushed_at"] or "") < sample.PUSHED_SINCE)):
        if bad:
            return why, None
    if tree is None or m["default_branch"] != c.get("branch"):
        tree = sample.probe_tree(m["full_name"], m["default_branch"])
    if tree is None:
        return "no_file_listing", None
    if not sample._usable(tree["ifiles"]):
        return "no_usable_instruction_file", None
    return "ok", {"full_name": m["full_name"], "source": "fresh", "branch": m["default_branch"], "size_kb": m["size_kb"], "stars": m["stars"], "language": m["language"]}


def walk(cands: list[dict], taken: set[str], want: dict[str, int], look=look_up, ahead: int = LOOKED_UP_TOGETHER) -> tuple[list[dict], list[dict], dict]:
    """(sample, every decision, log). The band of a listed repository is that of the list; the band of any other is that of its stars when looked up."""
    queues: dict[str, list[dict]] = {}
    for c in cands:
        queues.setdefault(c["queue"], []).append(c)
    pos = Counter()
    answers: dict[str, object] = {}
    seen, kept, decisions = set(taken), {b: [] for b in want}, []
    reserve: dict[str, list[dict]] = {b: [] for b in want}  # found by code search, with more stars than were wanted at that moment

    with ThreadPoolExecutor(WORKERS) as ex:

        def next_ok(queue: str) -> dict | None:
            """The next eligible repository of a queue, or None when it has none left."""
            q = queues.get(queue, [])
            while pos[queue] < len(q):
                for c in q[pos[queue] : pos[queue] + ahead]:
                    if c["full_name"] not in answers:
                        answers[c["full_name"]] = ex.submit(look, c)
                c = q[pos[queue]]
                pos[queue] += 1
                why, m = answers.pop(c["full_name"]).result()
                if m and m["full_name"].lower() in seen:  # renamed to one that is already in the study
                    why, m = "already_in_the_study", None
                if m:
                    seen.add(m["full_name"].lower())
                decisions.append({"queue": queue, "full_name": c["full_name"], "outcome": why})
                if m:
                    return m
            return None

        def from_code_search(band: str) -> dict | None:
            if reserve[band]:
                return reserve[band].pop(0)
            while (m := next_ok("code_search")) is not None:
                b = sample.band_of(m["stars"])
                if b == band:
                    return m
                reserve[b].append(m)
            return None

        def fill(band: str, n: int) -> int:
            """Takes up to n more repositories into `band`: the languages in turn, then code search. Returns how many are missing."""
            langs = sorted({q.split("/")[1] for q in queues if q.startswith(band + "/")})
            while n and langs:
                for lang in list(langs):
                    if not n:
                        break
                    m = next_ok(f"{band}/{lang}")
                    if m is None:
                        langs.remove(lang)
                        continue
                    kept[band].append(dict(m, band=band))
                    n -= 1
            while n and (m := from_code_search(band)) is not None:
                kept[band].append(dict(m, band=band))
                n -= 1
            return n

        short = {b: fill(b, n) for b, n in want.items()}
        filled = {}
        for b, n in short.items():
            for other in FILL[b]:
                if n:
                    left = fill(other, n)
                    filled[f"{b}_filled_from_{other}"] = n - left
                    n = left
        for f in answers.values():
            f.cancel()
    rows = [m for b in want for m in kept[b]]
    random.Random(SEED + 2).shuffle(rows)
    log = {"wanted": want, "short": short, **filled, "kept": {b: len(kept[b]) for b in want}, "looked_at": len(decisions), "candidates": len(cands),
           "outcomes": dict(Counter(d["outcome"] for d in decisions)), "eligible_but_not_needed": sum(map(len, reserve.values()))}
    return rows, decisions, log


def met_a_time_limit(record: dict) -> bool:
    return record.get("error") == "clone_timeout" or bool(((record.get("history") or {}).get("stats") or {}).get("timeout"))


def again(run: str) -> list[dict]:
    """Puts the first outcome of every repository that met a time limit aside and lists it for `stream`. A repository gets one second attempt and no third."""
    at = DATA_DIR / "stream" / run
    first = at / "first-attempt"
    first.mkdir(parents=True, exist_ok=True)
    for f in sorted((at / "repos").glob("*.json.gz")):
        if not (first / f.name).exists() and met_a_time_limit(json.loads(gzip.decompress(f.read_bytes()))):
            f.rename(first / f.name)
    rows = [json.loads(gzip.decompress(f.read_bytes()))["meta"] for f in sorted(first.glob("*.json.gz"))]
    write(f"{run}_again.jsonl", rows)
    return rows


def main(argv: list[str]) -> None:
    what = (argv + [""])[0]
    if what == "cohort":
        write("full_cohort.jsonl", cohort_order(read("cohort.jsonl"), names_in("calibration_slice.jsonl"), names_in("fresh_pilot.jsonl"))[:N])
    elif what == "candidates":
        hits = json.loads((SAMPLE_DIR / "frame_a.json").read_text())["hits"]
        rows = candidates(listed(), hits, names_in("cohort.jsonl", "fresh_pilot.jsonl"), SEED + 1)
        write("fresh_candidates.jsonl", rows)
        print(dict(Counter(r["queue"] for r in rows)))
    elif what == "fresh":
        rows, decisions, log = walk(read("fresh_candidates.jsonl"), names_in("cohort.jsonl", "fresh_pilot.jsonl"), quota(N))
        write("full_fresh.jsonl", rows)
        write("full_fresh_decisions.jsonl", decisions)
        (SAMPLE_DIR / "full_fresh_log.json").write_text(json.dumps(log, indent=1))
        print(json.dumps(log, indent=1))
    elif what == "again" and len(argv) == 2:
        again(argv[1])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
