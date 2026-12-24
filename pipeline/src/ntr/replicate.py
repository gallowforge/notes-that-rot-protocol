"""Replication mode: the path-claim definitions of Ghimire and Damian (arXiv 2611.29916), re-implemented.

This module exists for calibration only (CALIBRATION.md). It answers one question: does this pipeline,
when it uses THEIR definitions, give THEIR numbers on THEIR cohort? The study's own definitions live in
extract.py / check.py / history.py and are deliberately stricter.

The code below was written for this project from the definitions in their paper and replication
package (which has no licence, so no code is taken from it). The word lists are this project's own
(extract.py, check.py); where their published per-claim table shows a rule to matter, the difference
is listed in CALIBRATION.md instead of being hidden.

Their definitions, as implemented here:

  files       AGENTS.md, CLAUDE.md, .claude/CLAUDE.md, .github/copilot-instructions.md, GEMINI.md,
              .cursorrules; at least 20 lines; pointer files excluded (cohort table); README.md as the
              comparison document, from the version in effect when the first context file was created.
  inline      a single-backtick span outside code fences that contains a slash, no spaces and no shell or
              glob characters, and looks like a path: it ends with a slash, or has a known file
              extension, or starts with a common top-level folder. URLs, absolute and home paths,
              parent-relative paths, package scopes, placeholders and build or cache folders are
              dropped. Lines that speak of creating, generating, ignoring or giving an example are skipped.
  tree        entries of a directory tree drawn inside a code fence; an entry's path is built from its
              ancestors; only entries that end with a slash or have a known extension count; the line
              above the tree, when it is a single folder name, is kept as the tree's root.
  one claim   per distinct path per document (the first mention).
  check       FOUND when the path is in the commit's tree from the root (or under the tree's root), or
              is the end of a longer path (lenient matching); otherwise MISSING.
  snapshot    the last commit before the cohort's scan date.
  history     versions of the document = commits that touch it up to the snapshot. A claim is written at
              the first version that contains it and removed at the version where it disappears for
              good. Checkpoints: written, removed, last commit that touched the path, snapshot.
              valid when written = FOUND at the written commit.
  outcome     still_valid | stale_unfixed (in file, path gone at snapshot) | stale_fixed (removed from
              the file at or after the path disappeared, path gone at snapshot) | deleted_while_valid |
              never_valid | never_valid_deleted | became_valid.
              A path that disappears and is back at the snapshot is NOT stale under these rules.
  ignored     claims whose path matches the repository's root .gitignore are dropped.
"""

from __future__ import annotations

import re

import pathspec

from .check import GENERATED_DIRS, Listing, _is_placeholder
from .extract import HEDGE, KNOWN_EXT, is_tree_line, _TREE_BRANCH
from .gitrepo import Repo

REP_FILES = ("AGENTS.md", "CLAUDE.md", ".claude/CLAUDE.md", ".github/copilot-instructions.md", "GEMINI.md", ".cursorrules")
MIN_LINES = 20

# top-level folders that make a slash token "look like a path" even without an extension or a trailing slash
TOP_FOLDERS = tuple(
    x + "/"
    for x in """src lib app apps packages tests test docs scripts components server client backend frontend services web core
    utils public .github .claude modules examples tools config internal pages hooks crates cmd pkg include spec plugins
    extensions static assets e2e migrations infra deploy""".split()
)
# this project's build and cache folder list, without the agent-tool folders (which are real, tracked folders here)
_REP_GENERATED = (GENERATED_DIRS | {"data", "output", "outputs", "results", "reports", "report", "snapshots"}) - {
    ".claude", ".cursor", ".codex", ".gemini", ".agents", ".agent", ".specify", ".serena", "bin", "obj", "release", "debug", "Release", "Debug", "env", "gen", "result",
}
_SKIP_LINE = re.compile(
    r"\b(creates?|creating|add (?:a |new |your )?(?:test|file)|new file|compiles? to|outputs? to|output (?:goes|is)|generated|build output|will be|"
    r"if (?:it )?exists?|copy|your|submodule|symlink|delete|remove|gitignored|ignored|not committed|local only|mirror(?:ing)?|named|name (?:it|them))\b|→|->|=>",
    re.I,
)
_STRUCTURE_HEAD = re.compile(r"architect|structure|layout|organi[sz]|module|director|folder|codebase|overview|component|layer|package|map|where|key files|file|boundar|design", re.I)
_SEGMENTS = re.compile(r"^[\w@.\-\[\]()+]+(?:/[\w@.\-\[\]()+]+)*/?$")
_BAD_CHARS = set("*{}<>:=,;|?!#%^&\"'`\\")
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_NAME_OK = re.compile(r"^[\w@.\-()+]+/?$")
_NAME_CUT = re.compile(r" #|  | //| - | —| \(")


def _has_ext(name: str) -> bool:
    base = name.rstrip("/").rsplit("/", 1)[-1]
    if base.endswith(".env.example"):
        return True
    return "." in base.strip(".") and base.rsplit(".", 1)[-1].lower() in KNOWN_EXT


def _generated(path: str) -> bool:
    segs = [s for s in path.rstrip("/").split("/") if s]
    if any(s in _REP_GENERATED or s.endswith(("-generated", ".egg-info")) or re.fullmatch(r"dist[-\w]*", s) for s in segs):
        return True
    last = segs[-1] if segs else ""
    return last == ".env" or last.startswith(".env.") and not last.endswith(".example") or last.endswith(".log") or "local" in path.lower() or "~" in path


def _norm(tok: str) -> str:
    tok = tok.strip().strip("\"'")
    return tok[2:] if tok.startswith("./") else tok


def inline_ok(tok: str) -> bool:
    if not tok or len(tok) > 150 or " " in tok or "/" not in tok or "//" in tok or "..." in tok:
        return False
    if tok.startswith(("http", "/", "@", "~", "$", "-", "+", ".git/", "../")) or _BAD_CHARS & set(tok):
        return False
    if not _SEGMENTS.match(tok) or re.fullmatch(r"\d+(?:\.\d+)*/\d+.*", tok):
        return False
    if not (tok.endswith("/") or _has_ext(tok) or tok.startswith(TOP_FOLDERS)):
        return False
    return not _generated(tok) and not _is_placeholder(tok.rstrip("/"))


def _tree(block: list[str], start: int) -> list[dict]:
    stack: list[tuple[int, str]] = []
    root: str | None = None
    out = []
    for j, line in enumerate(block):
        m = _TREE_BRANCH.match(line) if is_tree_line(line) else None
        if not m:
            s = line.strip().split("#")[0].split("//")[0].strip()
            if (j == 0 or (root is None and not stack)) and s.endswith("/") and " " not in s and s not in ("./", "/"):
                root = s.rstrip("/")
            continue
        depth = len(m.group("pre").expandtabs(4))
        name = _NAME_CUT.split(m.group("rest"), 1)[0].strip().strip("`*")
        if not name or " " in name or not _NAME_OK.match(name) or _is_placeholder(name.rstrip("/")):
            continue
        while stack and stack[-1][0] >= depth:
            stack.pop()
        broken = any(not s[1].endswith("/") for s in stack)  # an ancestor drawn as a file
        path = "/".join([s[1].rstrip("/") for s in stack] + [name])
        stack.append((depth, name))
        if broken or not (name.endswith("/") or _has_ext(name)) or _SKIP_LINE.search(line) or HEDGE.search(line):
            continue
        path = _norm(path)
        if "..." in path or "*" in path or "<" in path or _generated(path) or (root and _is_placeholder(root)):
            continue
        out.append({"path": path, "root": root, "form": "tree", "structure": True, "line": start + j + 1})
    return out


def rep_extract(text: str) -> list[dict]:
    """One claim per distinct path: {path, root, form, structure, line}."""
    out: list[dict] = []
    head, fence, fence_start = "", None, 0
    for i, line in enumerate(text.splitlines()):
        st = line.strip()
        if st.startswith("```") or st.startswith("~~~"):
            if fence is not None:
                if any(is_tree_line(x) for x in fence):
                    out += _tree(fence, fence_start)
                fence = None
            else:
                fence, fence_start = [], i + 1
            continue
        if fence is not None:
            fence.append(line)
            continue
        m = re.match(r"^#{1,6}\s+(.*)", st)
        if m:
            head = m.group(1)
            continue
        if _SKIP_LINE.search(line) or HEDGE.search(line):
            continue
        for tok in _INLINE_CODE.findall(line):
            tok = _norm(tok)
            if inline_ok(tok):
                out.append({"path": tok, "root": None, "form": "inline", "structure": bool(_STRUCTURE_HEAD.search(head)), "line": i + 1})
    seen: dict[str, dict] = {}
    for c in out:
        seen.setdefault(c["path"].rstrip("/"), c)
    return list(seen.values())


def rep_check(claim: dict, listing: Listing) -> str:
    """'exact', 'suffix' or 'missing' (lenient matching)."""
    p = claim["path"].rstrip("/")
    cands = [p] + ([claim["root"] + "/" + p] if claim.get("root") else [])
    if any(listing.kind(q) for q in cands):
        return "exact"
    if any(listing.suffix(q) for q in cands):
        return "suffix"
    return "missing"


def _ignore_spec(text: str | None) -> pathspec.PathSpec:
    pats = []
    for ln in (text or "").splitlines():
        try:
            pathspec.PathSpec.from_lines("gitwildmatch", [ln])
            pats.append(ln)
        except Exception:
            pass
    return pathspec.PathSpec.from_lines("gitwildmatch", pats)


def outcome(c: dict) -> str:
    if c["valid_when_written"]:
        if c["in_file_at_snapshot"]:
            return "still_valid" if c["found_at_snapshot"] else "stale_unfixed"
        if c["found_at_snapshot"]:
            return "deleted_while_valid"
        g = c["path_removed_at"]
        if g is not None and c["removed_from_file_at"] is not None and c["removed_from_file_at"] >= g:
            return "stale_fixed"
        return "deleted_while_valid"
    if c["in_file_at_snapshot"]:
        return "became_valid" if c["found_at_snapshot"] else "never_valid"
    return "never_valid_deleted"


def replicate_repo(repo: Repo, name: str, files: list[str], scanned_at: str | None, ctx_created: int | None) -> dict:
    """Claims of one repository under the replication definitions, up to the snapshot.

    files: the cohort's context files for this repository. scanned_at: ISO time of the cohort's scan, or None
    for "now" (the clone's HEAD). ctx_created: epoch seconds of the first context file (README window start).
    """
    head = repo.git("rev-list", "-1", f"--before={scanned_at}", "HEAD").strip() if scanned_at else ""
    head = head or repo.head()
    head_t = int(repo.git("show", "-s", "--format=%ct", head).strip())
    listings: dict[str, Listing] = {}

    def listing(sha: str) -> Listing:
        if sha not in listings:
            if len(listings) > 40:
                listings.pop(next(iter(listings)))
            listings[sha] = Listing(repo.ls_tree_all(sha))
        return listings[sha]

    hl = Listing(repo.ls_tree_all(head))
    gi_entry = hl.entries.get(".gitignore")
    blob = repo.read_blob(gi_entry[2]) if gi_entry and gi_entry[1] == "blob" else None
    spec = _ignore_spec(blob.decode("utf-8", errors="replace") if blob else None)
    rows, docs = [], []
    for kind, path in [("context_file", f) for f in files] + [("readme", "README.md")]:
        log = repo.git("--literal-pathspecs", "log", "--format=%H %ct", head, "--", path).split()
        vers = list(zip(log[0::2], map(int, log[1::2])))[::-1]
        if not vers:
            continue
        if kind == "readme":
            if ctx_created is None:
                continue
            before = [v for v in vers if v[1] <= ctx_created]
            vers = before[-1:] + [v for v in vers if v[1] > ctx_created]
            if not vers:
                continue
        oids = {}
        for sha, _ in vers:
            e = repo.ls_paths(sha, [path]).get(path)
            if e and e[1] == "blob":
                oids[sha] = e[2]
        blobs = repo.read_blobs(list(oids.values()))
        claims: dict[str, dict] = {}
        prev: set[str] = set()
        for sha, t in vers:
            b = blobs.get(oids.get(sha, ""))
            text = b.decode("utf-8", errors="replace") if b else ""
            cur = {c["path"].rstrip("/"): c for c in rep_extract(text)}
            for p, c in cur.items():
                if p not in claims:
                    claims[p] = {"path": p, "form": c["form"], "root": c["root"], "structure": c["structure"], "written_commit": sha, "written_at": t,
                                 "valid_when_written": rep_check(c, listing(sha)) != "missing", "removed_from_file_at": None}
                else:
                    claims[p]["removed_from_file_at"] = None
            for p in prev - set(cur):
                claims[p]["removed_from_file_at"] = t
            prev = set(cur)
        for p, c in claims.items():
            cands = [p] + ([c["root"] + "/" + p] if c["root"] else [])
            try:
                if any(spec.match_file(q) or spec.match_file(q + "/") for q in cands):
                    continue
            except Exception:
                pass
            c["found_at_snapshot"] = rep_check(c, hl) != "missing"
            c["in_file_at_snapshot"] = c["removed_from_file_at"] is None
            c["path_removed_at"] = None
            if c["valid_when_written"] and not c["found_at_snapshot"]:
                lr = repo.git("--literal-pathspecs", "log", "-1", "--format=%ct", head, "--", p, check=False).split()
                c["path_removed_at"] = int(lr[0]) if lr else None
            c.update(repo=name, document=kind, file=path, snapshot_at=head_t, file_versions=len(vers))
            c["history_outcome"] = outcome(c)
            rows.append(c)
        docs.append({"document": kind, "file": path, "n_versions": len(vers), "n_claims": sum(1 for r in rows if r["file"] == path and r["document"] == kind)})
    return {"repo": name, "snapshot": head, "snapshot_at": head_t, "docs": docs, "claims": rows}
