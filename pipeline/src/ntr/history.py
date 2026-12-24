"""RQ2/RQ3 pilot: the life of every claim along the default branch's first-parent history.

For each instruction file present at HEAD the file is followed back through
renames. A claim is born at the first version of the file that contains it.
Its check is then re-evaluated only at commits that touch the instruction
file or something the claim depends on (found with path-limited `git log`),
never at every commit.

One row per claim (first spell of presence only):
  born        commit + time, and the verdict at birth
  event       became_false | removed_true | still_true | censored_nc   (for claims true at birth)
  repair      removed | target_restored | still_false                  (for claims that are false)

Called by `ntr.stream` for one repository at a time.
"""

from __future__ import annotations

import heapq
import posixpath
import time
from dataclasses import dataclass, field

from .check import Tree, check, load_gitignore
from .extract import GRAMMAR_VERSION, Claim, extract
from .fetch import clone_dir
from .gitrepo import FetchFailed, Repo
from .head import MAX_FILES, MIN_BYTES, instruction_files
from .ifiles import classify

MANIFEST_TYPES = {"cmd_make", "cmd_pkg_script", "cmd_just", "cmd_task", "cmd_cargo_alias", "cmd_cargo_pkg", "cmd_composer_script", "cmd_deno_task", "version"}
MAX_TOUCHES = 3000
PREFETCH_CAP = 20000
# file names whose contents the checks of a claim type read; all their versions in the observed window are fetched in one round trip
_VERSION_FILES = ("package.json", "pyproject.toml", "go.mod", "composer.json", "Cargo.toml", "Gemfile", ".nvmrc", ".node-version", ".python-version", ".tool-versions",
                  "mise.toml", ".mise.toml", "rust-toolchain.toml", "rust-toolchain", "pom.xml", "build.gradle", "build.gradle.kts", "pubspec.yaml", "global.json",
                  "Package.swift", ".ruby-version", ".java-version", ".terraform-version", ".swift-version", ".fvmrc", "requirements*.txt")
MANIFEST_FILES = {
    "cmd_make": ("GNUmakefile", "makefile", "Makefile", "*.mk"), "cmd_pkg_script": ("package.json",), "cmd_just": ("justfile", "Justfile", ".justfile", "JUSTFILE"),
    "cmd_task": ("Taskfile.yml", "Taskfile.yaml", "taskfile.yml", "taskfile.yaml", "Taskfile.dist.yml", "Taskfile.dist.yaml"),
    "cmd_cargo_alias": (".cargo/config.toml", ".cargo/config", "Cargo.toml"), "cmd_cargo_pkg": ("Cargo.toml",), "cmd_composer_script": ("composer.json",),
    "cmd_deno_task": ("deno.json", "deno.jsonc"), "version": _VERSION_FILES,
}


def prefetch_manifests(repo: Repo, first_sha: str, tip: str, ctypes: set[str]) -> int:
    """Download, in one round trip, every version of the manifests the checks will read between two commits.

    Without this a blob-less clone fetches them one commit at a time, and the network round trips dominate the run.
    Returns the number of blobs asked for (0 when there are too many: the walk then fetches lazily as before).
    """
    import fnmatch

    names = sorted({n for t in ctypes for n in MANIFEST_FILES.get(t, ())})
    if not names:
        return 0
    oids: set[str] = set()
    try:
        for mode, typ, oid, path in repo.ls_tree_all(first_sha):
            if typ == "blob" and mode != "120000" and (path == ".gitignore" or any(fnmatch.fnmatchcase(path, n) or fnmatch.fnmatchcase(path, "*/" + n) for n in names)):
                oids.add(oid)
        if first_sha != tip:
            specs = [f":(glob)**/{n}" for n in names] + [".gitignore"]
            out = repo.git("log", "--first-parent", "--no-renames", "--raw", "--abbrev=40", "--no-color", "--format=", f"{first_sha}..{tip}", "--", *specs, lazy=False)
            for line in out.splitlines():
                if line.startswith(":"):
                    m = line.split("\t")[0].split()
                    if len(m) >= 5 and m[4][0] != "D" and set(m[3]) != {"0"} and m[1] != "120000" and m[1] != "160000":
                        oids.add(m[3])
    except Exception:
        return 0
    if not oids or len(oids) > PREFETCH_CAP:
        return 0
    repo.fetch_blobs(sorted(oids))
    return len(oids)
TIME_BUDGET_S = 900
# Version of the rules that turn a repository's history into claim lives. It is stored in every output and, like the
# grammar version, never mixed in one analysis. 2: a note cut to a pointer ends there; a claim that moves to another
# instruction file in the same commit is one life; living and deleted files share one cap; loose matches are dated.
# 3: a stale claim is true again only when what it names is back at the place the note names or where it was last found. Before,
# a version claim confirmed by a manifest in a subfolder never came back, and any edit of the note let a path that exists only
# somewhere else count as restored.
HISTORY_VERSION = "3"


@dataclass
class Life:
    claim: Claim
    lineage: "Lineage"  # the file the claim is in now; `origin` is the file it was first written in
    born_idx: int
    born_verdict: str
    born_reason: str
    state: str  # true | false | done
    hint: str | None = None
    watch: set[str] = field(default_factory=set)
    ever_true: bool = False
    event: str | None = None
    event_idx: int | None = None
    cochange: bool = False
    moved: bool = False
    false_idx: int | None = None
    repair: str | None = None
    repair_idx: int | None = None
    truncated: bool = False
    false_reason: str | None = None
    line_touch: list[int] = field(default_factory=list)  # chain indexes where the claim's source line was written or edited
    target_touch: list[int] = field(default_factory=list)  # chain indexes where a file the claim depends on changed
    touch_capped: bool = False
    end_idx: int | None = None  # where observation of the claim ends (removed from the note, became uncheckable, or HEAD)
    struct_touch: list[int] = field(default_factory=list)  # the subset of target_touch where something was deleted, added or renamed
    origin: "Lineage | None" = None
    moves: list = field(default_factory=list)  # (chain index, file) of every move to another instruction file in one commit
    carried: bool = False  # not new wording: the same claim left another instruction file in the commit that wrote it here
    removal_verdict: str | None = None  # what the check says at the commit that removed a true claim from the note
    loose_idx: int | None = None  # first commit after which a claim once matched exactly is found only elsewhere (suffix, base name, other manifest)
    prevalent: bool = False  # comparison documents only: the claim was already in the file when the observation window opened
    false_changes: list = field(default_factory=list)  # what the commit that made it false did to the watched paths (evidence for hand checks)


@dataclass
class Lineage:
    head_path: str
    versions: list[tuple[int, str, str]]  # (chain index, path at that commit, blob oid), oldest first
    truncated: bool
    claims_at: list[dict] = field(default_factory=list)  # per version: {key: Claim}
    current: dict = field(default_factory=dict)
    cur_path: str = ""
    alive: dict = field(default_factory=dict)  # key -> Life
    ever: set = field(default_factory=set)
    respawns: int = 0
    group: str = "agent"  # agent = instruction file, doc = README / CONTRIBUTING (comparison group)
    baseline: bool = False  # doc only: the first version is the one in effect when the window opened
    ended_sha: str | None = None  # the commit that deleted the file or cut it to a pointer
    end_kind: str | None = None  # deleted | link | cut_to_pointer
    mirror_of: str | None = None

    @property
    def fid(self) -> str:
        """File identity inside one repository: the path, plus the deleting commit for a file that is gone
        (the same path can be deleted and created again; each incarnation is its own file)."""
        return self.head_path if self.ended_sha is None else f"{self.head_path}#{self.ended_sha[:12]}"


MAX_HOPS = 20
LOOSE = frozenset({"suffix", "basename", "case", "other_makefile", "other_package", "other_manifest"})  # true, but not at the place the note names


def build_lineage(repo: Repo, head_path: str, idx: dict[str, int], shallow: set[str], rev: str = "HEAD") -> Lineage | None:
    """Every version of one file on the first-parent line up to `rev`, followed back through renames.

    `git log --follow` is not used: it also follows copies, so a CLAUDE.md copied from an AGENTS.md that lives on would
    inherit that file's history, and on a blob-less clone it downloads the contents of whole trees to look for them.
    """
    versions, cur, truncated, upto = [], head_path, False, rev
    for _ in range(MAX_HOPS):
        source = born = None
        commits = repo.log_changes([cur], rev=upto, renames=False)  # newest first
        for c in commits:
            ch = next((x for x in c["changes"] if x[1] == cur), None)
            if ch is None or ch[0] == "D" or c["sha"] not in idx:
                continue
            versions.append((idx[c["sha"]], cur, ch[3]))
            if ch[0] == "A":
                born = c["sha"]
                if born in shallow:
                    truncated = True
                else:
                    source = repo.rename_source(born, cur, ch[3])
                break
        if born is None and commits and commits[-1]["sha"] in shallow:
            truncated = True
        if source is None:
            break
        cur, upto = source, f"{born}^1"
    if not versions:
        return None
    versions.reverse()
    return Lineage(head_path, versions, truncated)


NO_BLOB = "0" * 40
MAX_COVER = 200
_ENDED_SPECS = [f":(glob,icase)**/{n}" for n in ("agents.md", "claude.md", "gemini.md", ".cursorrules", ".windsurfrules", ".clinerules")] + [
    ":(glob)**/.cursor/rules/**", ":(glob).github/instructions/**", ":(glob).github/copilot-instructions.md", ":(glob)**/.clinerules/*.md"]


def ended_instruction_files(repo: Repo, tip: str, idx: dict[str, int]) -> list[tuple[str, str, str]]:
    """Instruction files that were deleted on the default branch before `tip`: (path, deleting commit, deleted | link), newest first.

    Without these the study would only see files that survived to the day of the clone. Rename detection is off
    here, so a renamed file shows up as deleted too; the caller drops those that a followed file already covers.
    Symbolic links are not files of their own and are skipped; a regular file that is replaced by a link ends there.
    """
    out = repo.git("log", "--first-parent", "--no-renames", "--diff-filter=DT", "--raw", "--abbrev=40", "--no-color", "--format=%x01%H", tip, "--", *_ENDED_SPECS, lazy=False)
    found = []
    for chunk in out.split("\x01")[1:]:
        lines = chunk.splitlines()
        sha = lines[0].strip()
        if sha not in idx:
            continue
        for l in lines[1:]:
            if not l.startswith(":") or "\t" not in l:
                continue
            head, path = l.split("\t", 1)
            m = head.split()
            # deleted, or replaced by a symbolic link (the note then lives elsewhere and this file is over)
            if len(m) >= 5 and m[0] != ":120000" and classify(path) and (m[4][0] == "D" or (m[4][0] == "T" and m[1] == "120000")):
                found.append((path, sha, "deleted" if m[4][0] == "D" else "link"))
    return found


def end_at_pointer(lin: Lineage, size_of) -> str | None:
    """End a note at the commit that cut it below MIN_BYTES for good (often one line that names another file).

    Such a file is no longer a note, exactly as if it had been deleted; without this its whole history would drop out.
    Returns "cut" when the lineage was shortened, "stub" when the file never was a note, None when nothing changed.
    A file that is cut and later grows back is left alone: its claims end and return like any other edit.
    """
    real = [v for v in lin.versions if v[2] != NO_BLOB]
    j = len(real)
    while j and size_of(real[j - 1][2]) < MIN_BYTES:
        j -= 1
    if j == len(real):
        return None
    if j == 0:
        return "stub"
    i, path, _ = real[j]
    lin.versions = real[:j] + [(i, path, NO_BLOB)]
    lin.end_kind = "cut_to_pointer"
    return "cut"


DOC_FILES = ("README.md", "CONTRIBUTING.md", ".github/CONTRIBUTING.md", "docs/CONTRIBUTING.md")


def doc_files(tree: Tree) -> list[dict]:
    """The comparison documents of a repository at this commit: the root README and the contribution guide."""
    L = tree.listing
    want = {d.lower(): d for d in DOC_FILES}
    out = []
    for path, (mode, typ, oid) in L.entries.items():
        if path.lower() in want and typ == "blob" and mode != "120000":
            out.append({"path": path, "type": "README.md" if path.lower() == "readme.md" else "CONTRIBUTING.md", "oid": oid})
    out.sort(key=lambda f: f["path"].lower())
    seen, uniq = set(), []
    for f in out:  # one README and one contribution guide at most
        if f["type"] not in seen:
            seen.add(f["type"])
            uniq.append(f)
    return uniq


def analyse_history(meta: dict, repo_path=None, with_docs: bool = True, rev: str = "HEAD", with_ended: bool = True) -> dict:
    """rev: the commit treated as "now" (HEAD by default; the calibration uses an earlier snapshot).
    with_ended: also follow instruction files that were deleted before `rev`, up to their deletion."""
    name = meta["full_name"]
    t0 = time.monotonic()
    repo = Repo(repo_path or clone_dir(name))
    try:
        chain_meta = repo.first_parent_meta(rev)
    except Exception as e:
        return {"full_name": name, "error": str(e)[:200], "rows": []}
    chain = [(sha, t) for sha, t, _ in chain_meta]
    if not chain:
        return {"full_name": name, "error": "empty", "rows": []}
    idx = {sha: i for i, (sha, _) in enumerate(chain)}
    shallow = repo.shallow_commits()
    head_idx = len(chain) - 1
    tip = chain[-1][0]
    head_tree = Tree(repo, chain[-1][0], eager=True)
    ifs, if_stats = instruction_files(head_tree)

    lineages: list[Lineage] = []
    for f in ifs:
        lin = build_lineage(repo, f["path"], idx, shallow, tip)
        if lin:
            lineages.append(lin)
    # Instruction files that no longer exist at the tip: followed from their creation to the commit that deleted them,
    # where every claim still in them counts as removed. Leaving them out would keep only the files that survived.
    ended = {"found": 0, "followed": 0, "mirror": 0, "over_cap": 0, "renamed_into_a_file_not_followed": 0, "cut_to_pointer": 0, "always_a_stub": 0}
    if with_ended:
        gone = ended_instruction_files(repo, tip, idx)
        ended["found"] = len(gone)
        # living files that are not followed themselves (beyond the cap, or byte for byte the same as a followed one)
        cover = [x for x in (build_lineage(repo, p, idx, shallow, tip) for p in (if_stats.get("not_followed", [])[:MAX_COVER] if gone else [])) if x]

        def covered_by(lins: list[Lineage], path: str, i: int) -> bool:
            return any(lin.versions[-1][0] >= i and any(v[1] == path and v[0] < i for v in lin.versions) for lin in lins)

        for path, sha, how in gone:
            i = idx[sha]
            if i == 0:
                continue
            # a file that was renamed, not deleted: a followed file already has it under this name before commit i
            if covered_by(lineages, path, i):
                continue
            if covered_by(cover, path, i):
                ended["renamed_into_a_file_not_followed"] += 1
                continue
            if ended["followed"] >= MAX_FILES:
                ended["over_cap"] += 1
                continue
            lin = build_lineage(repo, path, idx, shallow, chain[i - 1][0])
            if lin:
                lin.versions.append((i, path, NO_BLOB))
                lin.ended_sha, lin.end_kind = sha, how
                lineages.append(lin)
                ended["followed"] += 1
    # Notes cut to a pointer or a stub end at that commit, whether or not the file was deleted later.
    blobs = repo.read_blobs([oid for lin in lineages for (_, _, oid) in lin.versions if oid != NO_BLOB])
    kept = []
    for lin in lineages:
        cut = end_at_pointer(lin, lambda oid: MIN_BYTES if blobs.get(oid) is None else len(blobs[oid]))
        if cut == "stub":
            ended["always_a_stub"] += 1
            continue
        if cut == "cut":
            if with_ended or lin.ended_sha:
                lin.ended_sha = chain[lin.versions[-1][0]][0]
                ended["cut_to_pointer"] += 1
            else:
                continue
        kept.append(lin)
    lineages = kept
    # Comparison group (grammar 1.0): README and CONTRIBUTING, observed over the same window as the instruction files.
    # The version in effect when the first instruction file appeared is the baseline; its claims are "prevalent".
    window_idx = min((lin.versions[0][0] for lin in lineages), default=None)
    if with_docs and window_idx is not None:
        for f in doc_files(head_tree):
            if f["path"] in if_stats.get("link_targets", ()):  # an instruction-file name links to it: not a comparison document
                continue
            lin = build_lineage(repo, f["path"], idx, shallow, tip)
            if not lin:
                continue
            before = [v for v in lin.versions if v[0] <= window_idx]
            after = [v for v in lin.versions if v[0] > window_idx]
            lin.versions = ([(window_idx, before[-1][1], before[-1][2])] if before else []) + after
            if not lin.versions:
                continue
            lin.group, lin.baseline = "doc", bool(before)
            lin.truncated = False  # the window, not the clone depth, decides where a comparison document starts
            lineages.append(lin)
    # all versions' text in one fetch
    blobs = repo.read_blobs([oid for lin in lineages for (_, _, oid) in lin.versions if oid != NO_BLOB])

    def text_of(oid: str) -> str:
        b = blobs.get(oid) if oid != NO_BLOB else None
        return b.decode("utf-8", errors="replace") if b else ""

    # A deleted file that was, when it was deleted, a second copy of another instruction file of the same repository
    # (the same note under two tools' names) is a mirror: recorded, not followed, exactly like mirrors at the tip.
    ended_files = []
    if any(x.ended_sha for x in lineages):
        from .head import norm_hash, sketch, sketch_jaccard

        for lin in [x for x in lineages if x.ended_sha]:
            end_i = lin.versions[-1][0]
            text = text_of(lin.versions[-2][2])
            nh, sk = norm_hash(text), sketch(text)
            for other in lineages:
                if other is lin or other.group != "agent" or other.mirror_of:
                    continue
                cur = [v for v in other.versions if v[0] < end_i and v[2] != NO_BLOB]
                if not cur or (other.ended_sha and other.versions[-1][0] < end_i):
                    continue
                t2 = text_of(cur[-1][2])
                if t2 and (norm_hash(t2) == nh or sketch_jaccard(sk, sketch(t2)) >= 0.8):
                    lin.mirror_of = other.fid
                    break
            ended_files.append({"repo": name, "path": lin.head_path, "fid": lin.fid, "ended_sha": lin.ended_sha, "end_kind": lin.end_kind, "ended_time": chain[end_i][1], "type": classify(lin.head_path),
                                "lines": text.count("\n") + 1 if text else 0, "norm_hash": nh, "sketch": sk, "mirror_of": lin.mirror_of})
        ended["mirror"] = sum(1 for x in lineages if x.mirror_of)
        lineages = [x for x in lineages if not x.mirror_of]
    for lin in lineages:
        for _, path, oid in lin.versions:
            lin.claims_at.append({c.key: c for c in extract(text_of(oid), path)})

    stats = {"log_calls": 0, "checks": 0, "listing_loads": 0, "candidate_commits": 0, "inconsistent": 0, "timeout": False, "prefetched": 0, "ended": ended, "moved_claims": 0,
             "check_seconds": {"path": 0.0, "command": 0.0, "version": 0.0}, "check_counts": {"path": 0, "command": 0, "version": 0}}
    if lineages:
        ctypes = {c.ctype for lin in lineages for cl in lin.claims_at for c in cl.values()}
        stats["prefetched"] = prefetch_manifests(repo, chain[min(lin.versions[0][0] for lin in lineages)][0], tip, ctypes)

    events: dict[int, dict] = {}
    heap: list[int] = []

    def ev(i: int) -> dict:
        if i not in events:
            events[i] = {"versions": [], "changes": []}
            heapq.heappush(heap, i)
        return events[i]

    for lin in lineages:
        for vi, (i, _, _) in enumerate(lin.versions):
            ev(i)["versions"].append((lin, vi))

    watched_exist: set[str] = set()
    watched_content: set[str] = set()
    watch_map: dict[str, set[int]] = {}  # path -> ids of lives
    lives: list[Life] = []
    gi_cache: dict[str, object] = {}

    def register(life: Life, watch: list[str], from_idx: int, new_exist: set, new_content: set) -> None:
        for w in watch:
            if not w:
                continue
            life.watch.add(w)
            watch_map.setdefault(w, set()).add(id(life))
            if life.claim.ctype in MANIFEST_TYPES:
                if w not in watched_content:
                    new_content.add(w)
            elif w not in watched_exist:
                new_exist.add(w)

    def add_logs(from_idx: int, new_exist: set, new_content: set) -> None:
        if from_idx >= head_idx:
            return
        rng = f"{chain[from_idx][0]}..{tip}"
        paths = sorted(new_exist | new_content)
        if not paths:
            return
        watched_exist.update(new_exist)
        watched_content.update(new_content)
        stats["log_calls"] += 1
        want_oids = []
        for c in repo.log_changes(paths, rev=rng, renames=False):
            if c["sha"] in idx:
                ev(idx[c["sha"]])["changes"] += c["changes"]
                want_oids += [x[3] for x in c["changes"] if x[0] != "D" and set(x[3]) != {"0"} and ((x[2] or x[1]) in new_content)]
        if want_oids:
            repo.fetch_blobs(want_oids)

    def affected(changes: list[tuple]) -> dict[int, set[str]]:
        """life id -> kinds of change ('gone', 'new', 'mod') touching one of its watch paths."""
        out: dict[int, set[str]] = {}
        for status, path, _, _ in changes:  # A, D, M or T: the logs of watched paths are read without rename detection
            marks = []
            if status in ("D", "T"):
                marks.append((path, "gone"))
            if status in ("A", "T"):
                marks.append((path, "new"))
            if status == "M":
                marks.append((path, "mod"))
            for p, kind in marks:
                q = p
                while q:
                    for lid in watch_map.get(q, ()):
                        out.setdefault(lid, set()).add(kind)
                    q = posixpath.dirname(q)
        return out

    def gitignore_for(tree: Tree):
        def get():
            e = tree.entry(".gitignore")
            key = e[2] if e else ""
            if key not in gi_cache:
                gi_cache[key] = load_gitignore(tree) if e else None
            return gi_cache[key]

        return get

    by_id: dict[int, Life] = {}
    while heap:
        i = heapq.heappop(heap)
        if time.monotonic() - t0 > TIME_BUDGET_S:
            stats["timeout"] = True
            break
        e = events[i]
        sha = chain[i][0]
        stats["candidate_commits"] += 1
        new_exist: set[str] = set()
        new_content: set[str] = set()
        removed: list[tuple[Lineage, tuple]] = []
        born: list[tuple[Lineage, Claim, bool]] = []
        version_lineages = set()
        for lin, vi in e["versions"]:
            new = lin.claims_at[vi]
            # always in the order of the file, never in that of a set, which differs from one process to the next
            removed += [(lin, k) for k in lin.current if k not in new]
            for k in [k for k in new if k in lin.current]:
                if k in lin.alive and new[k].ltext != lin.current[k].ltext:
                    lin.alive[k].line_touch.append(i)
            born += [(lin, new[k], vi == 0 and lin.truncated) for k in new if k not in lin.current]
            lin.current, lin.cur_path = new, lin.versions[vi][1]
            version_lineages.add(id(lin))
        # A commit with new claims gets its full listing once (cheaper than one lookup per claim);
        # any other commit only looks up the watched paths of the claims it may have changed.
        aff = affected(e["changes"])
        tree = Tree(repo, sha, eager=bool(born))
        gi = gitignore_for(tree)
        if not born:
            pre: set[str] = set()
            for lid in aff:
                if lid in by_id and by_id[lid].state != "done":
                    pre |= by_id[lid].watch
            for lin in lineages:
                if id(lin) in version_lineages:
                    for life in lin.alive.values():
                        pre |= life.watch
            tree.prime(sorted(pre))

        def run(life: Life, fuzzy: bool):
            stats["checks"] += 1
            kind = "path" if life.claim.ctype == "path" else "version" if life.claim.ctype == "version" else "command"
            tc = time.perf_counter()
            try:
                return check(life.claim, tree, life.lineage.cur_path, gi, fuzzy=fuzzy, anchored=life.ever_true, hint=life.hint)
            except FetchFailed:
                raise
            except Exception as ex:  # a malformed manifest must not stop the repository
                from .check import Verdict

                return Verdict("nc", f"checker_error:{type(ex).__name__}")
            finally:  # what one check costs, including any file it had to load: the cost side of the policy replay
                stats["check_seconds"][kind] += time.perf_counter() - tc
                stats["check_counts"][kind] += 1

        # A claim that leaves one instruction file and appears in another in the same commit was moved, not removed and
        # written anew: the same life goes on in the other file (the first one, in the order of the file list). Claims that say exactly
        # the same, working directory included, are paired first, so that no other claim about the same target takes their place.
        left = {k[:2] for lin, k in removed if lin.group == "agent"}
        for exactly, (lin, key) in [(x, r) for x in (True, False) for r in list(removed)]:
            life = lin.alive.get(key)
            if life is None or lin.group != "agent":
                continue
            to = next((b for b in born if b[0] is not lin and b[0].group == "agent" and (b[1].key == key if exactly else b[1].key[:2] == key[:2])), None)
            if to is None:
                continue
            born.remove(to)
            removed.remove((lin, key))
            del lin.alive[key]
            life.claim, life.lineage = to[1], to[0]
            life.moves.append((i, to[0].fid))
            life.line_touch.append(i)
            to[0].alive[to[1].key] = life
            to[0].ever.add(to[1].key)
            stats["moved_claims"] += 1

        # removals from the note
        for lin, key in removed:
            life = lin.alive.pop(key, None)
            if life is None:
                continue
            life.moved = any(k[:2] == key[:2] for other in lineages if other is not lin and other.group == lin.group for k in other.current)
            if life.state == "true":
                v = run(life, True)
                life.event, life.event_idx, life.removal_verdict = "removed_true", i, v.verdict
                life.cochange = v.verdict == "false"
            elif life.state == "false":
                # still said in another instruction file of the repository: this copy is gone, the wrong statement is not
                life.repair, life.repair_idx = "merged" if life.moved else "removed", i
            life.state, life.end_idx = "done", i

        # births
        for lin, claim, trunc in born:
            if claim.key in lin.ever:
                lin.respawns += 1
                continue
            lin.ever.add(claim.key)
            life = Life(claim, lin, i, "", "", "done", truncated=trunc, line_touch=[i], origin=lin, carried=lin.group == "agent" and claim.key[:2] in left)
            life.prevalent = lin.group == "doc" and lin.baseline and i == lin.versions[0][0]
            v = run(life, True)
            life.born_verdict, life.born_reason = v.verdict, v.reason
            lives.append(life)
            by_id[id(life)] = life
            if v.verdict == "true":
                life.state, life.hint, life.ever_true = "true", v.resolved, True
            elif v.verdict == "false":
                life.state, life.false_idx, life.false_reason = "false", i, v.reason
            if life.state != "done":
                lin.alive[claim.key] = life
                register(life, v.watch + ([v.resolved] if v.resolved else []), i, new_exist, new_content)

        # re-evaluate what this commit may have changed
        todo: dict[int, bool] = {}
        for lid, kinds in aff.items():
            life = by_id.get(lid)
            if life is None or life.state == "done" or life.born_idx == i:
                continue
            if len(life.target_touch) < MAX_TOUCHES:
                life.target_touch.append(i)
                if kinds & {"gone", "new"}:
                    life.struct_touch.append(i)
            else:
                life.touch_capped = True
            content = life.claim.ctype in MANIFEST_TYPES
            if life.state == "true" and (kinds & ({"gone", "mod", "new"} if content else {"gone"})):
                todo[lid] = True
            elif life.state == "false" and (kinds & ({"new", "mod", "gone"} if content else {"new"})):
                todo[lid] = False
        for lin in lineages:
            if id(lin) in version_lineages:
                for life in lin.alive.values():
                    if life.born_idx != i:
                        todo[id(life)] = life.state == "true"
        for lid, fuzzy in todo.items():
            life = by_id[lid]
            v = run(life, fuzzy)
            if life.state == "true":
                if v.verdict == "true":
                    if life.loose_idx is None and life.born_reason == "exact" and v.reason in LOOSE:
                        life.loose_idx = i
                    if v.resolved != life.hint:
                        life.hint = v.resolved
                    register(life, v.watch + ([v.resolved] if v.resolved else []), i, new_exist, new_content)
                elif v.verdict == "false":
                    life.event, life.event_idx, life.state, life.false_idx, life.false_reason = "became_false", i, "false", i, v.reason
                    w = life.watch
                    life.false_changes = [(st, pa, np_) for st, pa, np_, _ in e["changes"]
                                          if any(q == x or q.startswith(x + "/") for q in (pa, np_ or pa) for x in w)][:8]
                    register(life, v.watch, i, new_exist, new_content)
                else:
                    life.event, life.event_idx, life.state, life.end_idx = "censored_nc", i, "done", i
                    life.false_reason = v.reason
                    life.lineage.alive.pop(life.claim.key, None)
            elif life.state == "false" and v.verdict != "true":
                if life.moves and life.moves[-1][0] == i:  # in its new file the claim may resolve against other places
                    register(life, v.watch, i, new_exist, new_content)
            elif life.state == "false":
                life.repair, life.repair_idx, life.state, life.end_idx = "target_restored", i, "done", i
                life.lineage.alive.pop(life.claim.key, None)
        stats["listing_loads"] += tree.listing_loads
        add_logs(i, new_exist, new_content)

    # direct evaluation at HEAD as a self-check of the incremental walk
    head_gi = load_gitignore(head_tree)
    rows = []
    for life in lives:
        head_direct = head_reason = None
        if life.state in ("true", "false") and not stats["timeout"]:
            try:
                hv = check(life.claim, head_tree, life.lineage.cur_path, head_gi, fuzzy=life.state == "true", anchored=life.ever_true, hint=life.hint if life.state == "false" else None)
                head_direct, head_reason = hv.verdict, hv.reason
            except FetchFailed:
                raise
            except Exception:
                head_direct = "nc"
            if (life.state == "true") != (head_direct == "true"):
                stats["inconsistent"] += 1
        if life.state == "true":
            life.event, life.event_idx = "still_true", head_idx
        if life.state == "false" and life.repair is None:
            life.repair, life.repair_idx = "still_false", head_idx
        c = life.claim
        tb = chain[life.born_idx][1]
        lin, now = life.origin, life.lineage

        def days(a: int | None, b: int | None) -> float | None:
            return None if a is None or b is None else round(max(0, chain[b][1] - chain[a][1]) / 86400, 3)

        rows.append(
            {
                "repo": name, "band": meta.get("band"), "language": meta.get("language"), "stars": meta.get("stars"), "gv": GRAMMAR_VERSION, "hv": HISTORY_VERSION,
                "group": lin.group, "prevalent": life.prevalent,
                "file": lin.head_path, "fid": lin.fid, "file_ended": lin.ended_sha is not None,  # the file it was written in
                "moves": life.moves, "carried": life.carried, "last_fid": now.fid, "last_file_ended": now.ended_sha is not None,  # the file it was in at the end
                "removed_with_file": now.ended_sha is not None and life.end_idx == now.versions[-1][0], "end_kind": now.end_kind,
                "file_type": classify(lin.head_path) if lin.group == "agent" else ("README.md" if lin.head_path.lower() == "readme.md" else "CONTRIBUTING.md"),
                "ctype": c.ctype, "subtype": c.subtype,
                "target": c.target, "attrs": c.attrs, "line": c.line, "span": c.span,
                "born_sha": chain[life.born_idx][0], "born_time": tb, "born_verdict": life.born_verdict, "born_reason": life.born_reason,
                "truncated": life.truncated,
                "event": life.event, "event_sha": chain[life.event_idx][0] if life.event_idx is not None else None,
                "event_days": days(life.born_idx, life.event_idx), "cochange": life.cochange, "removal_verdict": life.removal_verdict, "moved": life.moved,
                "false_sha": chain[life.false_idx][0] if life.false_idx is not None else None, "false_reason": life.false_reason,
                "repair": life.repair, "repair_sha": chain[life.repair_idx][0] if life.repair_idx is not None else None,
                "repair_days": days(life.false_idx, life.repair_idx),
                "loose_idx": life.loose_idx, "loose_days": days(life.born_idx, life.loose_idx), "head_reason": head_reason,
                "head_direct": head_direct, "observed_days": days(life.born_idx, head_idx),
                "born_idx": life.born_idx, "false_idx": life.false_idx, "repair_idx": life.repair_idx,
                "end_idx": life.end_idx if life.end_idx is not None else head_idx, "head_idx": head_idx,
                "line_touch": life.line_touch, "target_touch": life.target_touch, "struct_touch": life.struct_touch, "touch_capped": life.touch_capped,
                "false_changes": life.false_changes, "ltext": c.ltext[:200],
            }
        )
    from .head import print_of

    file_rows = [
        {
            "repo": name, "file": lin.head_path, "fid": lin.fid, "ended_sha": lin.ended_sha, "end_kind": lin.end_kind, "group": lin.group, "baseline": lin.baseline, "n_versions": len(lin.versions),
            "truncated": lin.truncated, "respawns": lin.respawns,
            "first_time": chain[lin.versions[0][0]][1], "last_time": chain[lin.versions[-1][0]][1],
            "age_days": round((chain[lin.versions[-1][0] if lin.ended_sha else -1][1] - chain[lin.versions[0][0]][1]) / 86400, 1),
            "commits_since_first": (lin.versions[-1][0] if lin.ended_sha else head_idx) - lin.versions[0][0], "version_idx": [v[0] for v in lin.versions], "head_idx": head_idx,
            **(print_of(text_of(lin.versions[-1][2])) if lin.group == "doc" else {}),  # so that the copy rule reaches the documents of a repository whose notes have all ended
        }
        for lin in lineages
    ]
    first = min((lin.versions[0][0] for lin in lineages), default=head_idx)
    chain_out = {"offset": first, "times": [t for _, t in chain[first:]], "trace": [f for _, _, f in chain_meta[first:]]}
    # one line of evidence per event for the hand checks: what the commit that made the claim false says it did
    shas = sorted({r["false_sha"] for r in rows if r["event"] == "became_false" and r["false_sha"]})
    subjects: dict[str, str] = {}
    for k in range(0, len(shas), 200):
        try:
            for line in repo.git("show", "-s", "--format=%H%x00%s", *shas[k : k + 200], lazy=False).splitlines():
                sha, _, subj = line.partition("\x00")
                subjects[sha] = subj[:160]
        except Exception:
            pass
    for r in rows:
        if r["event"] == "became_false":
            r["false_subject"] = subjects.get(r["false_sha"])
    stats["check_seconds"] = {k: round(v, 4) for k, v in stats["check_seconds"].items()}
    return {"full_name": name, "hv": HISTORY_VERSION, "rows": rows, "files": file_rows, "ended_files": ended_files, "stats": stats, "seconds": round(time.monotonic() - t0, 1),
            "n_first_parent": len(chain), "shallow": bool(shallow), "chain": chain_out, "head": chain[-1][0]}
