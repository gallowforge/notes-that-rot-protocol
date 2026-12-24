"""Settles claims from the repository itself, without a model and without the study's checker.

    python settle.py ITEMS.jsonl OUT.jsonl [WORKERS]

This file imports nothing from the study's pipeline (a test checks that) and has its own, simpler rules. It answers only
what the files of one commit decide:

  state   Is the thing there, at the place the note says?                          true / false / unsettled
  change  Before a commit and after it: was it there, is it there, and does the note after the commit still carry the
          text of the claim?                                                       real / not_real / corrected / unsettled

It never answers whether a sentence is a claim about the repository at all. That is a question of reading. Whatever
needs reading is "unsettled", with the reason.

An item: {"id", "repo", "file", "ctype", "target", "text", "wd", "commit", "mode": "state" | "change"}.
Rules, in short:
  path      true if the path exists below the root, the note's folder or the stated working directory; false if nothing
            in the whole tree has its last name, in any letter case and with any ending; anything between is unsettled.
            For a change that is enough: a path that was at the place the note names and is not there after the commit
            is gone for the reader, wherever it went.
  command   the key stands in the file that must define it, at the root, in a folder above the note, or in the stated
            directory: true. In no such file of the repository: false. Only in another one: unsettled.
  version   the version a lock file resolved, or a version file pins (.nvmrc, .python-version, go.mod, packageManager),
            compared on the parts the note states. Several different resolved versions, another minor version of the same
            major one, a minimum ("18+") or no such file: unsettled.

Repositories are fetched as bare partial copies, commit by commit. Nothing is checked out or run.
"""

from __future__ import annotations

import fnmatch
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ENV = {"PATH": os.environ["PATH"], "HOME": "/nonexistent", "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_ASKPASS": "/bin/true", "LC_ALL": "C"}
MANIFEST = {"cmd_pkg_script": ("package.json",), "cmd_composer_script": ("composer.json",), "cmd_cargo_pkg": ("Cargo.toml",),
            "cmd_make": ("Makefile", "makefile", "GNUmakefile", "*.mk"), "cmd_just": ("justfile", ".justfile", "Justfile", "*.just"), "cmd_task": ("Taskfile.yml", "Taskfile.yaml", "Taskfile.dist.yml")}
LOCKS = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "Cargo.lock", "uv.lock", "poetry.lock", "composer.lock", "Gemfile.lock")


class Gone(Exception):
    pass


class Copy:
    """A bare partial copy that holds only the commits asked for."""

    def __init__(self, repo: str, folder: Path):
        self.dir, self.url = folder, f"https://github.com/{repo}.git"
        self.trees: dict = {}
        self.git("init", "-q", "--bare", ".")
        self.git("remote", "add", "origin", self.url)
        self.git("config", "remote.origin.promisor", "true")
        self.git("config", "remote.origin.partialclonefilter", "blob:none")

    def git(self, *a: str, data: bytes | None = None, timeout: int = 420, ok: tuple = (0,)) -> bytes:
        p = subprocess.run(["nice", "-n", "10", "git", "-c", "core.hooksPath=/dev/null", "-c", "protocol.file.allow=never", "-c", "core.quotePath=false", "-c", "gc.auto=0", *a], cwd=self.dir, env=ENV, input=data, capture_output=True, timeout=timeout)
        if p.returncode not in ok:
            raise Gone(p.stderr.decode("utf8", "replace").strip()[-200:])
        return p.stdout

    def fetch(self, shas: list[str], depth: int) -> None:
        for i in range(0, len(shas), 25):
            part = shas[i:i + 25]
            try:
                self.git("fetch", "-q", "--no-tags", "--no-write-fetch-head", "--filter=blob:none", f"--depth={depth}", "origin", *part)
            except Gone:
                for s in part:  # one lost commit must not hide the others
                    try:
                        self.git("fetch", "-q", "--no-tags", "--no-write-fetch-head", "--filter=blob:none", f"--depth={depth}", "origin", s)
                    except Gone:
                        pass

    def parent(self, sha: str) -> str | None:
        try:
            return self.git("rev-parse", "--verify", "-q", f"{sha}^1").decode().strip() or None
        except Gone:
            return None

    def tree(self, sha: str) -> dict:
        """path -> (mode, object id); folders end with a stroke."""
        if sha not in self.trees:
            t = {}
            for row in self.git("ls-tree", "-r", "-t", "-z", sha).split(b"\0"):
                if row:
                    meta, path = row.split(b"\t", 1)
                    mode, kind, oid = meta.decode().split()
                    path = path.decode("utf8", "replace")
                    t[path + "/" if kind == "tree" else path] = (mode, oid)
            if len(self.trees) > 3:
                self.trees.pop(next(iter(self.trees)))
            self.trees[sha] = t
        return self.trees[sha]

    def read(self, sha: str, paths: list[str]) -> dict:
        t = self.tree(sha)
        want = {p: t[p][1] for p in paths if p in t and t[p][0] in ("100644", "100755")}
        if not want:
            return {}
        oids = sorted(set(want.values()))
        have = subprocess.run(["git", "cat-file", "--batch-check"], cwd=self.dir, env=ENV | {"GIT_NO_LAZY_FETCH": "1"}, input="\n".join(oids).encode(), capture_output=True, timeout=120).stdout.decode().split("\n")
        lost = [x.split()[0] for x in have if x.endswith("missing")]
        for i in range(0, len(lost), 200):
            self.git("-c", "fetch.negotiationAlgorithm=noop", "fetch", "-q", "--no-tags", "--no-write-fetch-head", "--filter=blob:none", "--stdin", "origin", data="\n".join(lost[i:i + 200]).encode() + b"\n")
        raw, out, i = self.git("cat-file", "--batch", data="\n".join(oids).encode()), {}, 0
        for oid in oids:
            j = raw.index(b"\n", i)
            size = int(raw[i:j].split()[2])
            out[oid] = raw[j + 1:j + 1 + size].decode("utf8", "replace")
            i = j + 2 + size
        return {p: out[o] for p, o in want.items()}


def above(folder: str) -> list[str]:
    """A folder and every folder above it, nearest first; the root is ''."""
    out = [folder]
    while folder:
        folder = posixpath.dirname(folder)
        out.append(folder)
    return out


def bases(item: dict) -> list[str]:
    b = above(posixpath.dirname(item["file"]))
    wd = (item.get("wd") or "").strip("/")
    if wd and wd != ".":
        b = [posixpath.normpath(posixpath.join(x, wd)) for x in (b[-1], b[0])] + b
    return list(dict.fromkeys("" if x == "." else x for x in b))


# ---------------------------------------------------------------- paths

DEEPER = "only deeper, in another case or with an ending"


def exists(t: dict, p: str) -> bool:
    return p in t or p + "/" in t or p == ""


def place(t: dict, item: dict, target: str) -> tuple[str, str]:
    x = re.sub(r"(#L?\d.*|:\d+(-\d+)?)$", "", target.strip().strip("`\"'")).rstrip("/")
    x = re.sub(r"^(\./|/)+", "", x)
    if not x or x == ".":
        return "unsettled", "nothing to look for"
    folder = posixpath.dirname(item["file"])
    wd = [b for b in bases(item)[:2]] if (item.get("wd") or "").strip("/.") else []
    near = [posixpath.normpath(posixpath.join(b, x)) for b in dict.fromkeys(["", folder, *wd])]
    near = [n for n in near if not n.startswith("..")]
    if any(exists(t, n) for n in near):
        return "true", "there"
    if any(t[p][0] == "160000" and n.startswith(p + "/") for n in near for p in links(t)):
        return "unsettled", "inside a submodule"
    if m := re.fullmatch(r"(.*?)\.(\w+)((?:/\.?\w+)+)", x):  # "name.h/cpp": two files in one word
        both = [f"{m[1]}.{e.strip('.')}" for e in [m[2], *m[3].strip("/").split("/")]]
        if all(any(exists(t, posixpath.join(b, y)) for b in ("", folder, *wd)) for y in both):
            return "true", "there, several files in one word"
        return "unsettled", "several files in one word"
    if "..." in x or "\u2026" in x or re.search(r"[<>$%]|\{\{|YYYY|XXX|^\[", x):
        return "unsettled", "abbreviated or a placeholder"
    if "*" in (item.get("text") or "") and "*" not in x:
        return "unsettled", "the text is a pattern"
    if re.search(r"[*?{]", x):
        ys = braces(x)
        hit = [any(fnmatch.fnmatchcase(p.rstrip("/"), posixpath.join(b, y)) for p in t for b in ("", folder, *wd)) for y in ys]
        return ("true", "pattern matches") if all(hit) else ("unsettled", "pattern without a match at the place")
    low, tail = x.lower(), "/" + posixpath.normpath(x).lower().lstrip("./")
    for p in t:
        q = "/" + p.rstrip("/").lower()
        if q.endswith(tail) or posixpath.splitext(q)[0].endswith(tail):
            return "unsettled", DEEPER
    last = posixpath.basename(tail)
    if any(last in (n := posixpath.basename(p.rstrip("/")).lower(), posixpath.splitext(n)[0]) for p in t):
        return "unsettled", "the name exists, in another place"
    if links(t):
        return "unsettled", "not found, but there are submodules"
    return "false", "nowhere in the tree"


def links(t: dict) -> list[str]:
    if "\0links" not in t:
        t["\0links"] = [p for p, v in t.items() if v[0] == "160000"]  # kept with the tree it belongs to
    return t["\0links"] if isinstance(t["\0links"], list) else []


def braces(x: str) -> list[str]:
    m = re.search(r"\{([^{}]*,[^{}]*)\}", x)
    return [z for part in m[1].split(",") for z in braces(x[:m.start()] + part.strip() + x[m.end():])] if m else [x]


# ---------------------------------------------------------------- commands

def defines(ctype: str, name: str, text: str) -> str:
    """'yes', 'no', or why the file cannot be decided by reading."""
    n = re.escape(name)
    if ctype in ("cmd_pkg_script", "cmd_composer_script"):
        try:
            d = json.loads(text)
        except ValueError:
            return "not plain JSON"
        return "yes" if name in (d.get("scripts") or {}) else "no"
    if ctype == "cmd_cargo_pkg":
        return "yes" if re.search(rf'^\s*name\s*=\s*"{n}"', text, re.M) else "no"
    if ctype == "cmd_make":
        if re.search(rf"^(?:[^\s#:=][^#:=]*\s)?{n}(?:\s[^#:=]*)?\s*::?(?!=)", text, re.M):
            return "yes"
        return "computed" if re.search(r"^\s*-?include\s|\$\(eval|^[^\s#:=]*%[^:=]*:(?!=)", text, re.M) else "no"
    if ctype == "cmd_just":
        if re.search(rf"^(?:@)?{n}(?:\s[^:\n]*)?:(?!=)|^alias\s+{n}\s*:=", text, re.M):
            return "yes"
        return "computed" if re.search(r"^(import|mod)\b", text, re.M) else "no"
    if ctype == "cmd_task":
        if re.search(rf"^\s+['\"]?{n}['\"]?\s*:", text, re.M):
            return "yes"
        return "computed" if re.search(r"^includes:", text, re.M) else "no"
    return "no rule"


def command(c: Copy, sha: str, item: dict) -> tuple[str, str]:
    ctype, t = item["ctype"], c.tree(sha)
    if ctype == "cmd_pkg_script" and re.search(r"(^|\s)(-w|-F|-C|--workspace|--filter|--prefix|--cwd|--dir)[ =]|\sworkspace\s", item["text"]):
        return "unsettled", "the command names a workspace"
    if ctype in ("cmd_script", "cmd_go"):
        return place(t, item, re.sub(r"/\.\.\.$", "", item["target"]))
    if ctype not in MANIFEST:
        return "unsettled", "no rule for this kind of command"
    files = [p for p in t if not p.endswith("/") and "node_modules/" not in p and "vendor/" not in p and any(fnmatch.fnmatchcase(posixpath.basename(p), m) for m in MANIFEST[ctype])]
    if len(files) > 600:
        return "unsettled", "more than 600 files to read"
    near = [p for b in bases(item) for p in files if posixpath.dirname(p) == b]
    texts = c.read(sha, near)
    said = {p: defines(ctype, item["target"], s) for p, s in texts.items()}
    if ctype == "cmd_cargo_pkg" and "yes" not in said.values():
        said |= {p: defines(ctype, item["target"], s) for p, s in c.read(sha, files).items()}  # -p names a package of the workspace, wherever it lies
    if "yes" in said.values():
        return "true", "defined"
    if set(said.values()) - {"no"}:
        return "unsettled", "a file at the place cannot be decided by reading"
    if ctype == "cmd_pkg_script":
        for s in texts.values():
            d = json.loads(s)
            if any(item["target"] == k or k.endswith("/" + item["target"]) for f in ("dependencies", "devDependencies") for k in (d.get(f) or {})):
                return "unsettled", "no script, but an installed tool of that name"
    rest = {p: defines(ctype, item["target"], s) for p, s in c.read(sha, [p for p in files if p not in near]).items()}
    if set(rest.values()) - {"no"}:
        return "unsettled", "only in another folder's file"
    return "false", "in no file that could define it"


# ---------------------------------------------------------------- versions

def resolved(name: str, path: str, s: str) -> set[str]:
    n, f = re.escape(name), posixpath.basename(path)
    if f == "package-lock.json":
        try:
            d = json.loads(s)
        except ValueError:
            return set()
        v = (d.get("packages") or {}).get(f"node_modules/{name}") or (d.get("dependencies") or {}).get(name) or {}
        return {v["version"]} if v.get("version") else set()
    if f == "yarn.lock":
        return set(re.findall(rf'^"?(?:[^\n]*, )?"?{n}@[^\n]*:\n\s+"?version"?:? "?([\w.+-]+)', s, re.M))
    if f == "pnpm-lock.yaml":
        own = re.search(rf"^\s+'?{n}'?:\n\s+specifier: [^\n]*\n\s+version: '?([\w.+-]+)", s, re.M)
        return {own[1]} if own else set(re.findall(rf"^\s+'?/?{n}@(\d[\w.+-]*)", s, re.M))
    if f == "bun.lock":
        return set(re.findall(rf'^\s+"{n}": \["{n}@([\w.+-]+)"', s, re.M))
    if f in ("Cargo.lock", "uv.lock", "poetry.lock"):
        return set(re.findall(rf'^name = "{n}"\nversion = "([^"]+)"', s, re.M | re.I))
    if f == "composer.lock":
        try:
            d = json.loads(s)
        except ValueError:
            return set()
        return {p["version"].lstrip("v") for p in (d.get("packages") or []) + (d.get("packages-dev") or []) if p.get("name") == name}
    return set(re.findall(rf"^    {n} \(([\w.]+)\)", s, re.M))


PINS = {"node": ((".nvmrc", r"^\s*v?(\d[\d.]*)"), (".node-version", r"^\s*v?(\d[\d.]*)"), (".tool-versions", r"^nodejs\s+(\d[\d.]*)")),
        "python": ((".python-version", r"^\s*(\d[\d.]*)"), (".tool-versions", r"^python\s+(\d[\d.]*)")),
        "go": (("go.mod", r"^go (\d[\d.]*)"), (".tool-versions", r"^golang\s+(\d[\d.]*)")),
        "java": ((".java-version", r"^\s*(\d[\d.]*)"), (".tool-versions", r"^java\s+\D*(\d[\d.]*)")),
        "ruby": ((".ruby-version", r"^\s*(?:ruby-)?(\d[\d.]*)"),), "rust": (("rust-toolchain.toml", r'channel\s*=\s*"(\d[\d.]*)'), ("rust-toolchain", r"^(\d[\d.]*)"))}


def version(c: Copy, sha: str, item: dict) -> tuple[str, str]:
    name, _, want = item["target"].rpartition("@")
    if not name or not re.fullmatch(r"\d+(\.\d+)*", want):
        return "unsettled", "a minimum or an open range" if want.endswith("+") else "not a plain version"
    t = c.tree(sha)
    for b in bases(item):
        at = lambda f: posixpath.join(b, f)
        found: set = set()
        if name in PINS:
            for f, rx in PINS[name]:
                for s in c.read(sha, [at(f)]).values():
                    found |= set(re.findall(rx, s, re.M))
                if found:
                    break
        elif name in ("yarn", "pnpm", "npm", "bun"):
            for s in c.read(sha, [at("package.json")]).values():
                found |= set(re.findall(rf'"packageManager"\s*:\s*"{name}@([\d.]+)', s))
        else:
            for p, s in c.read(sha, [at(f) for f in LOCKS if at(f) in t]).items():
                found |= resolved(name, p, s)
        if found:
            w = want.split(".")
            parts = [re.split(r"[.+-]", v) for v in found]
            fits = {v[:len(w)] == w for v in parts}
            if len(fits) > 1:
                return "unsettled", "several versions are installed"
            if fits.pop():
                return "true", "resolved or pinned"
            if name not in PINS and any(v[0] == w[0] for v in parts):
                return "unsettled", "another minor version is resolved; the stated range may allow it"
            for f in {at("package.json"), "package.json"}:
                for s in c.read(sha, [f]).values():
                    if any(re.search(rf"(?<![\d.]){w[0]}(?![\d])|>=|\*", r) for r in re.findall(rf'"{re.escape(name)}"\s*:\s*"([^"]+)"', s)):
                        return "unsettled", "a range in package.json may allow it"
            return "false", "another version is resolved or pinned"
    return "unsettled", "no lock file or version file names it"


def state(c: Copy, sha: str, item: dict) -> tuple[str, str]:
    if item["ctype"] == "path":
        return place(c.tree(sha), item, item["target"])
    return version(c, sha, item) if item["ctype"] == "version" else command(c, sha, item)


# ---------------------------------------------------------------- changes

plain = lambda s: re.sub(r"[`*_\s\"']+", " ", s).strip()


def note(c: Copy, sha: str, path: str) -> str | None:
    """The text of a note; one that is a link to another file of the repository is read there."""
    for _ in range(3):
        mode, oid = c.tree(sha).get(path, ("", ""))
        if mode != "120000":
            return c.read(sha, [path]).get(path)
        path = posixpath.normpath(posixpath.join(posixpath.dirname(path), c.git("cat-file", "blob", oid).decode("utf8", "replace")))
    return None


def note_after(c: Copy, sha: str, before: str | None, item: dict) -> tuple[str, str | None]:
    """Does the note carry the claim's text after the commit? 'same line', 'other words', 'gone', 'no such note'."""
    now = note(c, sha, item["file"])
    if now is None:
        return "no such note", None
    text = plain(item["text"]) or item["target"]
    if tree := re.search(r"[\u2500-]{2}\s*([^\s#]+)", item["text"]) if re.search(r"[\u2502\u251c\u2514]", item["text"]) else None:
        text = plain(tree[1].rstrip("/"))  # an entry of a tree diagram: its own name, since the folders stand on other lines
    line = item.get("line_text")
    rows = [plain(x) for x in now.split("\n")]
    if line and plain(line) in rows:
        return "same line", None
    core = item["target"].rpartition("@")[2].rstrip("+") if item["ctype"] == "version" else item["target"].rstrip("/")
    hits = [r for r in rows if text in r] or [r for r in rows if core in r and item["ctype"] != "version"]
    if before and (whole := [r for r in hits if re.search(rf"(?<![\w/.-]){re.escape(text)}(?![\w/-])", r)]):
        was = {plain(x) for x in (note(c, before, item["file"]) or "").split("\n")}
        if any(r in was for r in whole):
            return "same line", "reworded since it was written, untouched by this commit"
    if hits:
        return ("other words" if line else "same text"), hits[0][:300]
    names = ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "copilot-instructions.md", ".cursorrules", ".windsurfrules", ".clinerules")
    other = [p for p in c.tree(sha) if p != item["file"] and (posixpath.basename(p) in names or p.endswith((".mdc", ".instructions.md")))][:80]
    for p, s in c.read(sha, other).items():
        if any(text in plain(x) for x in s.split("\n")):
            return "gone", f"the text stands in {p}"
    return "gone", None


def change(c: Copy, item: dict) -> dict:
    sha, before = item["commit"], c.parent(item["commit"])
    b = state(c, before, item) if before else ("unsettled", "no commit before it")
    a = state(c, sha, item)
    if a == ("unsettled", "not found, but there are submodules") and before and sorted(links(c.tree(before))) == sorted(links(c.tree(sha))):
        a = ("false", "nowhere in the tree, submodules as before")
    if b == ("true", "there") and a[1] in (DEEPER, "the name exists, in another place") and item["ctype"] in ("path", "cmd_script", "cmd_go"):
        a = ("false", "no longer at the place the note names")
    if b == ("unsettled", DEEPER) and a[0] == "false":
        b = ("true", "there, but only deeper than the note says")
    n, where = note_after(c, sha, before, item)
    r = {"before": b, "after": a, "note_after": n, "note_text": where}
    if a[0] == "true":
        r["answer"] = "not_real"  # the thing is still there
    elif b[0] == "true" and a[0] == "false" and n == "gone" and not where:
        r["answer"] = "corrected"  # the same commit took the claim out of the note
    elif b[0] == "true" and a[0] == "false" and n in ("same line", "same text"):
        r["answer"] = "real"
    else:
        r["answer"] = "unsettled"
    return r


def one_repo(job: tuple) -> list[dict]:
    repo, items, scratch = job
    folder = Path(tempfile.mkdtemp(prefix="settle-", dir=scratch))
    out = []
    try:
        c = Copy(repo, folder)
        for mode, depth in (("state", 1), ("change", 2)):  # the deeper fetch last: a later shallow one would cut off parents
            shas = sorted({i["commit"] for i in items if i["mode"] == mode})
            if shas:
                c.fetch(shas, depth)
        for i in sorted(items, key=lambda i: i["commit"]):
            try:
                if i["mode"] == "change":
                    r = change(c, i)
                else:
                    v, why = state(c, i["commit"], i)
                    r = {"answer": v, "why": why}
            except (Gone, subprocess.TimeoutExpired, RecursionError, KeyError, IndexError, ValueError) as e:
                r = {"answer": "unsettled", "why": f"could not be read: {type(e).__name__} {str(e)[:120]}"}
            out.append({"id": i["id"]} | r)
    except (Gone, subprocess.TimeoutExpired) as e:
        done = {o["id"] for o in out}
        out += [{"id": i["id"], "answer": "unsettled", "why": f"repository could not be fetched: {str(e)[:120]}"} for i in items if i["id"] not in done]
    finally:
        assert folder.parent == Path(scratch) and folder.name.startswith("settle-")
        shutil.rmtree(folder, ignore_errors=True)
    return out


def main(argv: list[str]) -> None:
    items = [json.loads(x) for x in Path(argv[0]).read_text().splitlines() if x.strip()]
    dest = Path(argv[1])
    workers = int(argv[2]) if len(argv) > 2 else 4
    done = {json.loads(x)["id"] for x in dest.read_text().splitlines()} if dest.exists() else set()
    by: dict = defaultdict(list)
    for i in items:
        if i["id"] not in done:
            by[i["repo"]].append(i)
    scratch = Path(__file__).resolve().parents[2] / "data" / "scratch" / "settle"
    scratch.mkdir(parents=True, exist_ok=True)
    n = 0
    with ThreadPoolExecutor(workers) as ex, dest.open("a") as f:
        for rows in ex.map(one_repo, [(r, v, str(scratch)) for r, v in sorted(by.items())]):
            n += 1
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
            f.flush()
            print(n, len(by), len(rows), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
