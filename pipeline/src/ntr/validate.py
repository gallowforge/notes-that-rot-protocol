"""Scoring of the hand validation (packet built by `ntr.packet`).

  python -m ntr.validate check  ANSWERS.csv [...]          is the sheet complete and well formed?
  python -m ntr.validate compare DIR_A DIR_B               agreement of two passes, for the sheets both have
  python -m ntr.validate score  DIR_A [DIR_B [DIR_RESOLVED [DIR_AUDIT]]]
                                                           precision by stratum; with two passes, Cohen's kappa and the list of disagreements

Another packet than packet-v1 is named first: --packet packet-docs-v1. A packet may lack a kind of sheet if its key lacks that kind of item.

DIR_AUDIT holds only an events sheet: a second, harder look at every event. It is scored as "audited", together with the
resolved claims, and it is the one the error analysis uses (`ntr.labelerror`). A DIR holds one labeller's three sheets: answers_claims*.csv, answers_events*.csv, answers_still*.csv.

Grammar versions are never mixed. Every packet item, every key row and every answer row carries the grammar
version it belongs to; scoring stops with an error if the answer sheet, the key and the running pipeline do not
all name the same version. Labels made for one grammar say nothing about the verdicts of another: after a grammar
change the affected strata are labelled again (PROTOCOL.md, deviations).

The pilot's validation code (grammars 0.2 and 0.3) is in the repository history, at the commit of PILOT.md.
"""

from __future__ import annotations

import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from .extract import GRAMMAR_VERSION
from .labels import FOLDER, MATCH, loose_from_the_start
from .stats import wilson

KEY = FOLDER / "packet-v1-key.jsonl"
OUT = FOLDER / "packet-v1-results.json"
CLAIM_VALUES = {"is_claim": {"yes", "no", "unsure"}, "truth": {"true", "false", "cannot_tell", ""}, "elsewhere": {"yes", "no", ""}, "confidence": {"high", "low"}}
EVENT_VALUES = {"event": {"real", "not_real", "cannot_tell"}, "confidence": {"high", "low"},
                "why_not": {"", "still_there", "moved_note_still_right", "not_about_this_repository", "not_a_claim", "generated_or_local", "other"}}


class GrammarMix(SystemExit):
    pass


def one_grammar(**sources: list[dict]) -> str:
    """The single grammar version shared by every row of every source; stops the program otherwise."""
    seen = {}
    for name, rows in sources.items():
        vs = {str(r.get("gv") or r.get("grammar") or "") for r in rows}
        if len(vs) != 1 or "" in vs:
            raise GrammarMix(f"{name}: rows without a grammar version, or with several ({sorted(vs)}). Nothing was scored.")
        seen[name] = vs.pop()
    if len(set(seen.values())) != 1:
        raise GrammarMix(f"grammar versions differ between sources: {seen}. Nothing was scored.")
    v = next(iter(seen.values()))
    if v != GRAMMAR_VERSION:
        raise GrammarMix(f"the labels are for grammar {v}, the pipeline is grammar {GRAMMAR_VERSION}. Label the changed strata again; nothing was scored.")
    return v


def read_sheet(path: str, kind: str) -> list[dict]:
    rows = list(csv.DictReader(Path(path).open(newline="")))
    values = CLAIM_VALUES if kind == "claim" else EVENT_VALUES
    bad = []
    for r in rows:
        for col, ok in values.items():
            r[col] = (r.get(col) or "").strip().lower()
            if r[col] not in ok:
                bad.append((r.get("item"), col, r[col]))
        if kind == "claim" and r["is_claim"] == "yes" and r["truth"] == "":
            bad.append((r.get("item"), "truth", "empty although is_claim is yes"))
    if bad:
        raise SystemExit(f"{path}: {len(bad)} cells are empty or not one of the allowed values, for example {bad[:5]}")
    return rows


def label_of(r: dict) -> str:
    """One label per claim item: not_claim, true, false or cannot_tell."""
    if r["is_claim"] == "no":
        return "not_claim"
    if r["is_claim"] == "unsure":
        return "cannot_tell"
    return r["truth"]


def kappa(a: list[str], b: list[str], reps: int = 2000, seed: int = 7) -> dict:
    """Cohen's kappa of two labellings of the same items, with a percentile interval from resampling items."""

    def k(pairs):
        n = len(pairs)
        if not n:
            return None
        po = sum(x == y for x, y in pairs) / n
        ca, cb = Counter(x for x, _ in pairs), Counter(y for _, y in pairs)
        pe = sum(ca[c] * cb[c] for c in ca) / (n * n)
        return 1.0 if pe == 1 else (po - pe) / (1 - pe)

    pairs = list(zip(a, b))
    rng = random.Random(seed)
    bs = sorted(x for x in (k([pairs[rng.randrange(len(pairs))] for _ in pairs]) for _ in range(reps)) if x is not None) if pairs else []
    return {"n": len(pairs), "agreement": round(sum(x == y for x, y in pairs) / len(pairs), 4) if pairs else None, "kappa": round(k(pairs), 4) if pairs else None,
            "ci95": [round(bs[int(0.025 * len(bs))], 4), round(bs[int(0.975 * len(bs)) - 1], 4)] if bs else None}


def matches() -> dict:
    """item -> how the checker matched the claim when it was written (for the claims still in a note)"""
    f = KEY.with_name(KEY.name.replace("-key.jsonl", "-still-match.json")) if KEY.name != "packet-v1-key.jsonl" else FOLDER / MATCH
    return json.loads(f.read_text()) if f.exists() else {}


def missed(rows: list[dict], key: dict, reps: int = 4000, seed: int = 11) -> dict:
    """Of the claims the pipeline calls still true at the latest commit, the share that a labeller calls false, per kind.

    The sample takes more from strata where errors are likely, so every stratum's share is weighted by its true size. The
    interval comes from drawing each stratum's share from its Beta posterior (Jeffreys prior). `false_and_elsewhere` counts the part
    where the thing exists, but not where the note says: the checker accepts that, the codebook does not (PROTOCOL.md, section 5.2).
    `labelled_strict` and `false_strict` count only claims matched at the named place when they were written (`ntr.labels`)."""
    rng, how = random.Random(seed), matches()
    out = {}
    for kind in ("path", "command", "version"):
        cells: dict = defaultdict(lambda: [0, 0, 0, 0, 0, 0])  # stratum -> [size, labelled real claims, false, false and found elsewhere, labelled and false among those matched at the named place]
        for r in rows:
            k = key[r["item"]]
            if kind_of_key(k) != kind or k["pipeline_verdict"] != "true":
                continue
            c = cells[k["stratum"]]
            c[0] = k["stratum_size"]
            lab = label_of(r)
            if lab in ("true", "false"):
                c[1] += 1
                c[2] += lab == "false"
                c[3] += lab == "false" and r.get("elsewhere") == "yes"
                strict = not loose_from_the_start(how[r["item"]])
                c[4] += strict
                c[5] += strict and lab == "false"
        cells = {h: c for h, c in cells.items() if c[1]}
        N = sum(c[0] for c in cells.values())
        if not N:
            continue

        def total(j: int) -> dict:
            est = sum(c[0] * c[j] / c[1] for c in cells.values()) / N
            bs = sorted(sum(c[0] * rng.betavariate(c[j] + 0.5, c[1] - c[j] + 0.5) for c in cells.values()) / N for _ in range(reps))
            return {"share": round(est, 4), "ci95": [round(bs[int(0.025 * reps)], 4), round(bs[int(0.975 * reps)], 4)]}

        out[kind] = {"strata": {h: {"size": c[0], "labelled": c[1], "false": c[2], "false_and_elsewhere": c[3], "labelled_strict": c[4], "false_strict": c[5]} for h, c in cells.items()}, "missed": total(2), "of_which_exists_elsewhere": total(3)}
    return out


def prop(k: int, n: int) -> dict:
    p, lo, hi = wilson(k, n)
    return {"k": k, "n": n, "share": None if n == 0 else round(p, 4), "wilson95": None if n == 0 else [round(lo, 4), round(hi, 4)]}


def kind_of_key(k: dict) -> str:
    if k.get("group") == "doc":  # README and CONTRIBUTING: their own labels
        return "doc/" + kind_of_key(dict(k, group="agent"))
    return "path" if k["ctype"] == "path" else "version" if k["ctype"] == "version" else "command"


def score_pass(claims: list[dict], events: list[dict], key: dict, still: list[dict] | None = None) -> dict:
    res: dict = {"claims": {}, "events": {}}
    if still:
        res["missed_staleness"] = missed(still, key)
    by = defaultdict(list)
    for r in claims:
        k = key[r["item"]]
        by[(kind_of_key(k), k["pipeline_verdict"])].append(label_of(r))
    for (kind, verdict), labels in sorted(by.items()):
        c = Counter(labels)
        d = {"labels": dict(c)}
        if verdict in ("true", "false"):
            d["verdict_confirmed"] = prop(c[verdict], len(labels))  # a real claim about this repository, and the verdict is right
            d["verdict_confirmed_among_real_claims"] = prop(c[verdict], c["true"] + c["false"])
        else:
            d["in_fact_a_checkable_claim"] = prop(c["true"] + c["false"], len(labels))
            d["of_those_false"] = prop(c["false"], c["true"] + c["false"])
        res["claims"][f"{kind}/{verdict}"] = d
    ev = defaultdict(list)
    for r in events:
        ev[kind_of_key(key[r["item"]])].append(r)
    for kind, rows in sorted(ev.items()):
        c = Counter(r["event"] for r in rows)
        res["events"][kind] = {"labels": dict(c), "real": prop(c["real"], len(rows)), "why_not": dict(Counter(r["why_not"] for r in rows if r["event"] == "not_real"))}
    return res


def sheets(folder: str) -> tuple[list[dict], list[dict], list[dict]]:
    out, asked = [], {k["item"][0] for k in the_key()[0]}
    for part in ("claims", "events", "still"):
        found = sorted(Path(folder).glob(f"answers_{part}*.csv"))
        if not found and part[0].upper() not in asked:
            out.append([])
            continue
        if len(found) != 1:
            raise SystemExit(f"{folder}: expected one answers_{part}*.csv, found {len(found)}")
        out.append(read_sheet(str(found[0]), "event" if part == "events" else "claim"))
    return tuple(out)


def cmd_check(paths: list[str]) -> None:
    for p in paths:
        kind = "event" if "event" in Path(p).name else "claim"
        rows = read_sheet(p, kind)
        one_grammar(sheet=rows)
        print(p, "ok:", len(rows), "rows")


def the_key() -> tuple[list[dict], dict]:
    rows = [json.loads(l) for l in KEY.read_text().splitlines() if l.strip()]
    return rows, {k["item"]: k for k in rows}


def cmd_score(dirs: list[str]) -> None:
    key_rows, key = the_key()
    passes = []
    for d in dirs[:3]:
        c, e, st = sheets(d)
        one_grammar(key=key_rows, **{n: x for n, x in (("claims_sheet", c), ("events_sheet", e), ("still_sheet", st)) if x})
        gone = set(key) - {r["item"] for r in c + e + st}
        if gone:
            raise SystemExit(f"{d}: {len(gone)} items have no answer, for example {sorted(gone)[:5]}")
        passes.append((c, e, st))
    res: dict = {"grammar": GRAMMAR_VERSION, "items": {n: sum(k.startswith(p) for k in key) for n, p in (("claims", "C"), ("events", "E"), ("still", "S"))}}
    for name, (c, e, st) in zip(["pass_A", "pass_B", "resolved"], passes):
        res[name] = score_pass(c, e, key, st)
    if len(dirs) > 3:
        audit = read_sheet(str(next(Path(dirs[3]).glob("answers_events*.csv"))), "event")
        one_grammar(key=key_rows, audit=audit)
        if {r["item"] for r in audit} != {r["item"] for r in passes[2][1]}:
            raise SystemExit("the audit sheet does not hold exactly the events of the packet")
        res["audited"] = score_pass(passes[2][0], audit, key, passes[2][2])
    if len(passes) >= 2:
        (ca, ea, sa), (cb, eb, sb) = passes[0], passes[1]
        A, Bm = {r["item"]: r for r in ca + sa}, {r["item"]: r for r in cb + sb}
        EA, EB = {r["item"]: r for r in ea}, {r["item"]: r for r in eb}
        ic, is_ = sorted(i for i in A if i[0] == "C"), sorted(i for i in A if i[0] == "S")
        lab = lambda ii: kappa([label_of(A[i]) for i in ii], [label_of(Bm[i]) for i in ii])
        # agreement between two passes; who or what made them is stated in PROTOCOL.md, section 6
        res["agreement"] = {"claims_label_4_categories": lab(ic), "claims_is_claim": kappa([A[i]["is_claim"] for i in ic], [Bm[i]["is_claim"] for i in ic]), "still_label_4_categories": lab(is_),
                            "events_3_categories": kappa([EA[i]["event"] for i in sorted(EA)], [EB[i]["event"] for i in sorted(EA)])}
        for kind in ("path", "command", "version"):
            res["agreement"][f"claims_label_{kind}"] = lab([i for i in ic if kind_of_key(key[i]) == kind])
        same = lambda i: label_of(A[i]) == label_of(Bm[i])
        res["disagreements"] = {"claims": [i for i in ic if not same(i)], "still": [i for i in is_ if not same(i)], "events": [i for i in sorted(EA) if EA[i]["event"] != EB[i]["event"]]}
        res["both_agree_only"] = score_pass([A[i] for i in ic if same(i)], [EA[i] for i in sorted(EA) if EA[i]["event"] == EB[i]["event"]], key, [A[i] for i in is_ if same(i)])
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "disagreements"}, indent=1))
    if "disagreements" in res:
        print("disagreements:", {k: len(v) for k, v in res["disagreements"].items()}, f"(listed in {OUT.name})")


def confirmed(sheets_: list[dict], key: dict, items: list[str]) -> dict:
    """Per kind and verdict of the program: how many verdicts each pass confirms, how many both do, and what the other answers were."""
    out = {}
    for kind in ("path", "command", "version"):
        for verdict in ("false", "true"):
            ii = [i for i in items if kind_of_key(key[i]) == kind and key[i]["pipeline_verdict"] == verdict]
            if not ii:
                continue
            labs = [[label_of(s[i]) for i in ii] for s in sheets_]
            out[f"{kind}/{verdict}"] = {"items": len(ii), "confirmed_by_each": [prop(x.count(verdict), len(ii)) for x in labs],
                                        "confirmed_by_all": prop(sum(all(x[j] == verdict for x in labs) for j in range(len(ii))), len(ii)),
                                        "answers": [dict(Counter(x)) for x in labs]}
    return out


def cmd_compare(args: list[str]) -> None:
    """Two passes, for the sheets that exist in both folders: agreement, verdicts confirmed, list of disagreements."""
    a, b = map(Path, args[:2])
    key_rows, key = the_key()
    res: dict = {"grammar": GRAMMAR_VERSION, "passes": [a.name, b.name], "agreement": {}, "verdicts": {}, "disagreements": {}}
    for part, kind in (("claims", "claim"), ("still", "claim"), ("events", "event")):
        fa, fb = sorted(a.glob(f"answers_{part}*.csv")), sorted(b.glob(f"answers_{part}*.csv"))
        if len(fa) != 1 or len(fb) != 1:
            print(f"{part}: not in both folders, left out")
            continue
        A, B = ({r["item"]: r for r in read_sheet(str(f[0]), kind)} for f in (fa, fb))
        one_grammar(key=key_rows, a=list(A.values()), b=list(B.values()))
        want = {i for i in key if i[0] == {"claims": "C", "still": "S", "events": "E"}[part]}
        if set(A) != want or set(B) != want:
            raise SystemExit(f"{part}: a sheet does not hold exactly the {len(want)} items of the packet")
        ii = sorted(want)
        lab = label_of if kind == "claim" else (lambda r: r["event"])
        res["agreement"][part] = {"full_answer": kappa([lab(A[i]) for i in ii], [lab(B[i]) for i in ii])}
        for k in ("path", "command", "version"):
            jj = [i for i in ii if kind_of_key(key[i]) == k]
            res["agreement"][part][k] = kappa([lab(A[i]) for i in jj], [lab(B[i]) for i in jj])
        if kind == "claim":
            res["agreement"][part]["is_claim"] = kappa([A[i]["is_claim"] for i in ii], [B[i]["is_claim"] for i in ii])
            res["verdicts"][part] = confirmed([A, B], key, ii)
        res["disagreements"][part] = [[i, lab(A[i]), lab(B[i])] for i in ii if lab(A[i]) != lab(B[i])]
    out = b / f"compared_with_{a.name}.json"
    out.write_text(json.dumps(res, indent=1))
    for part, v in res["agreement"].items():
        print(part, {k: (x["n"], x["agreement"], x["kappa"], x["ci95"]) for k, x in v.items()}, "disagreements:", len(res["disagreements"][part]))
    for part, v in res["verdicts"].items():
        for c, x in v.items():
            print(f"{part:7}{c:15} n {x['items']:3}  A {x['confirmed_by_each'][0]['k']:3}  B {x['confirmed_by_each'][1]['k']:3}  both {x['confirmed_by_all']['k']:3} {x['confirmed_by_all']['wilson95']}  {x['answers']}")


if __name__ == "__main__":
    if "--packet" in sys.argv:
        at = sys.argv.index("--packet")
        KEY, OUT = FOLDER / f"{sys.argv[at + 1]}-key.jsonl", FOLDER / f"{sys.argv[at + 1]}-results.json"
        del sys.argv[at : at + 2]
    {"check": cmd_check, "compare": cmd_compare, "score": cmd_score}[sys.argv[1]](sys.argv[2:])
