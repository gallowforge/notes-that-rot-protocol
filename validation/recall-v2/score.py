"""Recall of the claim extractor on 40 instruction files read end to end, none of them used to write the grammar (see README.md in this folder).

Input: recall_sheet.txt (the files with what grammar 1.1 extracted) and missed.jsonl (claims a reader found that were not
extracted, and extracted items that are not claims about the repository). Output: results.json.
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent.parent / "pipeline" / "src"))
from ntr.stats import wilson  # noqa: E402

kind = lambda c: "version" if c.startswith("version") else "path" if c.startswith("path") else "command"
found, rid = defaultdict(set), None
for line in (HERE / "recall_sheet.txt").open():
    if m := re.match(r"=== (R\d+)", line):
        rid = m.group(1)
    if m := re.match(r"\s*\d+\|.*   <== (.*)$", line):
        found[rid] |= set(m.group(1).split("; "))
rows = [json.loads(x) for x in (HERE / "missed.jsonl").open()]
wrong = {(r["rid"], r["claim"]) for r in rows if r["label"] == "not_a_repository_claim"}
missed = [r for r in rows if r["label"] == "missed"]
assert all(c in found[r] for r, c in wrong), [x for x in wrong if x[1] not in found[x[0]]]
pattern = lambda t: t.startswith("@") or any(x in t for x in "<*{[")
out = {"files": 40, "extracted_by": "grammar 1.1", "read_by": "a language model (the one that built the pipeline)", "kinds": {}}
for k in ("path", "command", "version"):
    ex = [(r, c) for r in found for c in found[r] if kind(c) == k]
    good = [x for x in ex if x not in wrong]
    plain = [x for x in good if not pattern(x[1].split(":", 1)[1])]
    ms = [r for r in missed if r["kind"] == k]
    mplain = [r for r in ms if r["form"] not in ("front_matter_glob", "glob", "glob_in_tree")]
    out["kinds"][k] = {"extracted": len(ex), "of_these_not_claims_about_the_repository": len(ex) - len(good), "found": len(good), "missed": len(ms),
                       "recall": [round(100 * x, 1) for x in wilson(len(good), len(good) + len(ms))],
                       "recall_without_patterns": [round(100 * x, 1) for x in wilson(len(plain), len(plain) + len(mplain))], "found_missed_without_patterns": [len(plain), len(mplain)],
                       "missed_forms": dict(Counter(r["form"] for r in ms).most_common())}
(HERE / "results.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
