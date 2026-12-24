"""Items for the independent settling program (`pipeline/independent/settle.py`), and its answers against everything else.

    python -m ntr.settled items              writes data/settle/packet.jsonl and data/settle/changes.jsonl (the data seen before the plan was fixed)
    python -m ntr.settled score              packet answers against both labelling passes; all breaking changes against the checker
    python -m ntr.settled items-of PACKET    writes data/settle/PACKET.jsonl for another packet
    python -m ntr.settled held-out-items     writes data/settle/changes-held-out.jsonl: every breaking change of the held-out repositories
    python -m ntr.settled held-out-score     the same comparison with the checker for them

The settling program shares no code with the study's checker. This module only hands it items and compares.
"""

from __future__ import annotations

import gzip
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

from .packet import ROOT
from .paths import DATA_DIR
from .policy import kind_of
from .study import seen_before, stream_files
from .validate import prop, read_sheet

OUT = DATA_DIR / "settle"
DEST = ROOT / "validation" / "settled"
SEEN_RUNS, HELD_OUT_RUNS = ["calib", "fresh215"], ["cohort", "fresh"]


def _line(excerpt: str) -> str | None:
    """The marked line of an excerpt, unless it was cut for display."""
    row = next((x for x in excerpt.split("\n") if x.startswith(">>")), None)
    text = row.split("|", 1)[1].strip() if row and "|" in row else None
    return None if not text or len(text) >= 215 else text


def packet_items(name: str = "packet-v1") -> list[dict]:
    key = {k["item"]: k for k in map(json.loads, (ROOT / "validation" / f"{name}-key.jsonl").read_text().splitlines())}
    out = []
    for part in ("claims", "still", "events"):
        f = ROOT / "validation" / name / f"{part}.jsonl"
        for d in map(json.loads, f.read_text().splitlines() if f.exists() else ()):
            k = key[d["item"]]
            change = part == "events"
            out.append({"id": d["item"], "repo": d["repository"], "file": d["file"], "ctype": k["ctype"], "target": d["claim_target"], "text": d["claim_text"], "wd": d.get("working_directory_stated"),
                        "commit": d["commit_in_question"] if change else d["commit"], "mode": "change" if change else "state", "line_text": _line(d["excerpt_when_introduced"]) if change else None})
    return out


def change_items(runs: list[str], skip: set[str] = frozenset()) -> list[dict]:
    """Every breaking change of a claim in an instruction file: left stale, or corrected in the same commit."""
    out = []
    for fn in stream_files(runs):
        d = json.load(gzip.open(fn))
        if d["meta"]["full_name"].lower() in skip:
            continue
        for n, r in enumerate((d.get("history") or {}).get("rows") or []):
            if r["prevalent"] or r["truncated"] or r["born_verdict"] != "true" or r["group"] != "agent":
                continue
            stale = r["event"] == "became_false"
            fixed = r["event"] == "removed_true" and r["cochange"] and not r["removed_with_file"] and not r["moved"]
            if stale or fixed:
                out.append({"id": f"{r['repo']}#{n}", "repo": r["repo"], "file": r["file"], "ctype": r["ctype"], "target": r["target"], "text": r["span"] or r["target"], "wd": (r.get("attrs") or {}).get("cwd"),
                            "commit": r["false_sha"] if stale else r["event_sha"], "mode": "change", "line_text": r.get("ltext"), "checker": "left stale" if stale else "corrected", "days": r["event_days"], "born_time": r["born_time"]})
    return out


def _answers(name: str) -> dict:
    return {d["id"]: d for d in map(json.loads, (OUT / f"{name}.out.jsonl").read_text().splitlines())}


def _against(items: list[str], mech: dict, truth: dict) -> dict:
    """Of the settled items for which the other side also gives a plain true or false (or real / not real): how often both say the same."""
    both = [i for i in items if truth.get(i) in ("true", "false", "real", "not_real")]
    return prop(sum(mech[i]["answer"] == truth[i] for i in both), len(both)) | {"differ": sorted(i for i in both if mech[i]["answer"] != truth[i])}


def score_packet() -> dict:
    """How much of the packet needs no model, and how often the model labels and the checker say the same there."""
    from .validate import kind_of_key, label_of, sheets, the_key

    key, mech = the_key()[1], _answers("packet")
    if set(mech) != set(key):
        raise SystemExit("the settling program has not answered every item of the packet")
    who = {}
    for n in ("pass-A", "pass-B", "resolved"):
        c, e, st = sheets(str(ROOT / "validation" / n))
        who[n] = {r["item"]: label_of(r) for r in c + st} | {r["item"]: r["event"] for r in e}
    audit = read_sheet(str(ROOT / "validation" / "audit-events" / "answers_events_audit.csv"), "event")
    who["audited"] = {r["item"]: r["event"] for r in audit}
    who["checker"] = {i: "real" if i[0] == "E" else k["pipeline_verdict"] for i, k in key.items()}
    res: dict = {}
    for part, name in (("C", "claims"), ("S", "still"), ("E", "events")):
        for kind in ("path", "command", "version", "all"):
            ii = [i for i in key if i[0] == part and kind in (kind_of_key(key[i]), "all")]
            # an event whose note was corrected in the same commit is no stale claim: for the checker's "real" that is a contradiction
            m = {i: mech[i] | {"answer": "not_real"} if mech[i]["answer"] == "corrected" else mech[i] for i in ii}
            st = [i for i in ii if m[i]["answer"] != "unsettled"]
            res[f"{name}/{kind}"] = {"items": len(ii), "settled": prop(len(st), len(ii)), "answers": dict(Counter(m[i]["answer"] for i in ii)),
                                     "same_as": {n: _against(st, m, w) for n, w in who.items() if part == "E" or n != "audited"},
                                     "settled_but_not_a_claim_for_a_reader": sum(who["resolved"][i] == "not_claim" for i in st) if part != "E" else None}
    return res


def quarter(t: float) -> str:
    d = datetime.fromtimestamp(t, timezone.utc)
    return f"{d.year}Q{(d.month - 1) // 3 + 1}"


def score_changes(name: str = "changes", runs: list[str] = SEEN_RUNS) -> dict:
    """Every breaking change the checker reports, against the settling program: confirmed, contradicted, not settled."""
    items = [json.loads(x) for x in (OUT / f"{name}.jsonl").read_text().splitlines()]
    mech, stars = _answers(name), {}
    if len(mech) != len(items):
        raise SystemExit("the settling program has not answered every breaking change")
    for fn in stream_files(runs):
        m = json.load(gzip.open(fn))["meta"]
        stars[m["full_name"]] = m.get("stars") or 0
    cells: dict = defaultdict(lambda: {"confirmed": 0, "contradicted": 0, "not settled": 0, "why": Counter()})
    for i in items:
        r = mech[i["id"]]
        want, a = ("real" if i["checker"] == "left stale" else "corrected"), r["answer"]
        if a == "unsettled" and (r.get("before") or ["", ""])[0] == "true" and (r.get("after") or ["", ""])[0] == "false" and want == "corrected" and r["note_after"] == "gone":
            a = "corrected"  # the text left this note, and stands in another one: the study's row for this note ends either way
        got = "confirmed" if a == want else "not settled" if a == "unsettled" else "contradicted"
        q = quarter(i["born_time"] + (i["days"] or 0) * 86400)
        for tag in ("all", kind_of(i), q, f"{kind_of(i)} {q}", "stars above 1000" if stars[i["repo"]] > 1000 else "stars up to 1000"):
            c = cells[f"{i['checker']}/{tag}"]
            c[got] += 1
            if got == "contradicted":
                c["why"][f"{(r.get('before') or [''])[0]} > {(r.get('after') or [''])[0]}, note: {r.get('note_after')}"] += 1
    return {k: {"changes": (n := c["confirmed"] + c["contradicted"] + c["not settled"]), "settled": prop(n - c["not settled"], n), "contradicted_of_settled": prop(c["contradicted"], n - c["not settled"]), "why": dict(c["why"])} for k, c in sorted(cells.items())}


def main(argv: list[str]) -> None:
    what = {"items": lambda: (("packet", packet_items()), ("changes", change_items(SEEN_RUNS))), "items-of": lambda: ((argv[1], packet_items(argv[1])),),
            "held-out-items": lambda: (("changes-held-out", change_items(HELD_OUT_RUNS, seen_before())),)}.get(argv[0])
    if argv[0] == "held-out-score":
        DEST.mkdir(exist_ok=True)
        (DEST / "results-held-out.json").write_text(json.dumps({"breaking_changes": score_changes("changes-held-out", HELD_OUT_RUNS)}, indent=1))
        return
    if what:
        OUT.mkdir(parents=True, exist_ok=True)
        for name, rows in what():
            (OUT / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
            print(name, len(rows), "items", len({r["repo"] for r in rows}), "repositories")
        return
    res = {"packet": score_packet(), "breaking_changes": score_changes()}
    DEST.mkdir(exist_ok=True)
    (DEST / "results.json").write_text(json.dumps(res, indent=1))
    (DEST / "packet_answers.jsonl").write_text((OUT / "packet.out.jsonl").read_text())
    for k, d in res["packet"].items():
        print(k, "settled", d["settled"]["k"], "/", d["items"], {n: f"{x['k']}/{x['n']}" for n, x in d["same_as"].items()})
    for k, d in res["breaking_changes"].items():
        print(k, d["changes"], "settled", d["settled"]["k"], "contradicted", d["contradicted_of_settled"]["k"], d["contradicted_of_settled"]["wilson95"], d["why"])


if __name__ == "__main__":
    main(sys.argv[1:])
