"""Planted truth: synthetic repositories with a known answer, run through the whole pipeline.

Each synthetic repository is a real git history (written with `git fast-import`): notes that make path, command and
version claims, targets that disappear at known times, notes corrected in the same commit or left stale, later repairs,
claims removed while true, claims added late, renamed and deleted notes, merge commits, shallow clones. The generator
draws every time from hazards that are written down in a Plan. The histories then go through the same code as a studied
repository: clone, head, history, replay, study. Only the download is replaced by a local clone.

    python -m ntr.planted make  PLAN RUN [SEED] [REPOS]    build and process one data set as data/stream/RUN
    python -m ntr.planted check RUN                        compare every claim and every replay number with the truth
    python -m ntr.planted report                           many data sets of every plan, judged by the rules in planted_report.py

This module knows nothing of how the pipeline decides. The truth is a table of times; `oracle` walks over every use.
"""

from __future__ import annotations

import json
import math
import os
import random
import shutil
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .gitrepo import cut_at
from .paths import DATA_DIR, WORKERS

DAY = 86400.0
MONTH = 30.44 * DAY
ts = lambda y, m, d: datetime(y, m, d, tzinfo=timezone.utc).timestamp()
OPEN, CLOSE = ts(2025, 6, 1), ts(2026, 12, 24)
QUARTERS = [(f"{y}Q{q}", ts(y, 3 * q - 2, 1), ts(y + (q == 4), (3 * q) % 12 + 1, 1)) for y in (2025, 2026) for q in (1, 2, 3, 4)]
TRUTH = DATA_DIR / "planted"
NAMES = ["React", "Next.js", "Vue", "Nuxt", "Svelte", "TypeScript", "Tailwind CSS", "Vite", "Vitest", "Jest", "Express", "Electron", "Astro", "Expo", "ESLint", "Prisma", "Zod", "Webpack", "Storybook", "Bootstrap"]
PACKAGE = {"Next.js": "next", "Tailwind CSS": "tailwindcss"}


@dataclass(frozen=True)
class Plan:
    """Hazards are per 100 claim-months. `breaking` counts every change that would make the claim false, corrected at once or not."""

    breaking: dict = field(default_factory=lambda: {"path": 1.0, "command": 1.0, "version": 10.0})
    early: float = 2.5  # hazard of the first 30 days divided by the later hazard
    left: float = 0.5  # share of breaking changes that leave the note stale
    left_by_quarter: dict = field(default_factory=dict)  # overrides `left` in some quarters: a planted calendar trend
    left_young: float | None = None  # overrides `left` for claims younger than 30 days: an age effect without any calendar effect
    doc: float = 1.0  # hazard in README.md divided by the hazard in the note
    repair: dict = field(default_factory=lambda: {"path": 20.0, "command": 20.0, "version": 20.0})
    removal: float = 2.0
    spread: float = 0.4  # standard deviation of the log of a repository's own factor on every breaking hazard
    cut_clones: float = 0.15  # share of repositories cloned with a date limit, as large ones are
    young: bool = True  # claims keep being added, so claims at risk in late quarters are a mix of old and new


PLANS = {
    "effects": Plan(repair={"path": 20.0, "command": 40.0, "version": 20.0}, doc=2.0, breaking={"path": 1.5, "command": 1.5, "version": 15.0}, cut_clones=0.0),
    "nothing": Plan(breaking={"path": 2.0, "command": 2.0, "version": 2.0}, early=1.0),
    "flat share": Plan(breaking={"path": 2.0, "command": 2.0, "version": 10.0}),
    "falling share": Plan(breaking={"path": 2.0, "command": 2.0, "version": 10.0}, left=0.65, left_by_quarter={"2026Q1": 0.55, "2026Q2": 0.4, "2026Q3": 0.3, "2026Q4": 0.15}),
    "age effect only": Plan(breaking={"path": 2.0, "command": 2.0, "version": 10.0}, left=0.35, left_young=0.8),
}


def quarter(t: float) -> str:
    return next(n for n, a, b in QUARTERS if a <= t < b)


def draw_time(rng: random.Random, born: float, per100: float, early: float) -> float:
    """A time from a hazard that is `early` times higher in the first 30 days."""
    need, slow = rng.expovariate(1.0), per100 / 100 / MONTH
    first = slow * early * 30 * DAY
    return born + need / (slow * early) if need < first else born + 30 * DAY + (need - first) / slow


class Synthetic:
    """One repository: draws the truth, then writes it as a git history."""

    def __init__(self, plan: Plan, seed: str, name: str):
        self.rng, self.plan, self.name = random.Random(seed), plan, name
        r = self.rng
        self.words = ["".join(r.choice("bdfglmnprstvz") + r.choice("aeiou") for _ in range(r.randint(2, 4))) for _ in range(400)]
        # Three English words that this alphabet can spell carry meaning for the grammar ("todo" and "future" mark a line as not a
        # statement). A note that says "todo" is rightly not counted, so the generator must not write it by accident beside a claim.
        self.words = ["lido" if w in ("todo", "future", "pipeline") else w for w in self.words]
        self.start = r.uniform(OPEN, CLOSE - 45 * DAY)  # the first note; repositories enter all through the window
        self.factor = math.exp(r.gauss(0, plan.spread) - plan.spread**2 / 2)
        self.actions: list[tuple[float, str, dict]] = []  # (time, what, claim or data)
        self.claims: list[dict] = []
        self.shallow = r.random() < plan.cut_clones
        self.source = "cohort" if r.random() < 0.5 else "fresh"
        fate = r.random()
        later = r.uniform(self.start + 30 * DAY, CLOSE)
        self.ends = later if fate < 0.08 else None  # the note is deleted
        self.renamed = later if fate > 0.90 else None  # the note gets another name
        self.first_name, self.second_name = "AGENTS.md", "CLAUDE.md"
        self._claims()

    def _word(self, n: int) -> str:
        return " ".join(self.rng.choice(self.words) for _ in range(n))

    def _claims(self) -> None:
        r, free = self.rng, NAMES[:]
        r.shuffle(free)
        for group, scale in (("agent", 1.0), ("doc", 0.5)):
            for kind, at_start, per_month in (("path", 14, 2.0), ("command", 5, 0.7), ("version", 5, 0.35)):
                n0 = max(1, round(r.lognormvariate(math.log(at_start * scale), 0.5)))
                born = [self.start] * (n0 if group == "agent" else 0)  # README claims are only written after the window opened
                t = self.start
                while self.plan.young and (t := t + r.expovariate(per_month * scale * (3 if group == "doc" else 1) / MONTH)) < CLOSE:
                    born.append(t)
                for b in born:
                    if kind == "version":
                        if not free:
                            continue
                        name, major = free.pop(), r.randint(2, 30)
                        c = {"name": name, "major": major, "target": f"{PACKAGE.get(name, name.lower())}@{major}"}
                    elif kind == "command":
                        c = {"target": f"{r.choice(self.words)}-{len(self.claims)}"}
                    else:
                        c = {"target": f"src/{r.choice(self.words)}/{r.choice(self.words)}{len(self.claims)}.ts"}
                    self.claims.append(c | {"group": group, "kind": kind, "born": b, "text": self._word(4)})
        for c in self.claims:
            self._fate(c)

    def _fate(self, c: dict) -> None:
        """Draw what happens to one claim. Times beyond the end of the data simply do not happen."""
        r, p = self.rng, self.plan
        stop = self.ends if self.ends and c["group"] == "agent" else CLOSE
        c |= {"event": "still_true", "event_t": None, "repair": None, "repair_t": None}
        if c["born"] >= stop:
            c["event"] = "never written"
            return
        self.actions.append((c["born"], "write", c))
        breaks = draw_time(r, c["born"], p.breaking[c["kind"]] * self.factor * (p.doc if c["group"] == "doc" else 1.0), p.early)
        leaves = c["born"] + r.expovariate(p.removal / 100 / MONTH)
        first = min(breaks, leaves)
        last = min(first, stop)
        t = c["born"]
        while (t := t + r.expovariate(0.15 / MONTH)) < last:  # the target is edited, or the claim's line is reworded
            self.actions.append((t, "edit target" if r.random() < 0.6 else "reword", c))
        if first >= stop:
            if stop < CLOSE:
                c |= {"event": "removed_true", "event_t": stop}
            return
        if leaves < breaks:
            self.actions.append((leaves, "drop", c))
            c |= {"event": "removed_true", "event_t": leaves}
            return
        young = breaks - c["born"] < 30 * DAY
        share = p.left_young if young and p.left_young is not None else p.left_by_quarter.get(quarter(breaks), p.left)
        if r.random() >= share:
            self.actions.append((breaks, "break and correct", c))
            c |= {"event": "corrected", "event_t": breaks}
            return
        self.actions.append((breaks, "break", c))
        c |= {"event": "became_false", "event_t": breaks, "repair": "still_false"}
        fixed = breaks + r.expovariate(p.repair[c["kind"]] / 100 / MONTH)
        if fixed < stop:
            back = r.random() < 0.2
            self.actions.append((fixed, "restore" if back else "drop", c))
            c |= {"repair": "target_restored" if back else "removed", "repair_t": fixed}
        elif stop < CLOSE:
            c |= {"repair": "removed", "repair_t": stop}

    # ---- the git history
    def write(self, dest: Path) -> dict:
        r = self.rng
        acts = list(self.actions)
        pace = min(r.lognormvariate(math.log(0.8), 0.8), 500 * DAY / (CLOSE - self.start)) / DAY  # commits that have nothing to do with any claim
        t = self.start
        while (t := t + r.expovariate(pace)) < CLOSE:
            acts.append((t, "other", {}))
        for at, what in ((self.ends, "end note"), (self.renamed, "rename note")):
            if at:
                acts.append((at, what, {}))
        order = {"end note": 0}
        acts.sort(key=lambda a: (int(a[0]), order.get(a[1], 1)))
        shown: dict[str, list[dict]] = {"agent": [], "doc": []}
        note, have, targets, scripts, deps = self.first_name, False, {}, {"start": "x"}, {}
        intro = {g: "\n".join(self._word(9) for _ in range(5)) for g in shown}
        out: list[bytes] = []
        commits: list[dict] = []
        mark = 0

        def text(group: str) -> str:
            lines = []
            for c in shown[group]:
                lead = {"path": f"`{c['target']}`:", "command": f"`npm run {c['target']}`:", "version": f"{c.get('name')} {c.get('major')},"}[c["kind"]]
                lines.append(f"- {lead} {c['text']}")
            return f"# {self.words[0]}\n\n{intro[group]}\n\n" + "\n".join(lines) + "\n"

        def package() -> str:
            return json.dumps({"name": self.words[1], "scripts": scripts, "dependencies": {k: f"^{v}.2.0" for k, v in deps.items()}}, indent=1) + "\n"

        def commit(when: float, files: dict[str, str | None], touched: set[int], info: dict, agent: bool) -> None:
            nonlocal mark
            tip = mark
            branch = r.random() < 0.2 and tip
            for side in ((True, False) if branch else (False,)):  # the change is made on a branch and merged: only the merge is on the main line
                mark += 1
                at = int(when) if not side else int(when - r.uniform(0, 1) * min(DAY, max(0.0, when - commits[-1]["t"])))
                msg = b"change" + (b"\n\nCo-authored-by: Claude <agent@example.invalid>" if agent else b"")
                ref = b"refs/heads/side" if side else b"refs/heads/main"
                out.append(b"commit %s\nmark :%d\ncommitter t <t@example.invalid> %d +0000\ndata %d\n%s\n" % (ref, mark, at, len(msg), msg))
                if tip:
                    out.append(b"from :%d\n" % tip)
                if branch and not side:
                    out.append(b"merge :%d\n" % (mark - 1))
                for path, body in files.items():
                    if body is None:
                        out.append(b"D %s\n" % path.encode())
                    else:
                        b = body.encode()
                        out.append(b"M 100644 inline %s\ndata %d\n%s\n" % (path.encode(), len(b), b))
                out.append(b"\n")
            commits.append({"t": int(when), "agent": agent, "touched": touched} | info)

        # the targets of every claim exist before the note does, or from the commit that writes a later claim
        begin = {"README.md": text("doc")}
        born_now = [c for t0, what, c in acts if what == "write" and c["born"] == self.start]

        def create(c: dict, files: dict) -> None:
            if c["kind"] == "path":
                targets[c["target"]] = 1
                files[c["target"]] = f"1 {c['text']}\n"
            elif c["kind"] == "command":
                scripts[c["target"]] = "x"
                files["package.json"] = package()
            else:
                deps[c["target"].rsplit("@", 1)[0]] = c["major"]
                files["package.json"] = package()

        for c in born_now:
            create(c, begin)
        begin["package.json"] = package()
        commit(self.start - 10 * DAY, begin, set(), {}, False)
        i = 0
        while i < len(acts):
            when = int(acts[i][0])
            j = i
            while j < len(acts) and int(acts[j][0]) == when:
                j += 1
            files: dict[str, str | None] = {}
            manifest = False
            edited: set[str] = set()
            path_content, path_struct, line = set(), set(), set()
            for _, what, c in acts[i:j]:
                g, k = c.get("group"), c.get("kind")
                if what == "write":
                    if c["born"] != self.start:
                        create(c, files)
                        manifest |= k != "path"
                    shown[g].append(c)
                    edited.add(g)
                elif what == "other":
                    files[f"log/{self.rng.choice(self.words)}.txt"] = f"{when}\n"
                elif what == "reword":
                    c["text"] = self._word(4)
                    line.add(id(c))
                    edited.add(g)
                elif what == "edit target":
                    if k == "path":
                        targets[c["target"]] += 1
                        files[c["target"]] = f"{targets[c['target']]} {c['target']}\n"
                        path_content.add(id(c))
                    else:
                        scripts["start"] = f"x{when}"
                        files["package.json"] = package()
                        manifest = True
                elif what in ("break", "break and correct"):
                    if k == "path":
                        files[c["target"]] = None
                        path_struct.add(id(c))
                    else:
                        if k == "command":
                            scripts.pop(c["target"])
                        else:
                            deps[c["target"].rsplit("@", 1)[0]] += 1
                        files["package.json"] = package()
                        manifest = True
                    if what == "break and correct":
                        shown[g].remove(c)
                        edited.add(g)
                elif what == "drop":
                    shown[g].remove(c)
                    edited.add(g)
                elif what == "restore":
                    if k == "path":
                        files[c["target"]] = "again\n"
                        path_struct.add(id(c))
                    else:
                        if k == "command":
                            scripts[c["target"]] = "x"
                        else:
                            deps[c["target"].rsplit("@", 1)[0]] -= 1
                        files["package.json"] = package()
                        manifest = True
                elif what == "end note":
                    files[note] = None
                    shown["agent"], have = [], False
                elif what == "rename note" and have:
                    files[note] = None
                    note = self.second_name
                    files[note] = text("agent")
            if manifest:
                files["package.json"] = package()
            if "agent" in edited:
                files[note], have = text("agent"), True
            elif files.get(note):
                files[note] = text("agent")
            if "doc" in edited:
                files["README.md"] = text("doc")
            if files:
                commit(when, files, path_content | path_struct, {"struct": path_struct, "manifest": manifest, "note": {"agent": note in files, "doc": "README.md" in files}, "line": line}, r.random() < 0.3)
            i = j
        out.append(b"done\n")
        env = {"PATH": os.environ["PATH"], "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "HOME": "/nonexistent"}
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(dest)], check=True, env=env)
        subprocess.run(["git", "fast-import", "--quiet", "--done"], cwd=dest, input=b"".join(out), check=True, env=env)
        subprocess.run(["git", "config", "uploadpack.allowFilter", "true"], cwd=dest, check=True, env=env)
        return self.truth(commits)

    def truth(self, commits: list[dict]) -> dict:
        """The answer, as plain data: one row per claim, and the replay numbers found by walking over every use."""
        rows = [{k: c[k] for k in ("group", "kind", "target", "born", "event", "event_t", "repair", "repair_t")} for c in self.claims if c["event"] != "never written"]
        return {"repo": self.name, "start": self.start, "source": self.source, "shallow": self.shallow, "ends": self.ends, "renamed": self.renamed, "claims": rows, "commits": len(commits),
                "replay": oracle([c for c in self.claims if c["event"] != "never written"], commits)}


def oracle(claims: list[dict], commits: list[dict]) -> dict:
    """Uses, stale uses, and for each policy [caught, false alarms, checks], from PROTOCOL.md section 7.4, one use at a time."""
    times = [c["t"] for c in commits]
    out: dict = {}
    for c in claims:
        after = times.index(int(c["born"])) + 1
        end = c["repair_t"] if c["event"] == "became_false" else c["event_t"]
        if after >= len(times) or (end is not None and times[after] >= int(end)):
            continue  # a claim that was never in the note at a later commit has no use and is in no table
        cell = out.setdefault(f"{c['group']}/{c['kind']}", {"uses": 0, "stale": 0, "policies": {}})
        P = cell["policies"]

        def add(name: str, i: int, v: int = 1) -> None:
            P.setdefault(name, [0, 0, 0])[i] += v

        born = times.index(int(c["born"]))
        false_from = int(c["event_t"]) if c["event"] == "became_false" else None
        over = c["repair_t"] if c["event"] == "became_false" else c["event_t"]
        written, known, last_check = commits[born]["t"], {}, {d: commits[born]["t"] for d in (7, 30, 90)}
        touched = struct = False
        pending = {"trigger+check": False, "trigger-struct+check": False}
        for d in (10, 50, 200):
            if born % d == 0:
                add(f"every-{d}-commits", 2)
        grid = {d: -(-commits[born]["t"] // int(d * DAY)) * int(d * DAY) for d in (1, 7, 30)}  # the next scheduled moment
        for i in range(born + 1, len(commits)):
            k = commits[i]
            if over is not None and k["t"] >= int(over):
                break
            stale = false_from is not None and k["t"] >= false_from
            hit = id(c) in k["touched"] if c["kind"] == "path" else k["manifest"]
            hard = id(c) in k["struct"] if c["kind"] == "path" else k["manifest"]
            if id(c) in k["line"]:
                written, touched, struct = k["t"], False, False
            else:
                touched, struct = touched or hit, struct or hard
            cell["uses"] += 1
            cell["stale"] += stale
            flags = {f"age>{d}d": k["t"] - written > d * DAY for d in (7, 30, 90, 180)} | {"touched": touched, "touched-struct": struct}
            for name, on in flags.items():
                if on:
                    add(name, 0 if stale else 1)
            add("check-at-use", 2)
            if stale:
                add("check-at-use", 0)
            for d in (10, 50, 200):
                if i % d == 0:
                    add(f"every-{d}-commits", 2)
                    known[f"c{d}"] = stale
                if stale and known.get(f"c{d}"):
                    add(f"every-{d}-commits", 0)
            for d in (1, 7, 30):
                while grid[d] <= k["t"]:  # scheduled moments since the last use; each sees the state the latest commit before it left
                    add(f"every-{d}-days", 2)
                    known[f"d{d}"] = stale if grid[d] == k["t"] else false_from is not None and commits[i - 1]["t"] >= false_from
                    grid[d] += int(d * DAY)
                if stale and known.get(f"d{d}"):
                    add(f"every-{d}-days", 0)
            for d in (7, 30, 90):
                if k["t"] > last_check[d] + d * DAY:
                    last_check[d] = k["t"]
                    known[f"t{d}"] = stale
                    add(f"ttl-{d}d", 2)
                if stale and known.get(f"t{d}"):
                    add(f"ttl-{d}d", 0)
            for name, on in (("trigger+check", hit), ("trigger-struct+check", hard)):
                if on or k["note"][c["group"]]:  # the first use after a change is the changing commit itself: a use sees the state it leaves
                    known[name] = stale
                    add(name, 2)
                if stale and known.get(name):
                    add(name, 0)
    return out


# ---- through the pipeline
def local_clone(src: Path):
    def guarded_clone(full_name: str, dest: Path, branch: str | None, shallow_since: str | None):
        args = ["git", "-c", "protocol.file.allow=always", "clone", "--bare", "--single-branch", "--no-tags", "--quiet", "--branch", "main"]
        if shallow_since:
            args.append(cut_at(shallow_since))
        p = subprocess.run(args + [f"file://{src / full_name.replace('/', '__')}.git", str(dest)], capture_output=True, text=True)
        return p.returncode == 0, p.stderr[-300:], 0.0
    return guarded_clone


def one(job: tuple) -> dict:
    plan, seed, i, run = job
    from . import stream

    name = f"planted/{run}-{i:04d}"
    src = DATA_DIR / "scratch" / "planted-src" / run
    src.mkdir(parents=True, exist_ok=True)
    dest = src / (name.replace("/", "__") + ".git")
    if dest.exists():
        shutil.rmtree(dest)
    s = Synthetic(plan, f"{seed}/{i}", name)
    truth = s.write(dest)
    stream.SCRATCH = DATA_DIR / "scratch" / "planted-clones"
    stream.guarded_clone = local_clone(src)
    scan = datetime.fromtimestamp(min(CLOSE, max(s.start + 5 * DAY, ts(2026, 3, 26))), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    meta = {"full_name": name, "source": s.source, "branch": "main", "size_kb": 100, "stars": random.Random(name).choice([3, 80, 900, 20000]), "language": "TypeScript"}
    if s.source == "cohort":
        meta["scanned_at"], meta["gd"] = scan, {"scanned_at": scan}
    if s.shallow:
        meta["shallow_since"] = datetime.fromtimestamp(s.start - 2 * DAY, timezone.utc).strftime("%Y-%m-%d")
    st = stream.process(meta, run, False)
    shutil.rmtree(dest)
    return truth | {"error": st.get("error") or st.get("history_error")}


def make(plan: Plan, run: str, seed: int = 1, repos: int = 150, workers: int = WORKERS) -> dict:
    out = DATA_DIR / "stream" / run / "repos"
    assert "planted" in run
    if out.exists():
        shutil.rmtree(out)
    jobs = [(plan, seed, i, run) for i in range(repos)]
    if workers > 1:
        with ProcessPoolExecutor(workers) as ex:
            truth = list(ex.map(one, jobs, chunksize=4))
    else:
        truth = [one(j) for j in jobs]
    TRUTH.mkdir(parents=True, exist_ok=True)
    obj = {"plan": asdict(plan), "seed": seed, "repositories": truth}
    (TRUTH / f"{run}.json").write_text(json.dumps(obj))
    return obj


def compare(run: str) -> dict:
    """Every claim of the truth against the pipeline's record of it: same life, same times."""
    import gzip

    T = json.loads((TRUTH / f"{run}.json").read_text())
    n = {"claims planted": 0, "claims found": 0, "claims the pipeline found that were not planted": 0, "same outcome and same times": 0}
    wrong: list = []
    for t in T["repositories"]:
        d = json.load(gzip.open(DATA_DIR / "stream" / run / "repos" / (t["repo"].replace("/", "__") + ".json.gz")))
        if t["error"] or not d.get("history"):
            wrong.append((t["repo"], "error", t["error"]))
            continue
        kinds = {"path": "path", "version": "version"}
        got: dict = {}
        for r in d["history"]["rows"]:
            got.setdefault((r["group"], kinds.get(r["ctype"], "command"), r["target"]), []).append(r)
        for c in t["claims"]:
            n["claims planted"] += 1
            rs = got.pop((c["group"], c["kind"], c["target"]), [])
            if len(rs) != 1:
                wrong.append((t["repo"], c["kind"], c["target"], f"{len(rs)} records", c["event"]))
                continue
            n["claims found"] += 1
            r = rs[0]
            seen = "corrected" if r["event"] == "removed_true" and r["removal_verdict"] == "false" and not r["removed_with_file"] else r["event"]
            days = None if c["event_t"] is None else (int(c["event_t"]) - int(c["born"])) / DAY
            rep = None if c["repair_t"] is None else (int(c["repair_t"]) - int(c["event_t"])) / DAY
            near = lambda a, b: (a is None and b is None) or (a is not None and b is not None and abs(a - b) < 0.002)
            ok = (seen == c["event"] and abs(r["born_time"] - c["born"]) < 1.5 and (c["event"] == "still_true" or near(r["event_days"], days))
                  and (c["event"] != "became_false" or (r["repair"] == c["repair"] and (c["repair_t"] is None or near(r["repair_days"], rep)))))
            n["same outcome and same times"] += ok
            if not ok:
                wrong.append((t["repo"], c["kind"], c["target"], c["event"], days, c["repair"], rep, "pipeline:", r["born_verdict"], seen, r["event_days"], r["repair"], r["repair_days"], r["born_time"] - c["born"], t["shallow"], bool(t["ends"]), bool(t["renamed"])))
        n["claims the pipeline found that were not planted"] += sum(len(v) for v in got.values())
        wrong += [(t["repo"], "not planted", k) for k in got]
    return {"counts": n, "differences": wrong}


def compare_replay(run: str) -> dict:
    """The pipeline's replay counters against the oracle's, per repository, note group and kind."""
    import gzip

    from .policy import FLAG_ONLY, POLICIES, replay_repo

    T = json.loads((TRUTH / f"{run}.json").read_text())
    cells = same = cut = 0
    wrong: list = []
    totals: dict = {}
    for t in T["repositories"]:
        h = json.load(gzip.open(DATA_DIR / "stream" / run / "repos" / (t["repo"].replace("/", "__") + ".json.gz")))["history"]
        if any(r["truncated"] for r in h["rows"]):
            cut += 1  # the clone starts at the commit that wrote the note: its first claims are left out by rule (protocol, section 4.3)
            assert t["shallow"]
            continue
        got: dict = {}
        for fkey, kinds in replay_repo([r for r in h["rows"] if not r["prevalent"]], h["files"], h["chain"]).get("commits", {}).items():
            for k, c in kinds.items():
                x = got.setdefault(f"{fkey.split('|')[0]}/{k}", {"uses": 0, "stale": 0, "policies": {p: [0, 0, 0] for p in POLICIES}})
                x["uses"] += c["uses"]
                x["stale"] += c["stale"]
                for p, v in c["policies"].items():
                    x["policies"][p] = [a + b for a, b in zip(x["policies"][p], v)]
        for key in sorted(set(got) | set(t["replay"])):
            none = {"uses": 0, "stale": 0, "policies": {}}
            a, b = got.get(key) or none, t["replay"].get(key) or none
            for name in ["uses", "stale", *POLICIES]:
                if t["shallow"] and name.endswith("-commits"):
                    continue  # commits are counted from the clone's first commit, which a date limit moves
                va, vb = (a[name], b[name]) if name in ("uses", "stale") else (x["policies"].get(name, [0, 0, 0]) for x in (a, b))
                cells += 1
                same += va == vb
                if va != vb:
                    wrong.append((t["repo"], key, name, "pipeline", va, "truth", vb, "shallow" if t["shallow"] else "", "ends" if t["ends"] else "", "renamed" if t["renamed"] else ""))
    return {"numbers compared": cells, "equal": same, "repositories left out because the clone cuts the note's first commit": cut, "differences": wrong}


if __name__ == "__main__":
    if sys.argv[1] == "report":
        from .planted_report import main

        sys.exit(main(sys.argv[2:]))
    if sys.argv[1] == "make":
        import time

        t0 = time.monotonic()
        x = make(PLANS[sys.argv[2]], sys.argv[3], int((sys.argv + ["1"] * 3)[4]), int(sys.argv[5]) if len(sys.argv) > 5 else 150)
        print(len(x["repositories"]), "repositories in", round(time.monotonic() - t0), "s;", sum(r["commits"] for r in x["repositories"]), "commits; errors:", [r["error"] for r in x["repositories"] if r["error"]][:3])
    else:
        x = compare(sys.argv[2])
        print(json.dumps(x["counts"], indent=1))
        for w in x["differences"][:25]:
            print(w)
        print(len(x["differences"]), "differences")
        y = compare_replay(sys.argv[2])
        print("replay:", y["numbers compared"], "numbers compared,", y["equal"], "equal")
        for w in y["differences"][:25]:
            print(w)
