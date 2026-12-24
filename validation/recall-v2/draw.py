"""Draw the files of the second recall reading from the bare clones of the 215 pilot repositories (data/clones).

One file per repository, 25 to 160 lines, taken in turn from each file type, seeded. Never drawn: repositories read
end to end in the pilot or in recall-v1, second copies of a file, and files whose text appears in two repositories.

    cd pipeline && uv run python ../validation/recall-v2/draw.py
"""
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from ntr.extract import GRAMMAR_VERSION, extract
from ntr.gitrepo import Repo
from ntr.check import Tree
from ntr.head import instruction_files, norm_hash, sketch, sketch_jaccard
from ntr.paths import DATA_DIR, ROOT

N, SEED = 40, 20261224 + 2
HERE = Path(__file__).parent


def main() -> None:
    val = ROOT / "validation"
    earlier = {json.loads(x)["repo"].lower() for x in (val / "recall-v1" / "recall_files.jsonl").open()}
    earlier |= {str(json.loads(x).get("repo", "")).lower() for x in (val / "pilot_recall.jsonl").open()}
    names = {json.loads(x)["full_name"] for x in (DATA_DIR / "sample" / "fresh_pilot.jsonl").open()}
    files, texts = [], {}
    for d in sorted((DATA_DIR / "clones").iterdir()):
        full = next((n for n in names if n.replace("/", "__") == d.name.removesuffix(".git") or n.replace("/", "_") == d.name.removesuffix(".git")), None)
        if full is None or full.lower() in earlier:
            continue
        r = Repo(d)
        t = Tree(r, r.head(), eager=True)
        top, kept = sorted({n.split("/")[0] for n in t.listing.entries})[:60], []
        for f in instruction_files(t)[0]:
            text = t.read(f["path"]) or ""
            sk = sketch(text)
            if len(text) < 200 or any(sketch_jaccard(sk, k) >= 0.8 for k in kept):
                continue
            kept.append(sk)
            if 25 <= len(text.splitlines()) <= 160:
                files.append(dict(f, repo=full, head=r.head(), lines=len(text.splitlines()), norm_hash=norm_hash(text)))
                texts[(full, f["path"])] = (text, top)
    dup = Counter(h for _, h in {(f["repo"], f["norm_hash"]) for f in files})
    files = [f for f in files if dup[f["norm_hash"]] == 1]
    files.sort(key=lambda f: (f["repo"].lower(), f["path"]))
    rng, by_type = random.Random(SEED), defaultdict(list)
    for f in files:
        by_type[f["type"]].append(f)
    for lst in by_type.values():
        rng.shuffle(lst)
    picked, used = [], set()
    while len(picked) < N and any(by_type.values()):
        for ty in sorted(by_type):
            lst = by_type[ty]
            while lst and lst[-1]["repo"] in used:
                lst.pop()
            if lst and len(picked) < N:
                f = lst.pop()
                used.add(f["repo"])
                picked.append(f)
    with (HERE / "recall_sheet.txt").open("w") as out, (HERE / "recall_files.jsonl").open("w") as idx:
        for k, f in enumerate(picked, 1):
            text, top = texts[(f["repo"], f["path"])]
            claims, by_line = extract(text, f["path"]), defaultdict(list)
            for c in claims:
                by_line[c.line].append(f"{c.ctype}:{c.target}")
            out.write(f"=== R{k:02d}  {f['repo']}  {f['path']}  ({f['type']}, {f['lines']} lines, {len(claims)} claims extracted)  commit {f['head'][:12]}\n    top-level entries: {top}\n")
            for n, line in enumerate(text.splitlines(), 1):
                out.write(f"{n:4d}| {line}" + (("   <== " + "; ".join(by_line[n])) if n in by_line else "") + "\n")
            out.write("\n")
            idx.write(json.dumps({"rid": f"R{k:02d}", "repo": f["repo"], "path": f["path"], "commit": f["head"], "type": f["type"], "lines": f["lines"], "n_claims": len(claims), "gv": GRAMMAR_VERSION}) + "\n")
    print("pool", len(files), "picked", len(picked), Counter(f["type"] for f in picked))


if __name__ == "__main__":
    main()
