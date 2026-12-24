"""The labels every correction uses, and which claims can count as staleness the checker missed (PROTOCOL.md, section 8.2).

Which labels: all of them. Every packet that went through the two passes, the resolution and the second look at the events
(`validation/packet-*-results.json`) is added up, whatever its numbers are. A packet for the held-out repositories is labelled and
locked before any held-out result is computed; from then on its labels count like the others.

Which claims: a claim enters the decay analysis because the checker found it true when it was written. For most the checker found the
thing at the place the note names. For some it accepted a weaker match (a file of that name somewhere else). Such a claim was never true in the
strict sense the labellers use, so a labeller who calls it false at the latest commit has not found a claim that went stale. Only claims
matched at the named place when they were written can therefore count as missed staleness.
"""

from __future__ import annotations

import json
from collections import Counter

from .history import LOOSE
from .paths import ROOT

FOLDER = ROOT / "validation"
MATCH = "packet-v1-still-match.json"  # item -> how the claim was matched when it was written; beside the key, whose hash is public
SETS = ("pass_A", "pass_B", "both_agree_only", "resolved", "audited")


def loose_from_the_start(born_reason: str | None) -> bool:
    return (born_reason or "") in LOOSE


def still_stratum(r: dict) -> str:
    """The strata of the claims still in a note: found only elsewhere by now, target or manifest changed since, neither."""
    if r["ctype"] != "version" and r.get("loose_idx") is not None:
        return "elsewhere"
    return "changed" if r["target_touch"] else "quiet"


def add(a: dict, b: dict) -> dict:
    """Two trees of counts added up; whatever is no count is kept from the first."""
    out = dict(a)
    for k, x in b.items():
        out[k] = x if k not in out else add(out[k], x) if isinstance(x, dict) and isinstance(out[k], dict) else out[k] + x if isinstance(x, int) and isinstance(out[k], int) else out[k]
    return out


def _counts(part: dict) -> dict:
    """The counts of one scored set, without the shares and intervals made from them."""
    ev = part.get("events") or {}
    return {"claims": {c: {"labels": dict(x["labels"])} for c, x in (part.get("claims") or {}).items()},
            "events": {k: {"labels": dict(x["labels"]), "why_not": dict(x["why_not"])} for k, x in ev.items()},
            "missed_staleness": {k: {"strata": {h: {n: s[n] for n in ("labelled", "false", "labelled_strict", "false_strict") if n in s} for h, s in x["strata"].items()}} for k, x in (part.get("missed_staleness") or {}).items()}}


def pooled(folder=None) -> dict:
    """set of labels -> {claims, events, missed_staleness}, counts over all packets. Events of README and CONTRIBUTING have the kind "doc/path"."""
    out: dict = {}
    for f in sorted((folder or FOLDER).glob("packet-*-results.json")):
        d = json.loads(f.read_text())
        for s in SETS:
            x = d.get(s) or (d.get("resolved") if s == "audited" else None)  # a packet without a second look at the events counts with its resolved labels
            if x:
                out[s] = add(out.get(s, {}), _counts(x))
    return out


def with_documents(folder=None) -> bool:
    """Do events of README and CONTRIBUTING have resolved labels?"""
    return bool(((pooled(folder).get("audited") or {}).get("events") or {}).get("doc/path"))


def one_out(cells: dict[str, Counter | dict], estimate) -> dict:
    """The estimate again without each single label. cells: name -> {answer: count}; estimate(cells) -> number or None.

    All labels of one cell with the same answer are alike, so one of each is enough. `moves`: the largest change as a share of the estimate."""
    full = estimate(cells)
    out = []
    for name, c in cells.items():
        for ans, n in c.items():
            if n:
                e = estimate(cells | {name: dict(c) | {ans: n - 1}})
                if e is not None:
                    out.append((e, f"{name}: one label \"{ans}\""))
    if full is None or not out:
        return {"est": full, "lowest": None, "highest": None, "moves": None, "by": None}
    worst = max(out, key=lambda x: abs(x[0] - full))
    move = abs(worst[0] - full) / abs(full) if full else None
    return {"est": round(full, 5), "lowest": round(min(out)[0], 5), "highest": round(max(out)[0], 5), "moves": move and round(move, 3), "by": worst[1], "hangs_on_one_label": bool(move and move > 0.1)}
