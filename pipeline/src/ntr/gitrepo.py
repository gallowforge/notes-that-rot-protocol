"""Read-only access to a bare, blob-less partial clone.

Safety: nothing is ever checked out and nothing from a studied repository is
executed. Git runs with the user's global and system configuration disabled
(no aliases, hooks, credential helpers or filters), without a terminal prompt.
Only plumbing/read commands are used: ls-tree, log, rev-list, cat-file, fetch.
"""

from __future__ import annotations

import os
import re
import signal
import subprocess
from pathlib import Path

GIT_ENV = {
    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    "HOME": os.environ.get("HOME", "/tmp"),
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_ASKPASS": "/bin/true",
    "LC_ALL": "C",
}
_SAFE = ["-c", "core.hooksPath=/dev/null", "-c", "protocol.file.allow=never", "-c", "core.quotePath=false", "-c", "gc.auto=0", "-c", "core.fsmonitor=false"]
NICE = ["nice", "-n", "10"]


class FetchFailed(RuntimeError):
    """Contents that the repository should have could not be read, usually because the network failed. Never taken for an empty file."""


def run_git(args: list[str], cwd: Path | None = None, input: bytes | None = None, timeout: int = 600, lazy: bool = True) -> subprocess.CompletedProcess:
    env = dict(GIT_ENV)
    if not lazy:
        env["GIT_NO_LAZY_FETCH"] = "1"
    # Own session, so that a timeout stops git AND the helpers it started (fetch, index-pack): killing only the
    # direct child leaves them running against a clone that is about to be deleted.
    cmd = NICE + ["git"] + _SAFE + args
    proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, start_new_session=True)
    try:
        out, err = proc.communicate(input=input, timeout=timeout)
    except BaseException:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        raise
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def cut_at(day: str) -> str:
    """The option that cuts a history at the start of a day. Given a bare date, git would add the time of day at which it runs, and two runs would differ."""
    return f"--shallow-since={day}T00:00:00Z"


def clone(url: str, dest: Path, shallow_since: str | None = None, timeout: int = 1500) -> subprocess.CompletedProcess:
    """Bare partial clone of the default branch only. No checkout, no blobs, no tags."""
    args = ["clone", "--bare", "--filter=blob:none", "--single-branch", "--no-tags", "--quiet"]
    if shallow_since:
        args.append(cut_at(shallow_since))
    return run_git(args + [url, str(dest)], timeout=timeout)


_AGENT_ACCOUNT = re.compile(
    r"(^|[^a-z])(claude|copilot|cursor ?agent|cursoragent|devin|codex|jules|aider|openhands|sweep|gemini[- ]cli|amazon q|windsurf|cline|roo ?code|"
    r"opencode|kiro|junie|factory[- ]droid|amp)([^a-z]|$)",
    re.I,
)
_AGENT_TRAILER = re.compile(
    r"^co-authored-by:\s*(claude|copilot|cursor|codex|devin|aider|gemini|jules|openhands|amp|windsurf|cline|roo|opencode|kiro|junie|warp|factory|droid|sweep)\b"
    r"|generated (with|by) \[?(claude code|copilot|cursor|codex|devin|aider|gemini|jules|openhands|amp|windsurf|cline|opencode|kiro|junie)"
    r"|noreply@anthropic\.com|^aider: |\(aider\)\s*$|claude\.ai/code/session|chatgpt\.com/codex",
    re.I | re.M,
)


def commit_trace(author: str, author_email: str, committer: str, committer_email: str, body: str) -> int:
    """Bit mask: 1 automation account, 2 visible coding-agent trace. A lower bound: agents that leave no trace are not seen."""
    who = f"{author} {committer}"
    mail = f"{author_email} {committer_email}"
    trace = 1 if "[bot]" in who or "[bot]@" in mail or "bot@" in mail else 0
    if _AGENT_ACCOUNT.search(author) or _AGENT_ACCOUNT.search(committer) or _AGENT_TRAILER.search(body):
        trace |= 2
    return trace


_TEXT_NAME = re.compile(r"^[^.]+$|^\.[^.]+$|\.(md|mdc|mdx|markdown|txt|rst|adoc|org)$", re.I)  # what a note can have been renamed from


class Repo:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._blob_cache: dict[str, bytes | None] = {}
        self._blob_bytes = 0

    def git(self, *args: str, input: bytes | None = None, check: bool = True, lazy: bool = True, timeout: int = 600) -> str:
        p = run_git(list(args), cwd=self.path, input=input, lazy=lazy, timeout=timeout)
        if check and p.returncode != 0:
            raise RuntimeError(f"git {' '.join(args[:4])} failed in {self.path.name}: {p.stderr.decode(errors='replace')[:400]}")
        return p.stdout.decode("utf-8", errors="replace")

    # ---- commits
    def head(self) -> str:
        return self.git("rev-parse", "HEAD").strip()

    def first_parent_chain(self, rev: str = "HEAD") -> list[tuple[str, int]]:
        """[(sha, committer_time)] oldest first, first-parent only."""
        out = self.git("log", "--first-parent", "--format=%H %ct", rev)
        rows = [(l.split()[0], int(l.split()[1])) for l in out.splitlines() if l.strip()]
        rows.reverse()
        return rows

    def first_parent_meta(self, rev: str = "HEAD") -> list[tuple[str, int, int]]:
        """[(sha, committer_time, trace)] oldest first, first-parent only.

        trace is a small bit mask read from public commit metadata and then thrown away: 1 = the author or
        committer is an automation account ("[bot]"), 2 = the commit carries a visible coding-agent trace
        (agent account, agent co-author trailer, "Generated with" line). Names and addresses are never stored.
        """
        out = self.git("log", "--first-parent", "--format=%x01%H%x00%ct%x00%an%x00%ae%x00%cn%x00%ce%x00%B", rev)
        rows = []
        for chunk in out.split("\x01")[1:]:
            parts = chunk.split("\x00", 6)
            if len(parts) < 7:
                continue
            sha, t, an, ae, cn, ce, body = parts
            rows.append((sha, int(t), commit_trace(an, ae, cn, ce, body)))
        rows.reverse()
        return rows

    def shallow_commits(self) -> set[str]:
        f = self.path / "shallow"
        return set(f.read_text().split()) if f.exists() else set()

    def log_changes(self, paths: list[str], rev: str = "HEAD", diff_filter: str | None = None, renames: bool = True) -> list[dict]:
        """First-parent commits touching `paths`, newest first.

        Each: {sha, time, changes: [(status, path, new_path, new_oid)]}. Rename detection is on (-M);
        for renames `path` is the old name and `new_path` the new one. Paths are literal, never globs.
        """
        if not paths:
            return []
        commits: list[dict] = []
        seen: set[str] = set()
        for k in range(0, len(paths), 1500):
            # Rename detection reads file contents, which on a blob-less clone means downloading them.
            # Only the instruction file itself is followed through renames; watch logs run with --no-renames.
            args = ["--literal-pathspecs", "log", "--first-parent", "-M" if renames else "--no-renames", "--raw", "--abbrev=40", "--no-color", "--format=%x01%H%x09%ct"]
            if diff_filter:
                args.append(f"--diff-filter={diff_filter}")
            out = self.git(*args, rev, "--", *paths[k : k + 1500])
            for chunk in out.split("\x01")[1:]:
                lines = chunk.splitlines()
                sha, t = lines[0].split("\t")[:2]
                changes = []
                for l in lines[1:]:
                    if not l.startswith(":"):
                        continue
                    meta, _, rest = l.partition("\t")
                    m = meta.split()
                    parts = rest.split("\t")
                    changes.append((m[4][0], parts[0], parts[1] if len(parts) > 1 else None, m[3]))
                if sha in seen:
                    next(c for c in commits if c["sha"] == sha)["changes"] += changes
                else:
                    seen.add(sha)
                    commits.append({"sha": sha, "time": int(t), "changes": changes})
        return commits

    def rename_source(self, sha: str, path: str, oid: str) -> str | None:
        """The file that `path`, added in commit `sha`, was renamed from: a text file deleted by the same commit (against
        the first parent) with the same contents, or at least 50% similar by git's own measure. None when there is none."""
        try:
            out = self.git("diff-tree", "-r", "--no-renames", "--diff-filter=D", "--raw", "--abbrev=40", "-z", f"{sha}^1", sha, lazy=False)
        except RuntimeError:  # a root commit has no parent
            return None
        parts = out.split("\0")
        gone = [(parts[k + 1], parts[k].split()[2]) for k in range(0, len(parts) - 1, 2) if parts[k].startswith(":100")]
        base = path.rsplit("/", 1)[-1].lower()
        same = sorted((p for p, o in gone if o == oid), key=lambda p: (p.rsplit("/", 1)[-1].lower() != base, p))
        if same:
            return same[0]
        text = [(p, o) for p, o in gone if _TEXT_NAME.search(p.rsplit("/", 1)[-1])]
        text.sort(key=lambda x: (x[0].rsplit("/", 1)[-1].lower() != base, x[0].count("/"), x[0]))
        text = text[:200]
        if not text:
            return None
        self.fetch_blobs([oid] + [o for _, o in text])  # one download for all candidates
        out = self.git("--literal-pathspecs", "diff-tree", "-r", "-M50%", "-l0", "--diff-filter=R", "--raw", "--abbrev=40", "-z", f"{sha}^1", sha, "--", path, *[p for p, _ in text])
        parts = out.split("\0")
        for k in range(0, len(parts) - 2, 3):
            if parts[k + 2] == path:
                return parts[k + 1]
        return None

    # ---- trees
    def ls_tree_all(self, commit: str) -> list[tuple[str, str, str, str]]:
        """Every blob / gitlink at `commit`: (mode, type, oid, path). Needs no blobs."""
        out = self.git("ls-tree", "-r", "-z", commit)
        rows = []
        for rec in out.split("\0"):
            if not rec:
                continue
            meta, _, path = rec.partition("\t")
            mode, typ, oid = meta.split()
            rows.append((mode, typ, oid, path))
        return rows

    def ls_paths(self, commit: str, paths: list[str]) -> dict[str, tuple[str, str, str]]:
        """Tree entries for exactly these paths at `commit`: {path: (mode, type, oid)}; absent paths are omitted."""
        res: dict[str, tuple[str, str, str]] = {}
        paths = sorted({p.rstrip("/") for p in paths if p and not p.startswith("/") and ".." not in p.split("/")})
        for k in range(0, len(paths), 400):
            # --literal-pathspecs: repository paths may contain [ ] * ? ( ) which must not be treated as globs
            p = run_git(["--literal-pathspecs", "ls-tree", "-z", commit, "--"] + paths[k : k + 400], cwd=self.path)
            if p.returncode != 0:  # an unanswered question is not an absent file
                raise RuntimeError(f"git ls-tree failed in {self.path.name}: {p.stderr.decode(errors='replace')[:400]}")
            for rec in p.stdout.decode("utf-8", errors="replace").split("\0"):
                if not rec:
                    continue
                meta, _, path = rec.partition("\t")
                mode, typ, oid = meta.split()
                res[path] = (mode, typ, oid)
        # Asked for `a` and `a/b` together, git lists what is inside `a` and leaves `a` itself out: it is a folder.
        parents = {"/".join(x.split("/")[:n]) for x in list(res) for n in range(1, x.count("/") + 1)}
        for q in paths:
            if q not in res and q in parents:
                res[q] = ("040000", "tree", "")
        asked = set(paths)
        return {q: v for q, v in res.items() if q in asked}

    # ---- blobs
    def missing(self, oids: list[str]) -> list[str]:
        if not oids:
            return []
        out = self.git("cat-file", "--batch-check=%(objectname) %(objecttype)", input=("\n".join(oids) + "\n").encode(), lazy=False, check=False)
        return [l.split()[0] for l in out.splitlines() if l.endswith("missing")]

    def fetch_blobs(self, oids: list[str]) -> None:
        """Fetch many blobs from the promisor remote in one round trip."""
        need = self.missing(sorted(set(oids)))
        for k in range(0, len(need), 2000):
            chunk = need[k : k + 2000]
            run_git(
                ["-c", "fetch.negotiationAlgorithm=noop", "fetch", "origin", "--no-tags", "--no-write-fetch-head", "--recurse-submodules=no", "--filter=blob:none", "--stdin"],
                cwd=self.path,
                input=("\n".join(chunk) + "\n").encode(),
                timeout=900,
            )

    def read_blobs(self, oids: list[str], max_bytes: int = 2_000_000) -> dict[str, bytes | None]:
        """Contents by blob id (fetches what is missing first, in one batch). None: not a file, or larger than max_bytes.
        A blob that cannot be had raises FetchFailed: read as an empty note or manifest it would look like claims that vanished."""
        if self._blob_bytes > 300_000_000:  # keep memory bounded on repositories with many large manifests
            self._blob_cache.clear()
            self._blob_bytes = 0
        want = [o for o in dict.fromkeys(oids) if o not in self._blob_cache]
        if want:
            self.fetch_blobs(want)
            if self.missing(want):
                self.fetch_blobs(want)  # once more
            lost = self.missing(want)
            if lost:
                raise FetchFailed(f"{len(lost)} of {len(want)} blobs could not be fetched in {self.path.name}, first {lost[0][:12]}")
            p = run_git(["cat-file", "--batch"], cwd=self.path, input=("\n".join(want) + "\n").encode())
            data, pos = p.stdout, 0
            for oid in want:
                nl = data.find(b"\n", pos)
                header = data[pos:nl].decode(errors="replace").split() if nl >= 0 else []
                if len(header) < 3:
                    raise FetchFailed(f"git cat-file gave no answer for {oid[:12]} in {self.path.name}")
                size = int(header[2])
                body = data[nl + 1 : nl + 1 + size]
                pos = nl + 1 + size + 1
                self._blob_cache[oid] = body if header[1] == "blob" and size <= max_bytes else None
                self._blob_bytes += size if self._blob_cache[oid] is not None else 0
        return {o: self._blob_cache.get(o) for o in oids}

    def read_blob(self, oid: str) -> bytes | None:
        return self.read_blobs([oid])[oid]
