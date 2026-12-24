"""RQ1 pilot: extract claims from every instruction file at HEAD and check them.

Run:  python -m ntr.head
Writes data/out/files.jsonl (one row per instruction file) and
data/out/claims_head.jsonl (one row per claim).
"""

from __future__ import annotations

import posixpath

import hashlib
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import manifests as mf
from .check import Tree, check, load_gitignore
from .extract import GRAMMAR_VERSION, TREE_CHARS, Claim, extract
from .fetch import clone_dir
from .gitrepo import FetchFailed, Repo
from .ifiles import classify
from .paths import OUT_DIR, SAMPLE_DIR, WORKERS

MIN_BYTES = 200  # a shorter file is a pointer or a stub, not a note
MAX_FILES = 60  # at most this many instruction files of one repository, by the same rule for living and for deleted files
GENERATED_MARK = re.compile(r"(auto-?generated|generated (by|from|with)|do not edit|managed by|this file is (generated|synced|maintained by))", re.I)


def instruction_files(tree: Tree) -> tuple[list[dict], dict]:
    """Instruction files to analyse at this commit, plus counts of what was left out."""
    L = tree.listing
    found, stats = [], {"symlinks": 0, "same_blob_aliases": 0, "over_cap": 0}
    links: list[tuple[str, str]] = []
    seen_oids: set[str] = set()
    aliases: list[str] = []
    for path, (mode, typ, oid) in sorted(L.entries.items(), key=lambda kv: (kv[0].count("/"), kv[0])):
        t = classify(path)
        if not t or typ != "blob":
            continue
        if mode == "120000":
            stats["symlinks"] += 1
            links.append((path, oid))
            continue
        if oid in seen_oids:
            stats["same_blob_aliases"] += 1
            aliases.append(path)
            continue
        seen_oids.add(oid)
        found.append({"path": path, "type": t, "oid": oid})
    stats["over_cap"] = max(0, len(found) - MAX_FILES)
    stats["not_followed"] = [f["path"] for f in found[MAX_FILES:]] + aliases  # they exist, so nothing renamed into them was deleted
    # Where the links point. A link to another instruction file adds nothing (that file is analysed under its own
    # name). A link to a file with any other name (AGENTS.md -> CONTRIBUTING.md) is recorded: the target is not
    # followed as an instruction file, and it is not a comparison document either, because agents are sent to it.
    stats["links"], stats["link_targets"] = [], []
    if links:
        try:
            blobs = tree.repo.read_blobs([oid for _, oid in links[:50]], max_bytes=4096)
        except Exception:
            blobs = {}
        for path, oid in links[:50]:
            raw = blobs.get(oid)
            if raw is None:
                stats["links"].append({"path": path, "target": None, "kind": "unreadable"})
                continue
            dest = raw.decode("utf-8", errors="replace").strip()
            full = posixpath.normpath(posixpath.join(posixpath.dirname(path), dest)) if dest and not dest.startswith("/") else None
            e = L.entries.get(full) if full and not full.startswith("..") else None
            kind = "outside_or_missing" if e is None else "directory" if e[1] != "blob" else "instruction_file" if classify(full) else "other_file"
            stats["links"].append({"path": path, "target": full if e is not None else dest[:200], "kind": kind})
            if kind == "other_file":
                stats["link_targets"].append(full)
    return found[:MAX_FILES], stats


def manifest_prefetch(tree: Tree, claims: list[Claim]) -> None:
    """Fetch, in one round trip, the manifests the checks are going to read."""
    types = {c.ctype for c in claims}
    L = tree.listing
    want: list[str] = [".gitignore"]

    def named(names, cap):
        out = []
        for n in names:
            out += L.by_base.get(n, [])
        out.sort(key=lambda p: (p.count("/"), p))
        return out[:cap]

    if "cmd_make" in types:
        want += named(mf.MAKEFILE_NAMES, 100) + [p for p in L.entries if p.endswith(".mk")][:100]
    if "cmd_pkg_script" in types:
        want += named(("package.json",), 300)
    if "cmd_just" in types:
        want += named(mf.JUSTFILE_NAMES, 60)
    if "cmd_task" in types:
        want += named(mf.TASKFILE_NAMES, 60)
    if "cmd_cargo_alias" in types:
        want += [p for p in L.entries if p.endswith((".cargo/config.toml", ".cargo/config"))][:30]
    if "cmd_cargo_pkg" in types:
        want += named(("Cargo.toml",), 400)
    if "cmd_composer_script" in types or "version" in types:
        want += named(("composer.json",), 60)
    if "cmd_deno_task" in types:
        want += named(("deno.json", "deno.jsonc"), 60)
    if "version" in types:
        want += named(("package.json",), 300) + named(("go.mod", "pyproject.toml"), 60) + [".nvmrc", ".node-version", ".python-version", ".tool-versions"]
        want += [p for p in L.entries if p.rsplit("/", 1)[-1].startswith("requirements") and p.endswith(".txt")][:20]
    tree.read_many([p for p in dict.fromkeys(want) if not any(s in ("node_modules", "vendor") for s in p.split("/"))])


def norm_hash(text: str) -> str:
    return hashlib.sha1(re.sub(r"\s+", " ", text.lower()).strip().encode()).hexdigest()


def shingles(text: str, k: int = 5) -> set[int]:
    words = re.findall(r"\w+", text.lower())
    return {hash(" ".join(words[i : i + k])) for i in range(max(1, len(words) - k + 1))}


def sketch(text: str, k: int = 64, w: int = 5) -> list[int]:
    """Bottom-k sketch of the word 5-grams of a text: stable across runs, enough to estimate Jaccard overlap without keeping the text."""
    words = re.findall(r"\w+", text.lower())
    hs = {int.from_bytes(hashlib.blake2b(" ".join(words[i : i + w]).encode(), digest_size=7).digest(), "big") for i in range(max(1, len(words) - w + 1))}
    return sorted(hs)[:k]


def print_of(text: str) -> dict:
    """What the copy rule compares."""
    return {"norm_hash": norm_hash(text), "sketch": sketch(text)}


def sketch_jaccard(a: list[int], b: list[int], k: int = 64) -> float:
    """Jaccard estimate from two bottom-k sketches."""
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    union = sorted(sa | sb)[: min(k, len(sa | sb))]
    return sum(1 for x in union if x in sa and x in sb) / len(union)


def analyse(meta: dict, repo_path=None, with_docs: bool = False, rev: str | None = None) -> dict:
    """Claims at one commit (HEAD by default). with_docs adds the comparison documents (README, CONTRIBUTING) as group "doc"."""
    name = meta["full_name"]
    t0 = time.monotonic()
    repo = Repo(repo_path or clone_dir(name))
    try:
        head = rev or repo.head()
        tree = Tree(repo, head, eager=True)
    except Exception as e:  # clone failed or empty
        return {"full_name": name, "error": str(e)[:200], "files": [], "claims": []}
    ifs, stats = instruction_files(tree)
    group = {f["path"]: "agent" for f in ifs}
    if with_docs and ifs:
        from .history import doc_files

        docs = [f for f in doc_files(tree) if f["path"] not in stats["link_targets"]]
        ifs = ifs + docs
        group.update({f["path"]: "doc" for f in docs})
    texts = tree.read_many([f["path"] for f in ifs])
    files, per_file_claims = [], []
    for f in ifs:
        text = texts.get(f["path"])
        if text is None or len(text.encode()) < MIN_BYTES:
            stats["too_small_or_unreadable"] = stats.get("too_small_or_unreadable", 0) + 1
            continue
        claims = extract(text, f["path"])
        lines = text.splitlines()
        files.append(
            {
                "repo": name, "path": f["path"], "type": f["type"], "group": group[f["path"]], "oid": f["oid"], "bytes": len(text.encode()), "lines": len(lines),
                "norm_hash": norm_hash(text), "sketch": sketch(text), "n_claims": len(claims),
                "tree_lines": sum(1 for l in lines if any(t in l for t in TREE_CHARS)),
                "generated_marker": bool(GENERATED_MARK.search("\n".join(lines[:15]))),
                "_text": text,
            }
        )
        per_file_claims.append(claims)
    # the same note saved under several tool names (AGENTS.md, CLAUDE.md, .cursorrules ...) is analysed once
    sh = [shingles(f["_text"]) for f in files]
    for a in range(len(files)):
        for b in range(a):
            if files[a]["group"] == "agent" and files[b]["group"] == "agent" and files[b].get("mirror_of") is None and sh[a] and len(sh[a] & sh[b]) / len(sh[a] | sh[b]) >= 0.8:
                files[a]["mirror_of"] = files[b]["path"]
                break
    stats["mirror_files"] = sum(1 for f in files if f.get("mirror_of"))
    per_file_claims = [cl if not f.get("mirror_of") else [] for f, cl in zip(files, per_file_claims)]
    all_claims = [c for cl in per_file_claims for c in cl]
    rows = []
    if all_claims:
        manifest_prefetch(tree, all_claims)
        gi = load_gitignore(tree)
        for c in all_claims:
            try:
                v = check(c, tree, c.file, gi)
                verdict, reason, resolved = v.verdict, v.reason, v.resolved
            except FetchFailed:
                raise
            except Exception as e:
                verdict, reason, resolved = "nc", f"checker_error:{type(e).__name__}", None
            rows.append(
                {
                    "repo": name, "band": meta.get("band"), "language": meta.get("language"), "stars": meta.get("stars"), "head": head, "gv": GRAMMAR_VERSION,
                    "group": group[c.file], "file": c.file, "file_type": classify(c.file) if group[c.file] == "agent" else ("README.md" if c.file.lower() == "readme.md" else "CONTRIBUTING.md"), "line": c.line, "span": c.span, "ctype": c.ctype, "subtype": c.subtype,
                    "target": c.target, "attrs": c.attrs, "n_mentions": c.n_mentions, "verdict": verdict, "reason": reason, "resolved": resolved,
                }
            )
    return {"full_name": name, "head": head, "n_tree_entries": len(tree.listing.entries), "stats": stats, "files": files, "claims": rows,
            "seconds": round(time.monotonic() - t0, 2)}


def safe_analyse(meta: dict) -> dict:
    try:
        return analyse(meta)
    except Exception as e:
        return {"full_name": meta["full_name"], "error": f"{type(e).__name__}: {str(e)[:200]}", "files": [], "claims": []}


def near_duplicates(files: list[dict], threshold: float = 0.8) -> set[tuple[str, str]]:
    """Files (repo, path) to drop: same normalised text, or >= threshold shingle overlap, with a file in ANOTHER repository."""
    drop: set[tuple[str, str]] = set()
    files = [f for f in files if not f.get("mirror_of")]
    sh = [shingles(f["_text"]) for f in files]
    for i, a in enumerate(files):
        if (a["repo"], a["path"]) in drop:
            continue
        for j in range(i + 1, len(files)):
            b = files[j]
            if a["repo"] == b["repo"] or (b["repo"], b["path"]) in drop:
                continue
            if a["norm_hash"] == b["norm_hash"]:
                drop.add((b["repo"], b["path"]))
                a["dup_group"] = b["dup_group"] = a["norm_hash"][:8]
                continue
            inter = len(sh[i] & sh[j])
            if inter and inter / len(sh[i] | sh[j]) >= threshold:
                drop.add((b["repo"], b["path"]))
                a["dup_group"] = b["dup_group"] = a["norm_hash"][:8]
    # the first member of a group is boilerplate too: it is not about its repository either
    groups = {f.get("dup_group") for f in files if f.get("dup_group")}
    for f in files:
        if f.get("dup_group") in groups:
            drop.add((f["repo"], f["path"]))
    return drop


def main(argv: list[str]) -> None:
    sample = json.loads((SAMPLE_DIR / "sample.json").read_text())["repos"]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(WORKERS) as ex:
        results = list(ex.map(safe_analyse, sample))
    files = [f for r in results for f in r["files"]]
    drop = near_duplicates(files)
    with (OUT_DIR / "files.jsonl").open("w") as fo:
        for f in files:
            f = dict(f, near_duplicate=(f["repo"], f["path"]) in drop or bool(f.get("mirror_of")), cross_repo_duplicate=(f["repo"], f["path"]) in drop)
            f.pop("_text")
            fo.write(json.dumps(f) + "\n")
    with (OUT_DIR / "claims_head.jsonl").open("w") as fo:
        for r in results:
            for c in r["claims"]:
                c["near_duplicate_file"] = (c["repo"], c["file"]) in drop
                fo.write(json.dumps(c) + "\n")
    with (OUT_DIR / "repos_head.jsonl").open("w") as fo:
        for r in results:
            fo.write(json.dumps({k: v for k, v in r.items() if k not in ("files", "claims")} | {"n_files": len(r["files"]), "n_claims": len(r["claims"])}) + "\n")
    n_claims = sum(len(r["claims"]) for r in results)
    print(f"repos {len(results)} files {len(files)} near-dup files dropped {len(drop)} claims {n_claims}")


if __name__ == "__main__":
    main(sys.argv[1:])
