"""Static truth checks of claims against one commit's tree.

verdict is one of  true | false | nc  (nc = not checkable). The rules are
conservative: a claim is only called false when the text clearly points at
this repository and the thing it names is not there. See GRAMMAR.md.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field

import pathspec

from . import manifests as mf
from .extract import Claim
from .gitrepo import Repo

GENERATED_DIRS = frozenset(
    """node_modules dist build target out .next .nuxt .output coverage __pycache__ .venv venv env .git bin obj tmp temp
    logs log .cache .turbo .pytest_cache .mypy_cache .ruff_cache htmlcov DerivedData .gradle .idea .vscode .svelte-kit
    .vercel .terraform storybook-static playwright-report test-results _build .dart_tool Pods generated gen
    __generated__ .tox site-packages .wrangler .astro .parcel-cache .nx .angular .expo .serverless cdk.out
    .build .swiftpm zig-out zig-cache .zig-cache artifacts release debug Release Debug .direnv .devenv result
    .worktrees worktrees .claude .cursor .codex .gemini .agents .agent .specify .serena _generated""".split()
)
_GENERATED_FILE = re.compile(r"(^\.env(\..+)?$|\.local\.(md|json|ya?ml|toml)$|\.log$|\.pid$|\.sqlite3?$|\.db$|^\.DS_Store$|\.tsbuildinfo$|^\.mcp\.json$)")
_PLACEHOLDER_SEG = re.compile(
    r"^(foo|bar|baz|qux|quux|example|sample|xxx+|xyz|abc|name|filename|file|dir|folder|path|to|module|component|feature|relative|label|"
    r"(your|my|some|the|new|a|an|specific)[-_].+|.+[-_](name|id|slug|xyz)|.+[-_]your[-_].+|(My|Your|Some|Example|Sample|New|Foo|Bar)[A-Z0-9]\w*|"
    r"YYYY.*|X{2,}.*|N{2,}|\d{4}-\d{2}-\d{2}.*)$"
)


TOOL_DIRS = frozenset([".github", ".cursor", ".claude", ".clinerules", ".windsurf", ".gemini", ".codex"])


@dataclass
class Verdict:
    verdict: str  # true | false | nc
    reason: str
    resolved: str | None = None  # the path that made it true (file, dir or manifest)
    watch: list[str] = field(default_factory=list)  # paths whose change can alter this verdict


# --------------------------------------------------------------------------- trees


class Listing:
    def __init__(self, rows: list[tuple[str, str, str, str]]):
        self.entries: dict[str, tuple[str, str, str]] = {}
        self.dirs: set[str] = set()
        self.by_base: dict[str, list[str]] = {}
        self.dir_by_base: dict[str, list[str]] = {}
        self.lower: dict[str, str] = {}
        self.gitlinks: set[str] = set()
        for mode, typ, oid, path in rows:
            self.entries[path] = (mode, typ, oid)
            if typ == "commit":
                self.gitlinks.add(path)
            self.by_base.setdefault(path.rsplit("/", 1)[-1], []).append(path)
            self.lower.setdefault(path.lower(), path)
            d = posixpath.dirname(path)
            while d and d not in self.dirs:
                self.dirs.add(d)
                self.dir_by_base.setdefault(d.rsplit("/", 1)[-1], []).append(d)
                self.lower.setdefault(d.lower(), d)
                d = posixpath.dirname(d)

    def kind(self, path: str) -> str | None:
        e = self.entries.get(path)
        if e:
            return "commit" if e[1] == "commit" else "blob"
        return "tree" if path in self.dirs else None

    def suffix(self, p: str) -> list[str]:
        base = p.rsplit("/", 1)[-1]
        tail = "/" + p
        return [x for x in self.by_base.get(base, []) + self.dir_by_base.get(base, []) if x.endswith(tail)]


class Tree:
    """One commit's tree. Exact lookups are cheap; the full listing is loaded on demand."""

    def __init__(self, repo: Repo, commit: str, eager: bool = False):
        self.repo, self.commit = repo, commit
        self._listing: Listing | None = None
        self._exact: dict[str, tuple[str, str, str] | None] = {}
        self._text: dict[str, str | None] = {}
        self.listing_loads = 0
        if eager:
            _ = self.listing

    @property
    def listing(self) -> Listing:
        if self._listing is None:
            self._listing = Listing(self.repo.ls_tree_all(self.commit))
            self.listing_loads += 1
        return self._listing

    def prime(self, paths: list[str]) -> None:
        if self._listing is not None:
            return
        need = [p for p in dict.fromkeys(paths) if p and p not in self._exact]
        if need:
            got = self.repo.ls_paths(self.commit, need)
            for p in need:
                self._exact[p] = got.get(p.rstrip("/"))

    def entry(self, path: str) -> tuple[str, str, str] | None:
        if self._listing is not None:
            e = self._listing.entries.get(path)
            if e:
                return e
            return ("040000", "tree", "") if path in self._listing.dirs else None
        if path not in self._exact:
            self.prime([path])
        return self._exact.get(path)

    def kind(self, path: str) -> str | None:
        if not path or path.startswith("/") or path.startswith(".."):
            return None
        e = self.entry(path)
        return None if e is None else e[1]

    def read_many(self, paths: list[str]) -> dict[str, str | None]:
        want = [p for p in dict.fromkeys(paths) if p not in self._text]
        self.prime(want)
        oids = {}
        for p in want:
            e = self.entry(p)
            if e and e[1] == "blob" and e[0] != "120000":
                oids[p] = e[2]
            else:
                self._text[p] = None
        if oids:
            blobs = self.repo.read_blobs(list(oids.values()))
            for p, oid in oids.items():
                b = blobs.get(oid)
                self._text[p] = b.decode("utf-8", errors="replace") if b is not None else None
        return {p: self._text.get(p) for p in paths}

    def read(self, path: str) -> str | None:
        return self.read_many([path])[path]


def load_gitignore(tree: Tree) -> pathspec.PathSpec | None:
    text = tree.read(".gitignore")
    if not text:
        return None
    try:
        return pathspec.PathSpec.from_lines("gitignore", text.splitlines())
    except Exception:
        return None


# --------------------------------------------------------------------------- helpers


def _join(base: str, p: str) -> str | None:
    j = posixpath.normpath(posixpath.join(base, p)) if base else posixpath.normpath(p)
    if j.startswith("..") or j.startswith("/") or j == ".":
        return None if j != "." else ""
    return j


def _dirs(claim: Claim, ifile: str) -> list[str] | None:
    """Directories a relative target may be relative to, most specific first. None = unknown."""
    cwd = claim.attrs.get("cwd", "")
    idir = posixpath.dirname(ifile)
    # tool-config directories hold notes about the directory that contains them, not about themselves
    segs = idir.split("/") if idir else []
    for k, seg in enumerate(segs):
        if seg in TOOL_DIRS:
            idir = "/".join(segs[:k])
            break
    if cwd is None:
        return None
    out = []
    bases = [cwd, _join(idir, cwd)] if cwd else ["", idir]
    if not cwd and claim.subtype in ("link", "import"):  # v0.3: a Markdown link is relative to the file itself
        bases.insert(0, posixpath.dirname(ifile))
    for b in bases:
        if b is not None and b not in out:
            out.append(b)
    return out


def _is_generated(path: str) -> bool:
    segs = path.split("/")
    return any(s in GENERATED_DIRS for s in segs[:-1]) or segs[-1] in GENERATED_DIRS or bool(_GENERATED_FILE.search(segs[-1]))


def _is_placeholder(target: str) -> bool:
    if any(c in target for c in "[]{}()"):
        return True
    segs = target.split("/")
    if "path/to" in target:
        return True
    for s in segs:
        stem = s.split(".")[0] if not s.startswith(".") else s
        if _PLACEHOLDER_SEG.match(s) or (stem and _PLACEHOLDER_SEG.match(stem) and stem not in ("file", "path", "module", "component", "feature", "name", "dir", "to", "example", "sample", "relative", "label")):
            return True
    return False


# --------------------------------------------------------------------------- path-like claims


def check_path(claim: Claim, tree: Tree, ifile: str, gitignore=None, fuzzy: bool = True, anchored: bool = False, hint: str | None = None) -> Verdict:
    a = claim.attrs
    if a.get("pre_nc"):
        if a["pre_nc"] == "absolute" and fuzzy:  # v0.3: "/console/" often means "console/ at the repository root"
            t = claim.target.strip("/")
            if t and ".." not in t.split("/") and tree.kind(t):
                return Verdict("true", "root_slash", t, [t])
        return Verdict("nc", a["pre_nc"])
    target = claim.target
    dirs = _dirs(claim, ifile)
    is_tree = claim.subtype == "tree"
    bare = claim.subtype == "bare" or a.get("bare") or ("/" not in target and claim.ctype != "cmd_go" and not a.get("explicit") and claim.subtype not in ("link", "import", "explicit", "tree"))
    if a.get("root_only"):
        cands = [target]
    else:
        cands = []
        bases = dirs if dirs is not None else ["", posixpath.dirname(ifile)]
        for b in bases:
            j = _join(b, target)
            if j and j not in cands:
                cands.append(j)
        if is_tree and a.get("tree_root"):  # grammar 1.0: the line above a drawn tree may be a real folder or just the project's name
            for b in bases:
                j = _join(b, a["tree_root"] + "/" + target)
                if j and j not in cands:
                    cands.append(j)
        if a.get("cwd") and target not in cands and not target.startswith(".."):
            cands.append(target)
    watch = list(cands) + ([hint] if hint else [])
    tree.prime(watch)
    if hint and tree.kind(hint):
        return Verdict("true", "hint", hint, watch)
    for c in cands:
        if tree.kind(c):
            return Verdict("true", "exact", c, watch)
    if not cands:
        return Verdict("nc", "outside_repo", None, watch)

    if fuzzy:
        L = tree.listing
        for c in cands:
            if any(c == g or c.startswith(g + "/") for g in L.gitlinks):
                return Verdict("nc", "submodule", None, watch)
        if not target.startswith("..") and not a.get("root_only"):
            if bare:
                hits = L.by_base.get(target, []) + L.dir_by_base.get(target, [])
                if hits:
                    return Verdict("true", "basename", min(hits, key=len), watch + [min(hits, key=len)])
            elif "/" in target or not is_tree:  # a single name in a tree is a root entry: it is not matched anywhere else in the repository
                hits = L.suffix(target)
                if hits:
                    return Verdict("true", "suffix", min(hits, key=len), watch + [min(hits, key=len)])
        for c in cands:
            if c.lower() in L.lower:
                return Verdict("true", "case", L.lower[c.lower()], watch + [L.lower[c.lower()]])

    # ---- missing: decide between "false" and "not checkable"
    if callable(gitignore):
        gitignore = gitignore()
    if gitignore is not None:
        for c in cands:
            try:
                if gitignore.match_file(c) or gitignore.match_file(c + "/"):
                    return Verdict("nc", "ignored", None, watch)
            except Exception:
                pass
    if any(_is_generated(c) for c in cands):
        return Verdict("nc", "generated", None, watch)
    if anchored:
        return Verdict("false", "missing", None, watch)
    if bare:
        return Verdict("nc", "bare_missing", None, watch)
    if _is_placeholder(target):
        return Verdict("nc", "placeholder", None, watch)
    if a.get("hedged"):
        return Verdict("nc", "hedged", None, watch)
    if dirs is None:
        return Verdict("nc", "cwd_unknown", None, watch)
    if is_tree:
        # grammar 1.0: a drawn tree is about this repository when at least half of its first-level entries exist here.
        # Otherwise it is a template or a picture of another project, and its missing entries say nothing.
        top = a.get("tree_top") or []
        probes = {t: [j for b in (dirs + [posixpath.join(d, a["tree_root"]) for d in dirs] if a.get("tree_root") else dirs) if (j := _join(b, t))] for t in top}
        tree.prime([j for js in probes.values() for j in js])
        present = sum(1 for js in probes.values() if any(tree.kind(j) for j in js))
        if not top or present * 2 < len(top):
            return Verdict("nc", "tree_unanchored", None, watch)
        return Verdict("false", "missing", None, watch)
    strong = (claim.subtype in ("link", "import", "explicit") or a.get("explicit")) and not a.get("root_only")
    if not strong:  # v0.3: a link that starts with "/" is often a route of a documentation site
        firsts = [c.split("/")[0] for c in cands]
        tree.prime(firsts)
        if not any(tree.kind(f) for f in firsts):
            return Verdict("nc", "unanchored", None, watch)
    return Verdict("false", "missing", None, watch)


# --------------------------------------------------------------------------- manifest claims


def _manifest_paths(tree: Tree, names: tuple[str, ...], extra_suffix: tuple[str, ...] = (), cap: int = 300) -> tuple[list[str], bool]:
    L = tree.listing
    out = []
    for n in names:
        out += L.by_base.get(n, [])
    if extra_suffix:
        out += [p for p in L.entries if p.endswith(extra_suffix)]
    out = [p for p in dict.fromkeys(out) if not any(s in ("node_modules", "vendor", "third_party", "testdata", "fixtures") for s in p.split("/")[:-1])]
    out.sort(key=lambda p: (p.count("/"), p))
    return out[:cap], len(out) > cap


def _load_make(tree: Tree, path: str, depth: int = 0, seen: set | None = None) -> tuple[mf.MakeInfo | None, list[str]]:
    """Parse a Makefile and the includes that can be resolved statically. Returns (info, files read)."""
    seen = seen if seen is not None else set()
    if path in seen or depth > 3:
        return None, []
    seen.add(path)
    text = tree.read(path)
    if text is None:
        return None, []
    info = mf.parse_makefile(text)
    files = [path]
    base = posixpath.dirname(path)
    for inc in info.includes:
        j = _join(base, inc)
        if j is None:
            info.dynamic = True
            continue
        if any(c in inc for c in "*?["):
            L = tree.listing
            import fnmatch

            matches = [p for p in L.entries if fnmatch.fnmatchcase(p, j)][:50]
        else:
            matches = [j] if tree.kind(j) == "blob" else []
            if not matches:
                info.dynamic = True  # include not in the tree (generated or optional)
        for m in matches:
            sub, sf = _load_make(tree, m, depth + 1, seen)
            if sub:
                info.targets |= sub.targets
                info.patterns += sub.patterns
                info.dynamic |= sub.dynamic
                files += sf
    return info, files


def check_make(claim: Claim, tree: Tree, ifile: str, fuzzy: bool = True, anchored: bool = False, hint: str | None = None) -> Verdict:
    dirs = _dirs(claim, ifile)
    target = claim.target
    fa = claim.attrs.get("file_arg")
    base_dirs = dirs if dirs is not None else ["", posixpath.dirname(ifile)]
    cands = []
    for d in base_dirs:
        for n in ([fa] if fa else mf.MAKEFILE_NAMES):
            j = _join(d, n)
            if j and j not in cands:
                cands.append(j)
    if hint and hint not in cands:
        cands.insert(0, hint)
    tree.prime(cands)
    watch = list(cands)
    existing = [c for c in cands if tree.kind(c) == "blob"]
    dynamic = False
    for f in existing:
        info, files = _load_make(tree, f)
        watch += [x for x in files if x not in watch]
        if info is None:
            dynamic = True
            continue
        if info.has(target):
            return Verdict("true", "exact", f, watch)
        dynamic |= info.dynamic
    if not fuzzy:
        return Verdict("false" if existing and not dynamic else "nc", "target_missing" if existing else "no_exact", None, watch)
    others, capped = _manifest_paths(tree, mf.MAKEFILE_NAMES, (".mk",), cap=100)
    others_dynamic = False
    for f in others:
        if f in existing:
            continue
        info, _ = _load_make(tree, f)
        if info and info.has(target):
            return Verdict("true", "other_makefile", f, watch + [f])
        others_dynamic |= info is None or info.dynamic
    L = tree.listing
    if any(L.kind(g) for g in mf.MAKE_GENERATORS):
        return Verdict("nc", "generated_makefile", None, watch)
    if not existing and not others:
        return Verdict("false", "manifest_gone", None, watch) if anchored else Verdict("nc", "no_manifest", None, watch)
    if dynamic or capped:
        return Verdict("nc", "dynamic", None, watch)
    if dirs is None and not anchored:
        return Verdict("nc", "cwd_unknown", None, watch)
    if claim.attrs.get("hedged") and not anchored:
        return Verdict("nc", "hedged", None, watch)
    if others_dynamic and not anchored and not claim.attrs.get("cwd"):
        # v0.3: another Makefile of the repository builds its targets dynamically and no directory was named
        return Verdict("nc", "dynamic_elsewhere", None, watch)
    return Verdict("false", "target_missing", None, watch)


def check_pkg_script(claim: Claim, tree: Tree, ifile: str, fuzzy: bool = True, anchored: bool = False, hint: str | None = None) -> Verdict:
    a = claim.attrs
    script, filt = claim.target, a.get("filter")
    strict = claim.subtype == "strict" or anchored
    dirs = _dirs(claim, ifile)
    base_dirs = dirs if dirs is not None else ["", posixpath.dirname(ifile)]
    cands = [j for d in base_dirs if (j := _join(d, "package.json"))]
    if hint and hint not in cands:
        cands.insert(0, hint)
    cands = list(dict.fromkeys(cands))
    watch = list(cands)

    def parsed(paths: list[str]) -> dict[str, dict | None]:
        texts = tree.read_many(paths)
        return {p: (mf.parse_package_json(t) if t is not None else None) for p, t in texts.items()}

    if filt:
        if any(c in filt for c in "*{}!^[") or filt.startswith("...") or filt.endswith("..."):
            return Verdict("nc", "filter_pattern", None, watch)
        fdir = (filt[2:] if filt.startswith("./") else filt).rstrip("/")
        if hint:
            hp = parsed([hint]).get(hint)
            if hp and (hp["name"] == filt or posixpath.dirname(hint) == fdir) and script in hp["scripts"]:
                return Verdict("true", "hint", hint, [hint])
        if not fuzzy:
            return Verdict("nc", "no_exact", None, watch)
        allp, capped = _manifest_paths(tree, ("package.json",))
        pk = parsed(allp)
        match = [p for p, d in pk.items() if d and (d["name"] == filt or posixpath.dirname(p) == fdir)]
        if not match:
            if anchored:
                return Verdict("false", "package_gone", None, watch)
            return Verdict("nc", "filter_unresolved", None, watch)
        for p in match:
            if script in pk[p]["scripts"]:
                return Verdict("true", "filter", p, watch + [p])
        return Verdict("false", "script_missing", None, watch + match) if strict else Verdict("nc", "lenient_missing", None, watch + match)

    tree.prime(cands)
    existing = [c for c in cands if tree.kind(c) == "blob"]
    pk = parsed(existing)
    for p in existing:
        if pk[p] and script in pk[p]["scripts"]:
            return Verdict("true", "exact", p, watch)
    unparseable = any(pk[p] is None for p in existing)
    if not fuzzy:
        return Verdict("false" if existing and not unparseable else "nc", "script_missing" if existing else "no_exact", None, watch)
    allp, capped = _manifest_paths(tree, ("package.json",))
    pk_all = parsed(allp)
    for p in allp:
        if pk_all[p] and script in pk_all[p]["scripts"]:
            return Verdict("true", "other_package", p, watch + [p])
    if not allp:
        return Verdict("false", "manifest_gone", None, watch) if anchored else Verdict("nc", "no_manifest", None, watch)
    if unparseable or capped or any(v is None for v in pk_all.values()):
        return Verdict("nc", "unparseable", None, watch)
    if anchored:
        return Verdict("false", "script_missing", None, watch)
    if a.get("recursive") or a.get("if_present"):
        return Verdict("nc", "recursive_or_optional", None, watch)
    if not strict:
        return Verdict("nc", "lenient_missing", None, watch)
    if dirs is None:
        return Verdict("nc", "cwd_unknown", None, watch)
    if a.get("hedged"):
        return Verdict("nc", "hedged", None, watch)
    return Verdict("false", "script_missing", None, watch)


def _load_just(tree: Tree, path: str, depth: int = 0) -> tuple[mf.JustInfo | None, list[str]]:
    text = tree.read(path)
    if text is None or depth > 3:
        return None, []
    info = mf.parse_justfile(text)
    files = [path]
    for imp in info.imports:
        j = _join(posixpath.dirname(path), imp)
        sub, sf = _load_just(tree, j, depth + 1) if j else (None, [])
        if sub:
            info.recipes |= sub.recipes
            info.dynamic |= sub.dynamic
            files += sf
        else:
            info.dynamic = True
    return info, files


def _check_simple_manifest(claim, tree, ifile, names, loader, has, fuzzy, anchored, hint) -> Verdict:
    dirs = _dirs(claim, ifile)
    base_dirs = dirs if dirs is not None else ["", posixpath.dirname(ifile)]
    fa = claim.attrs.get("file_arg")
    cands = [j for d in base_dirs for n in ([fa] if fa else names) if (j := _join(d, n))]
    if hint and hint not in cands:
        cands.insert(0, hint)
    cands = list(dict.fromkeys(cands))
    tree.prime(cands)
    watch = list(cands)
    existing = [c for c in cands if tree.kind(c) == "blob"]
    dynamic = False
    for f in existing:
        info, files = loader(tree, f)
        watch += [x for x in files if x not in watch]
        if info is None:
            dynamic = True
            continue
        r = has(info, claim.target)
        if r is True:
            return Verdict("true", "exact", f, watch)
        if r is None or getattr(info, "dynamic", False):
            dynamic = True
    if not fuzzy:
        return Verdict("false" if existing and not dynamic else "nc", "target_missing" if existing else "no_exact", None, watch)
    others, capped = _manifest_paths(tree, names, cap=60)
    for f in others:
        if f in existing:
            continue
        info, _ = loader(tree, f)
        if info is not None and has(info, claim.target) is True:
            return Verdict("true", "other_manifest", f, watch + [f])
    if not existing and not others:
        return Verdict("false", "manifest_gone", None, watch) if anchored else Verdict("nc", "no_manifest", None, watch)
    if dynamic or capped:
        return Verdict("nc", "dynamic", None, watch)
    if dirs is None and not anchored:
        return Verdict("nc", "cwd_unknown", None, watch)
    if claim.attrs.get("hedged") and not anchored:
        return Verdict("nc", "hedged", None, watch)
    return Verdict("false", "target_missing", None, watch)


def check_just(claim, tree, ifile, fuzzy=True, anchored=False, hint=None) -> Verdict:
    if "::" in claim.target:
        return Verdict("nc", "module_recipe")
    return _check_simple_manifest(claim, tree, ifile, mf.JUSTFILE_NAMES, _load_just, lambda info, t: t in info.recipes, fuzzy, anchored, hint)


def _load_task(tree: Tree, path: str, depth: int = 0) -> tuple[mf.TaskInfo | None, list[str]]:
    text = tree.read(path)
    if text is None or depth > 3:
        return None, []
    info = mf.parse_taskfile(text)
    if not info.ok:
        return None, [path]
    files = [path]
    info.dynamic = False  # type: ignore[attr-defined]
    for ns, p in info.includes.items():
        if p is None:
            info.dynamic = True  # type: ignore[attr-defined]
            continue
        j = _join(posixpath.dirname(path), p)
        if j and tree.kind(j) == "tree":
            j = next((x for n in mf.TASKFILE_NAMES if (x := posixpath.join(j, n)) and tree.kind(x) == "blob"), None)
        sub, sf = _load_task(tree, j, depth + 1) if j else (None, [])
        if sub:
            info.tasks |= {f"{ns}:{t}" for t in sub.tasks}
            info.dynamic |= getattr(sub, "dynamic", False)  # type: ignore[attr-defined]
            files += sf
        else:
            info.dynamic = True  # type: ignore[attr-defined]
    return info, files


def check_task(claim, tree, ifile, fuzzy=True, anchored=False, hint=None) -> Verdict:
    return _check_simple_manifest(claim, tree, ifile, mf.TASKFILE_NAMES, _load_task, lambda info, t: t in info.tasks, fuzzy, anchored, hint)


def check_cargo_alias(claim, tree: Tree, ifile, fuzzy=True, anchored=False, hint=None) -> Verdict:
    dirs = _dirs(claim, ifile) or [""]
    cands = []
    for d in dirs + [""]:
        cur = d
        while True:
            for n in (".cargo/config.toml", ".cargo/config"):
                j = _join(cur, n)
                if j and j not in cands:
                    cands.append(j)
            if not cur:
                break
            cur = posixpath.dirname(cur)
    if hint and hint not in cands:
        cands.insert(0, hint)
    tree.prime(cands)
    watch = list(cands)
    texts = tree.read_many([c for c in cands if tree.kind(c) == "blob"])
    for p, t in texts.items():
        al = mf.parse_cargo_aliases(t) if t else None
        if al and claim.target in al:
            return Verdict("true", "exact", p, watch)
    if not fuzzy:
        return Verdict("false" if anchored else "nc", "alias_missing", None, watch)
    L = tree.listing
    others = [p for p in L.entries if p.endswith((".cargo/config.toml", ".cargo/config")) and p not in cands][:30]
    for p, t in tree.read_many(others).items():
        al = mf.parse_cargo_aliases(t) if t else None
        if al and claim.target in al:
            return Verdict("true", "other_manifest", p, watch + [p])
    if anchored:
        return Verdict("false", "alias_missing", None, watch)
    if not L.by_base.get("Cargo.toml"):
        return Verdict("nc", "no_manifest", None, watch)
    if claim.target == "xtask" and not claim.attrs.get("hedged"):
        return Verdict("false", "alias_missing", None, watch)
    return Verdict("nc", "external_subcommand", None, watch)


def check_cargo_pkg(claim, tree: Tree, ifile, fuzzy=True, anchored=False, hint=None) -> Verdict:
    if hint:
        t = tree.read(hint)
        d = mf.parse_cargo_package(t) if t else None
        if d and d["name"] == claim.target:
            return Verdict("true", "hint", hint, [hint])
    if not fuzzy:
        return Verdict("nc", "no_exact", None, [hint] if hint else [])
    allp, capped = _manifest_paths(tree, ("Cargo.toml",), cap=400)
    if not allp:
        return Verdict("false", "manifest_gone") if anchored else Verdict("nc", "no_manifest")
    bad = False
    for p, t in tree.read_many(allp).items():
        d = mf.parse_cargo_package(t) if t else None
        if d is None:
            bad = True
        elif d["name"] == claim.target:
            return Verdict("true", "exact", p, [p])
    if (bad or capped) and not anchored:
        return Verdict("nc", "unparseable")
    if claim.attrs.get("hedged") and not anchored:
        return Verdict("nc", "hedged")
    return Verdict("false", "package_missing", None, [])


# --------------------------------------------------------------------------- python modules, composer, deno


def check_pymodule(claim: Claim, tree: Tree, ifile: str, fuzzy: bool = True, anchored: bool = False, hint: str | None = None) -> Verdict:
    """`python -m a.b.c` names a module of this repository when a/b/c.py or a/b/c/ exists."""
    rel = claim.target.replace(".", "/")
    dirs = _dirs(claim, ifile) or ["", posixpath.dirname(ifile)]
    bases = list(dict.fromkeys(dirs + [_join(d, "src") or "src" for d in dirs]))
    cands = []
    for b in bases:
        for tail in (rel + ".py", rel + "/__main__.py", rel + "/__init__.py"):
            j = _join(b, tail)
            if j and j not in cands:
                cands.append(j)
    watch = cands + ([hint] if hint else [])
    tree.prime(watch)
    if hint and tree.kind(hint):
        return Verdict("true", "hint", hint, watch)
    for c in cands:
        if tree.kind(c):
            return Verdict("true", "exact", c, watch)
    if fuzzy:
        L = tree.listing
        hits = L.suffix(rel + ".py") + L.suffix(rel + "/__main__.py") + L.suffix(rel + "/__init__.py")
        if hits:
            h = min(hits, key=len)
            return Verdict("true", "suffix", h, watch + [h])
    if anchored:
        return Verdict("false", "missing", None, watch)
    if not fuzzy:
        return Verdict("nc", "no_exact", None, watch)
    top = claim.target.split(".")[0]
    L = tree.listing
    if "." in claim.target and (L.dir_by_base.get(top) and any(p.endswith(".py") for d in L.dir_by_base[top] for p in L.entries if p.startswith(d + "/"))):
        if claim.attrs.get("hedged"):
            return Verdict("nc", "hedged", None, watch)
        return Verdict("false", "missing", None, watch)
    return Verdict("nc", "external_module", None, watch)


def _strip_jsonc(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"(^|[\s,{\[])//[^\n]*", r"\1", text)
    return re.sub(r",(\s*[}\]])", r"\1", text)


def _json_keys(text: str | None, field: str, jsonc: bool = False) -> set[str] | None:
    if text is None:
        return None
    import json

    try:
        d = json.loads(_strip_jsonc(text) if jsonc else text)
    except (json.JSONDecodeError, RecursionError):
        return None
    v = d.get(field) if isinstance(d, dict) else None
    return set(v) if isinstance(v, dict) else set()


def _check_json_script(claim, tree, ifile, names, field, strict, fuzzy, anchored, hint, jsonc=False) -> Verdict:
    dirs = _dirs(claim, ifile)
    base_dirs = dirs if dirs is not None else ["", posixpath.dirname(ifile)]
    cands = [j for d in base_dirs for n in names if (j := _join(d, n))]
    if hint and hint not in cands:
        cands.insert(0, hint)
    cands = list(dict.fromkeys(cands))
    tree.prime(cands)
    watch = list(cands)
    existing = [c for c in cands if tree.kind(c) == "blob"]
    bad = False
    for f, t in tree.read_many(existing).items():
        keys = _json_keys(t, field, jsonc)
        if keys is None:
            bad = True
        elif claim.target in keys:
            return Verdict("true", "exact", f, watch)
    if not fuzzy:
        return Verdict("false" if existing and not bad else "nc", "script_missing" if existing else "no_exact", None, watch)
    others, capped = _manifest_paths(tree, names, cap=60)
    for f, t in tree.read_many([o for o in others if o not in existing]).items():
        keys = _json_keys(t, field, jsonc)
        if keys is None:
            bad = True
        elif claim.target in keys:
            return Verdict("true", "other_manifest", f, watch + [f])
    if not existing and not others:
        return Verdict("false", "manifest_gone", None, watch) if anchored else Verdict("nc", "no_manifest", None, watch)
    if bad or capped:
        return Verdict("nc", "unparseable", None, watch)
    if anchored:
        return Verdict("false", "script_missing", None, watch)
    if not strict:
        return Verdict("nc", "lenient_missing", None, watch)
    if dirs is None:
        return Verdict("nc", "cwd_unknown", None, watch)
    if claim.attrs.get("hedged"):
        return Verdict("nc", "hedged", None, watch)
    return Verdict("false", "script_missing", None, watch)


# --------------------------------------------------------------------------- versions (grammar 1.0; rule in versions.py and GRAMMAR.md section 4)


def _toml(text: str | None) -> dict:
    import tomllib

    try:
        return tomllib.loads(text) if text else {}
    except Exception:
        return {}


def _json(text: str | None) -> dict:
    import json

    try:
        d = json.loads(text) if text else {}
    except Exception:
        d = {}
    return d if isinstance(d, dict) else {}


def _norm_dep(name: str) -> str:
    return name.lower().replace("_", "-").replace(" ", "-")


TOOLCHAINS = frozenset("node pm python php go rust ruby java terraform dotnet swift dart flutter".split())
SERVICES = frozenset("mysql mariadb postgres postgresql redis valkey mongodb mongo sqlite nginx apache wordpress docker elasticsearch opensearch kafka rabbitmq memcached".split())


def _version_constraints(claim: Claim, tree: Tree, dirs: list[str], fuzzy: bool, hint: str | None = None) -> tuple[list[tuple[str, str, str, bool]], list[str]]:
    """[(manifest file, constraint text, style)] that speak about the claimed tool, and every manifest looked at.

    Which manifests: first the ones in the note's own directory and the repository root; with `fuzzy`, also every
    manifest of that kind elsewhere in the tree (packages of a monorepo), up to a cap. style is how a bare version in
    that manifest is read (see versions.allowed). hint: the manifest that confirmed the claim before; it is always looked at,
    also when it lies elsewhere and `fuzzy` is off or the cap is reached.
    """
    kind, tool = claim.subtype, claim.attrs["tool"]
    weak: set[int] = set()  # positions in `out` that rest on the last part of a dependency's name only
    out: list[tuple[str, str, str]] = []
    files: list[str] = []

    def at(names: tuple[str, ...], everywhere: bool = True, cap: int = 60, suffix: tuple[str, ...] = ()) -> list[str]:
        c = [j for d in dirs for n in names if (j := _join(d, n))]
        if fuzzy and everywhere:
            c += _manifest_paths(tree, names, extra_suffix=suffix, cap=cap)[0]
        if hint and everywhere and hint.rsplit("/", 1)[-1] in names:
            c.append(hint)
        c = list(dict.fromkeys(c))
        tree.prime(c)
        c = [x for x in c if tree.kind(x) == "blob"]
        files.extend(c)
        return c

    def texts(names: tuple[str, ...], everywhere: bool = True, cap: int = 60, suffix: tuple[str, ...] = ()) -> dict[str, str | None]:
        return tree.read_many(at(names, everywhere, cap, suffix))

    def first_line(names: tuple[str, ...], style: str = "pin") -> None:
        for p, t in texts(names, everywhere=False).items():
            if t and t.strip():
                out.append((p, t.strip().splitlines()[0].strip().removeprefix("ruby-").removeprefix("v"), style))

    def tool_versions(*names: str) -> None:
        for p, t in texts((".tool-versions",), everywhere=False).items():
            for line in (t or "").splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[0] in names:
                    out.append((p, re.sub(r"^[a-z]+-", "", parts[1]), "pin"))
        for p, t in texts(("mise.toml", ".mise.toml"), everywhere=False).items():
            tools = _toml(t).get("tools", {})
            for n in names:
                v = tools.get(n) if isinstance(tools, dict) else None
                if isinstance(v, str):
                    out.append((p, v, "pin"))

    def npm_deps(key: str, engines: str | None = None, pm: str | None = None) -> None:
        for p, t in texts(("package.json",), cap=300).items():
            d = _json(t)
            if engines:
                e = d.get("engines")
                if isinstance(e, dict) and isinstance(e.get(engines), str):
                    out.append((p, e[engines], "npm"))
                vo = d.get("volta")
                if isinstance(vo, dict) and isinstance(vo.get(engines), str):
                    out.append((p, vo[engines], "pin"))
            if pm:
                v = d.get("packageManager")
                if isinstance(v, str) and v.startswith(pm + "@"):
                    out.append((p, v.split("@", 1)[1].split("+")[0], "pin"))
                de = d.get("devEngines") if isinstance(d.get("devEngines"), dict) else {}
                for o in (v, *(de.get("packageManager") if isinstance(de.get("packageManager"), list) else [de.get("packageManager")])):  # grammar 1.1: object form
                    if isinstance(o, dict) and o.get("name") == pm and isinstance(o.get("version"), str):
                        out.append((p, o["version"], "npm"))
            if key:
                for sec in ("dependencies", "devDependencies"):
                    v = d.get(sec, {}).get(key) if isinstance(d.get(sec), dict) else None
                    if isinstance(v, str):
                        out.append((p, v, "npm"))

    def composer(key: str) -> None:
        for p, t in texts(("composer.json",)).items():
            d = _json(t)
            for sec in ("require", "require-dev"):
                deps = d.get(sec) if isinstance(d.get(sec), dict) else {}
                for k, v in deps.items():
                    if isinstance(v, str) and k.lower() == key:
                        out.append((p, v, "pess"))
                    elif isinstance(v, str) and "/" not in key and k.lower().split("/")[-1] == key:
                        weak.add(len(out))
                        out.append((p, v, "pess"))

    def pypi(key: str) -> None:
        for p, t in texts(("pyproject.toml",)).items():
            d = _toml(t)
            proj = d.get("project", {}) if isinstance(d.get("project"), dict) else {}
            tl = d.get("tool", {}) if isinstance(d.get("tool"), dict) else {}
            poetry = tl.get("poetry", {}) if isinstance(tl.get("poetry"), dict) else {}
            if key == "python":
                if isinstance(proj.get("requires-python"), str):
                    out.append((p, proj["requires-python"], "pess"))
                pv = poetry.get("dependencies", {}).get("python") if isinstance(poetry.get("dependencies"), dict) else None
                if isinstance(pv, str):
                    out.append((p, pv, "pess"))
                continue
            specs = list(proj.get("dependencies", []) if isinstance(proj.get("dependencies"), list) else [])
            for grp in (proj.get("optional-dependencies") or {}).values() if isinstance(proj.get("optional-dependencies"), dict) else []:
                specs += grp if isinstance(grp, list) else []
            for grp in (d.get("dependency-groups") or {}).values() if isinstance(d.get("dependency-groups"), dict) else []:
                specs += [x for x in grp if isinstance(x, str)] if isinstance(grp, list) else []
            for sp in specs:
                m = re.match(r"^\s*([A-Za-z0-9_.\-]+)\s*(?:\[[^\]]*\])?\s*([^;]*)", sp) if isinstance(sp, str) else None
                if m and _norm_dep(m.group(1)) == key and m.group(2).strip():
                    out.append((p, m.group(2).strip(), "pess"))
            for sec in ("dependencies", "dev-dependencies"):
                pdeps = poetry.get(sec, {}) if isinstance(poetry.get(sec), dict) else {}
                for k, v in pdeps.items():
                    if _norm_dep(k) == key and isinstance(v, str):
                        out.append((p, v, "pess"))
        if key != "python":
            reqs = [p for p in (tree.listing.entries if fuzzy else [hint] if hint else []) if re.search(r"(^|/)requirements[\w.\-]*\.txt$", p)][:20]
            files.extend(reqs)
            for p, t in tree.read_many(reqs).items():
                for line in (t or "").splitlines():
                    m = re.match(r"^\s*([A-Za-z0-9_.\-]+)\s*(?:\[[^\]]*\])?\s*((?:[<>=~!]=?|===)[^;#]*)", line)
                    if m and _norm_dep(m.group(1)) == key:
                        out.append((p, m.group(2).strip(), "pess"))

    def cargo(key: str) -> None:
        for p, t in texts(("Cargo.toml",)).items():
            d = _toml(t)
            tables = [d.get(k) for k in ("dependencies", "dev-dependencies", "build-dependencies")]
            ws = d.get("workspace") if isinstance(d.get("workspace"), dict) else {}
            tables.append(ws.get("dependencies"))
            for tb in tables:
                v = tb.get(key) if isinstance(tb, dict) else None
                if isinstance(v, dict):
                    v = v.get("version")
                if isinstance(v, str):
                    out.append((p, v, "cargo"))

    def gem(key: str) -> None:
        for p, t in texts(("Gemfile",)).items():
            for m in re.finditer(r"^\s*gem\s+[\"']" + re.escape(key) + r"[\"']\s*,\s*[\"']([^\"']+)[\"']", t or "", re.M):
                out.append((p, m.group(1), "pess"))

    def gomod(key: str) -> None:
        for p, t in texts(("go.mod",)).items():
            for m in re.finditer(r"^\s*(?:require\s+)?([\w.\-/]+)\s+v(\d+\.\d+\.\d+)\S*", t or "", re.M):
                segs = [x for x in m.group(1).split("/") if not re.fullmatch(r"v\d+", x)]
                if segs and segs[-1].lower() == key:
                    weak.add(len(out))
                    out.append((p, m.group(2), "pin"))

    if kind == "node":
        first_line((".nvmrc", ".node-version"))
        tool_versions("nodejs", "node")
        npm_deps("", engines="node")
    elif kind == "pm":
        npm_deps("", engines=tool, pm=tool)
    elif kind == "npm":
        npm_deps(tool)
    elif kind == "php":
        composer("php")
    elif kind == "composer":
        composer(tool)
    elif kind == "go":
        for p, t in texts(("go.mod",)).items():
            m = re.search(r"^go\s+(\d+\.\d+(?:\.\d+)?)\s*$", t or "", re.M)
            if m:
                out.append((p, m.group(1), "min"))
        tool_versions("golang", "go")
    elif kind == "python":
        first_line((".python-version",))
        tool_versions("python")
        pypi("python")
    elif kind == "pypi":
        pypi(tool)
    elif kind == "gem":
        gem(tool)
    elif kind == "rust":
        for p, t in texts(("rust-toolchain.toml",), everywhere=False).items():
            ch = _toml(t).get("toolchain", {})
            if isinstance(ch, dict) and isinstance(ch.get("channel"), str):
                out.append((p, ch["channel"], "pin"))
        first_line(("rust-toolchain",))
        for p, t in texts(("Cargo.toml",)).items():
            d = _toml(t)
            for tb in (d.get("package"), (d.get("workspace") or {}).get("package") if isinstance(d.get("workspace"), dict) else None):
                if isinstance(tb, dict) and isinstance(tb.get("rust-version"), str):
                    out.append((p, tb["rust-version"], "min"))
    elif kind == "ruby":
        first_line((".ruby-version",))
        tool_versions("ruby")
        for p, t in texts(("Gemfile",), everywhere=False).items():
            m = re.search(r"^\s*ruby\s+[\"']([^\"']+)[\"']", t or "", re.M)
            if m:
                out.append((p, m.group(1), "pess"))
    elif kind == "java":
        first_line((".java-version",))
        tool_versions("java")
        poms = {p: t for p, t in texts(("pom.xml",)).items() if t}
        for p, v in mf.maven_java(poms):
            out.append((p, v, "target"))
        for p, t in texts(("build.gradle", "build.gradle.kts")).items():
            for v, style in mf.gradle_java(t or ""):
                out.append((p, v, style))
    elif kind == "terraform":
        first_line((".terraform-version",))
        tool_versions("terraform")
        tf = [p for p in (tree.listing.entries if fuzzy else [hint] if hint else []) if p.endswith(".tf") and p.rsplit("/", 1)[-1] in ("versions.tf", "main.tf", "terraform.tf", "providers.tf")][:20]
        files.extend(tf)
        for p, t in tree.read_many(tf).items():
            for m in re.finditer(r"required_version\s*=\s*\"([^\"]+)\"", t or ""):
                out.append((p, m.group(1), "pess"))
    elif kind == "dotnet":
        for p, t in texts(("global.json",), everywhere=False).items():
            sdk = _json(t).get("sdk")
            if isinstance(sdk, dict) and isinstance(sdk.get("version"), str):
                out.append((p, sdk["version"], "pin"))
        proj = [p for p in (tree.listing.entries if fuzzy else [hint] if hint else []) if p.endswith((".csproj", ".fsproj", "Directory.Build.props"))][:30]
        files.extend(proj)
        for p, t in tree.read_many(proj).items():
            for m in re.finditer(r"<TargetFrameworks?>\s*([^<]+)<", t or ""):
                for fw in m.group(1).split(";"):
                    fm = re.fullmatch(r"net(\d+)\.(\d+)(?:-[\w.]+)?", fw.strip())
                    if fm:
                        out.append((p, f"{fm.group(1)}.{fm.group(2)}", "target"))
    elif kind == "swift":
        for p, t in texts(("Package.swift",)).items():
            m = re.search(r"swift-tools-version:\s*(\d+(?:\.\d+){0,2})", t or "")
            if m:
                out.append((p, m.group(1), "min"))
        first_line((".swift-version",))
    elif kind in ("dart", "flutter"):
        for p, t in texts(("pubspec.yaml",)).items():
            m = re.search(r"^environment:\s*\n((?:[ \t]+.*\n?)+)", t or "", re.M)
            if m:
                em = re.search(r"^[ \t]+" + ("sdk" if kind == "dart" else "flutter") + r":\s*[\"']?([^\"'\n#]+)", m.group(1), re.M)
                if em:
                    out.append((p, em.group(1).strip(), "pess"))
        if kind == "flutter":
            tool_versions("flutter")
            for p, t in texts((".fvmrc",), everywhere=False).items():
                v = _json(t).get("flutter")
                if isinstance(v, str):
                    out.append((p, v, "pin"))
    elif kind == "dep" and _norm_dep(tool) in SERVICES and not claim.attrs.get("pkg"):
        pass  # grammar 1.1: "MySQL 8.0" is a server; a client library of the same name says nothing about it
    elif kind == "dep":  # a dependency named in prose: whichever manifest declares a dependency of that name
        key = _norm_dep(tool)
        for p, t in texts(("package.json",), cap=300).items():
            d = _json(t)
            for sec in ("dependencies", "devDependencies"):
                deps = d.get(sec) if isinstance(d.get(sec), dict) else {}
                for k, v in deps.items():
                    if isinstance(v, str) and _norm_dep(k) == key:
                        out.append((p, v, "npm"))
        composer(key)
        pypi(key)
        cargo(key)
        gem(key)
        gomod(key)
        for p, t in texts(("pubspec.yaml",)).items():
            m = re.search(r"^[ \t]+" + re.escape(key) + r":\s*[\"']?([\^~<>=]*\s*\d[^\"'\n#]*)", t or "", re.M)
            if m:
                out.append((p, m.group(1).strip(), "cargo"))
    return [(*c, i not in weak) for i, c in enumerate(out)], list(dict.fromkeys(files))


def check_version(claim: Claim, tree: Tree, ifile: str, fuzzy: bool = True, anchored: bool = False, hint: str | None = None) -> Verdict:
    from .versions import compare, parse_version

    ver = parse_version(claim.attrs["version"])
    if ver is None:
        return Verdict("nc", "unparseable")
    dirs = _dirs(claim, ifile) or ["", posixpath.dirname(ifile)]
    cons, files = _version_constraints(claim, tree, dirs, fuzzy, hint)
    watch = files + ([hint] if hint and hint not in files else [])
    if not cons:
        # grammar 1.1: a project that stops pinning its toolchain has not made "Node 20" wrong; a dependency that is gone has
        gone = anchored and fuzzy and claim.subtype not in TOOLCHAINS
        return Verdict("false", "manifest_gone", None, watch) if gone else Verdict("nc", "no_manifest_version", None, watch)
    # a claim that was confirmed by one manifest keeps being judged by that manifest for as long as it speaks about the tool
    if anchored and hint and any(c[0] == hint for c in cons):
        cons = [c for c in cons if c[0] == hint]
    results = []
    for src, c, style, strong in cons:
        r, detail = compare(ver, bool(claim.attrs.get("plus")), c, style)
        # grammar 1.1: a dependency found only by the last part of its name may confirm a claim but never refute one that was not confirmed before
        results.append((src, None if r is False and not strong and not anchored else r, detail))
    ok = next((src for src, r, _ in results if r is True), None)
    if ok:
        return Verdict("true", "exact", ok, watch)
    refuted = any(r is False for _, r, _ in results)
    unclear = any(r is None and d != "newer_than_target" for _, r, d in results) or (refuted is False)
    if refuted and not unclear:
        if claim.attrs.get("hedged") and not anchored:
            return Verdict("nc", "hedged", None, watch)
        grades = [g for _, r, g in results if r is False]
        grade = next((g for g in ("major", "minor", "patch", "minimum_raised", "target_raised", "pinned_below") if g in grades), grades[0])
        return Verdict("false", f"version_mismatch:{grade}", next(src for src, r, _ in results if r is False), watch)
    return Verdict("nc", "constraint_unclear", None, watch)


def check(claim: Claim, tree: Tree, ifile: str, gitignore=None, fuzzy: bool = True, anchored: bool = False, hint: str | None = None) -> Verdict:
    t = claim.ctype
    if t in ("path", "cmd_script", "cmd_go"):
        return check_path(claim, tree, ifile, gitignore, fuzzy, anchored, hint)
    if t == "cmd_make":
        return check_make(claim, tree, ifile, fuzzy, anchored, hint)
    if t == "cmd_pkg_script":
        return check_pkg_script(claim, tree, ifile, fuzzy, anchored, hint)
    if t == "cmd_just":
        return check_just(claim, tree, ifile, fuzzy, anchored, hint)
    if t == "cmd_task":
        return check_task(claim, tree, ifile, fuzzy, anchored, hint)
    if t == "cmd_cargo_alias":
        return check_cargo_alias(claim, tree, ifile, fuzzy, anchored, hint)
    if t == "cmd_cargo_pkg":
        return check_cargo_pkg(claim, tree, ifile, fuzzy, anchored, hint)
    if t == "cmd_pymodule":
        return check_pymodule(claim, tree, ifile, fuzzy, anchored, hint)
    if t == "cmd_composer_script":
        return _check_json_script(claim, tree, ifile, ("composer.json",), "scripts", claim.subtype == "strict", fuzzy, anchored, hint)
    if t == "cmd_deno_task":
        return _check_json_script(claim, tree, ifile, ("deno.json", "deno.jsonc"), "tasks", True, fuzzy, anchored, hint, jsonc=True)
    if t == "version":
        return check_version(claim, tree, ifile, fuzzy, anchored, hint)
    raise ValueError(t)
