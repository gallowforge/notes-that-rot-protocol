"""Stream and discard: one repository at a time is cloned, analysed, written to a compact table and deleted.

For each repository:
  1. bare blob-less clone of the default branch into data/scratch/stream/ (size and time guarded)
  2. claims at the last commit that counts (ntr.lastday), in instruction files and comparison documents
  3. claim lives along the history, and the policy replay on them
  4. with --calibrate, for repositories of the published cohort: replication mode, and the main mode at the cohort's snapshot
  5. one gzip file per repository in data/stream/<run>/repos/, written atomically
  6. the clone is removed

Resuming: a repository whose output file exists is skipped, so an interrupted run is simply started again.
Network failures leave no output file and are retried on the next start; a repository that no longer exists
gets an output file that says so. When no further start makes progress, `--close` records what is left as unreadable.

Nothing from a studied repository is checked out or executed, and no API call is made here.

Run:  python -m ntr.stream RUN_NAME REPOS.jsonl [--calibrate] [--limit N] [--close]
"""

from __future__ import annotations

import gzip
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

from . import head as head_stage
from .extract import GRAMMAR_VERSION
from .gitrepo import _SAFE, GIT_ENV, NICE, FetchFailed, Repo, cut_at
from .history import HISTORY_VERSION, analyse_history
from .lastday import LAST_DAY, last_commit
from .paths import DATA_DIR, WORKERS
from .policy import replay_repo
from .replicate import replicate_repo

SCRATCH = DATA_DIR / "scratch" / "stream"
STREAM_DIR = DATA_DIR / "stream"
MAX_CLONE_KB = 6_000_000  # a clone that grows past this is stopped and the repository is recorded as too large
CLONE_TIMEOUT_S = 1200
MAX_STARTS = 4  # a repository that took the whole run down with it this many times is recorded as failed, not tried again
TROUBLE_AFTER = 6  # this many transient failures in a row look like a network or rate problem: the run pauses
MIN_AVAILABLE_KB = 3_000_000  # no new repository is started while the machine has less memory available than this
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9._-]+")
_GONE = re.compile(r"not found|terminal prompts disabled|could not read Username|access denied|repository .* (is )?disabled|unavailable for legal|DMCA", re.I)
_NO_BRANCH = re.compile(r"Remote branch .* not found", re.I)


def scratch_path(full_name: str) -> Path:
    """Where this pipeline clones a repository: always a direct child of the scratch directory."""
    assert _NAME.fullmatch(full_name) and ".." not in full_name, f"unexpected repository name {full_name!r}"
    owner, repo = full_name.split("/")
    p = SCRATCH / f"{owner}__{repo}.git"
    assert p.parent == SCRATCH
    return p


def _mark(p: Path) -> Path:
    return p.with_name(p.name + ".owner")


def discard(path: Path) -> None:
    """Delete a clone made by this pipeline.

    Refuses anything that is not a real directory directly inside the scratch directory, named like a clone,
    and carrying the owner mark that only `process` writes.
    """
    root = SCRATCH.resolve()
    assert not path.is_symlink(), f"refusing to delete a link: {path}"
    p = path.resolve()
    assert p.parent == root and p != root and p.name.endswith(".git") and "__" in p.name, f"refusing to delete {p}"
    assert _mark(p).is_file(), f"no owner mark for {p}"
    if p.is_dir():
        shutil.rmtree(p)
    _mark(p).unlink()


def clear_leftovers() -> int:
    """Clones left behind by an interrupted run (they carry the owner mark) are removed before a new run starts."""
    n = 0
    if SCRATCH.is_dir():
        for m in SCRATCH.glob("*.git.owner"):
            discard(m.with_name(m.name[: -len(".owner")]))
            n += 1
    return n


def starts_without_end(run_dir: Path) -> dict[str, int]:
    """How often each repository was started and never returned (the process was killed while it was in work).
    A run that is resumed after a crash uses this to give up on a repository that keeps killing it."""
    n: dict[str, int] = {}
    log = run_dir / "started.log"
    if log.exists():
        for line in log.read_text().splitlines():
            sign, _, name = line.partition(" ")
            if sign == "+":
                n[name] = n.get(name, 0) + 1
            elif sign == "-":
                n.pop(name, None)
    return n


def du_kb(path: Path) -> int:
    out = subprocess.run(["du", "-sk", str(path)], capture_output=True, text=True).stdout.split()
    return int(out[0]) if out else 0


def available_kb() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1])
    return 0


def guarded_clone(full_name: str, dest: Path, branch: str | None, shallow_since: str | None) -> tuple[bool, str, float]:
    """Bare partial clone of one branch; stopped if it takes too long or grows too large. Returns (ok, error text, seconds)."""
    args = NICE + ["git"] + _SAFE + ["clone", "--bare", "--filter=blob:none", "--single-branch", "--no-tags", "--quiet"]
    if branch:
        args += ["--branch", branch]
    if shallow_since:
        args.append(cut_at(shallow_since))
    args += [f"https://github.com/{full_name}.git", str(dest)]
    t0 = time.monotonic()
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=err, env=dict(GIT_ENV), start_new_session=True)
        why, last_du = "", t0
        while p.poll() is None:
            time.sleep(1)
            now = time.monotonic()
            if now - t0 > CLONE_TIMEOUT_S:
                why = "clone_timeout"
            elif now - last_du > 15:
                last_du = now
                if dest.exists() and du_kb(dest) > MAX_CLONE_KB:
                    why = "clone_too_large"
            if why:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                p.wait()
                return False, why, round(time.monotonic() - t0, 1)
        err.seek(0)
        text = err.read().decode(errors="replace")[-300:]
    return p.returncode == 0, "" if p.returncode == 0 else text.strip(), round(time.monotonic() - t0, 1)


def repo_out(run: str, full_name: str) -> Path:
    return STREAM_DIR / run / "repos" / (full_name.replace("/", "__") + ".json.gz")


def write_out(run: str, full_name: str, obj: dict) -> int:
    out = repo_out(run, full_name)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + f".tmp{os.getpid()}")
    with gzip.open(tmp, "wt", compresslevel=6) as f:
        json.dump(obj, f, separators=(",", ":"))
    os.replace(tmp, out)
    return out.stat().st_size


_SLIM = ("group", "prevalent", "file", "fid", "file_ended", "removed_with_file", "file_type", "ctype", "subtype", "target", "line", "born_sha", "born_time", "born_verdict", "born_reason", "truncated",
         "event", "event_days", "cochange", "removal_verdict", "moved", "moves", "carried", "last_file_ended", "loose_days", "head_reason", "false_sha", "false_reason", "repair", "repair_days", "observed_days")


def process(meta: dict, run: str, calibrate: bool) -> dict:
    """Everything for one repository. Returns the small timing record; the results go to the repository's output file."""
    name = meta["full_name"]
    t_all = time.monotonic()
    st: dict = {"full_name": name, "source": meta.get("source"), "gv": GRAMMAR_VERSION, "size_kb": meta.get("size_kb")}
    res: dict = {"meta": meta, "gv": GRAMMAR_VERSION, "hv": HISTORY_VERSION}
    SCRATCH.mkdir(parents=True, exist_ok=True)
    dest = scratch_path(name)
    if dest.exists() or _mark(dest).exists():
        discard(dest)
    _mark(dest).write_text(str(os.getpid()))
    transient = False
    try:
        mode = f"shallow-since {meta['shallow_since']}" if meta.get("shallow_since") else "full"
        ok, err, secs = guarded_clone(name, dest, meta.get("branch"), meta.get("shallow_since"))
        if not ok and _NO_BRANCH.search(err):
            discard(dest)  # whatever the failed attempt left behind
            _mark(dest).write_text(str(os.getpid()))
            mode += " (default branch)"
            ok, err, s2 = guarded_clone(name, dest, None, meta.get("shallow_since"))
            secs += s2
        st.update(clone_s=secs, clone_mode=mode)
        if not ok:
            st["error"] = res["error"] = ("gone: " if _GONE.search(err) else "") + err[:200]
            transient = not (_GONE.search(err) or err in ("clone_timeout", "clone_too_large"))
            return st
        repo = Repo(dest)
        st["disk_kb_clone"] = du_kb(dest)
        rev = meta.get("rev") or last_commit(repo)  # a list may name the commit itself: the data already seen are read again at the commit where they ended
        res["last_day"], res["rev"] = None if meta.get("rev") else LAST_DAY, rev
        if rev is None:
            st["error"] = res["error"] = f"no commit up to the last day: every commit is later than {LAST_DAY}"
            return st
        t = time.monotonic()
        h = head_stage.analyse(meta, repo_path=dest, with_docs=True, rev=rev)
        for f in h.get("files", []):
            f.pop("_text", None)
        res["head"] = h
        st.update(head_s=round(time.monotonic() - t, 2), n_files=len(h.get("files", [])), n_head_claims=len(h.get("claims", [])))
        if h.get("error"):
            st["error"] = res["error"] = "head: " + h["error"]
            return st
        if rev:  # also without an instruction file at that commit: files deleted before it are followed too
            t = time.monotonic()
            try:
                hist = analyse_history(meta, repo_path=dest, with_docs=True, rev=rev)
                res["history"] = hist
                st.update(history_s=round(time.monotonic() - t, 2), n_lives=len(hist.get("rows", [])), n_first_parent=hist.get("n_first_parent"),
                          shallow=hist.get("shallow"), hist_stats=hist.get("stats"))
                if hist.get("chain"):
                    t = time.monotonic()
                    replay_repo(hist["rows"], hist["files"], hist["chain"])  # timed here; the analysis replays again after file exclusions are known
                    st["replay_s"] = round(time.monotonic() - t, 2)
            except FetchFailed:
                raise
            except Exception as e:
                st["history_error"] = res["history_error"] = f"{type(e).__name__}: {str(e)[:200]}"
        if calibrate and meta.get("gd"):
            t = time.monotonic()
            try:
                g = meta["gd"]
                rep = replicate_repo(repo, name, g["files"], g["scanned_at"], g["ctx_created"])
                res["replication"] = rep
                st.update(replicate_s=round(time.monotonic() - t, 2), n_rep_claims=len(rep["claims"]))
                t = time.monotonic()
                snap = rep["snapshot"]
                hs = head_stage.analyse(meta, repo_path=dest, with_docs=True, rev=snap)
                for f in hs.get("files", []):
                    f.pop("_text", None)
                hh = analyse_history(meta, repo_path=dest, with_docs=True, rev=snap)
                res["snapshot"] = {"sha": snap, "head": hs, "lives": [{k: r.get(k) for k in _SLIM} for r in hh.get("rows", [])],
                                   "files": hh.get("files", []), "error": hh.get("error")}
                st["snapshot_s"] = round(time.monotonic() - t, 2)
            except FetchFailed:
                raise
            except Exception as e:
                st["calibration_error"] = res["calibration_error"] = f"{type(e).__name__}: {str(e)[:200]}"
        st["disk_kb_peak"] = du_kb(dest)
        return st
    except FetchFailed as e:  # nothing is written: the repository is read again on the next start
        st["error"], transient = f"download failed: {str(e)[:200]}", True
        return st
    except Exception as e:
        st["error"] = res["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        return st
    finally:
        discard(dest)
        if transient:
            st["transient"] = True
        else:
            st["out_bytes"] = write_out(run, name, res)
        st["total_s"] = round(time.monotonic() - t_all, 1)


def only_one():
    """Runs that clone take turns: a second one waits here, so there are never more than WORKERS workers and no run clears another's clones."""
    SCRATCH.mkdir(parents=True, exist_ok=True)
    f = (SCRATCH.parent / "clone-runs.lock").open("w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("another cloning run is active: waiting for it to end", flush=True)
        fcntl.flock(f, fcntl.LOCK_EX)
    return f  # the lock lasts as long as this file object


def main(argv: list[str]) -> None:
    lock = only_one()  # noqa: F841
    args = [a for a in argv if not a.startswith("--")]
    run, listing = args[0], Path(args[1])
    calibrate = "--calibrate" in argv
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None
    if limit is not None:
        args = [a for a in args if a != str(limit)]
    metas = [json.loads(line) for line in listing.read_text().splitlines() if line.strip()]
    if limit:
        metas = metas[:limit]
    run_dir = STREAM_DIR / run
    (run_dir / "repos").mkdir(parents=True, exist_ok=True)
    left = clear_leftovers()
    crashed = starts_without_end(run_dir)
    todo = []
    for m in metas:
        out = repo_out(run, m["full_name"])
        if out.exists():
            continue
        if crashed.get(m["full_name"], 0) >= MAX_STARTS:
            write_out(run, m["full_name"], {"meta": m, "gv": GRAMMAR_VERSION, "hv": HISTORY_VERSION, "error": f"crashed: the run ended {MAX_STARTS} times while this repository was in work"})
            print("giving up on", m["full_name"], flush=True)
            continue
        todo.append(m)
    if "--close" in argv:  # the end of the run: a repository that never could be read is a counted loss, not a silent one
        for m in todo:
            write_out(run, m["full_name"], {"meta": m, "gv": GRAMMAR_VERSION, "hv": HISTORY_VERSION, "last_day": LAST_DAY, "error": "unreadable: every attempt to clone or read it failed"})
        print(f"run {run} closed: {len(todo)} repositories recorded as unreadable", flush=True)
        return
    print(f"run {run}: {len(metas)} repositories, {len(metas) - len(todo)} already done, {left} leftover clones removed, grammar {GRAMMAR_VERSION}, history rules {HISTORY_VERSION}", flush=True)
    t0 = time.monotonic()
    peak_scratch = 0
    done = 0
    queue = list(reversed(todo))
    trouble = pauses = 0
    with ProcessPoolExecutor(WORKERS, max_tasks_per_child=25) as ex, (run_dir / "stats.jsonl").open("a") as fs, (run_dir / "started.log").open("a") as sl:
        flying: set = set()
        while queue or flying:
            while queue and len(flying) < WORKERS:
                while available_kb() < MIN_AVAILABLE_KB:
                    print("low memory: waiting", flush=True)
                    time.sleep(60)
                m = queue.pop()
                sl.write(f"+ {m['full_name']}\n")
                sl.flush()
                flying.add(ex.submit(process, m, run, calibrate))
            finished, flying = wait(flying, return_when=FIRST_COMPLETED)
            peak_scratch = max(peak_scratch, du_kb(SCRATCH))
            for fut in finished:
                try:
                    st = fut.result()
                    sl.write(f"- {st['full_name']}\n")
                    sl.flush()
                except BrokenProcessPool:
                    raise  # a worker was killed (out of memory): stop with an error, the unit restarts and resumes
                except Exception as e:  # a worker that died must not stop the run
                    st = {"full_name": "?", "error": f"worker: {type(e).__name__}: {str(e)[:200]}", "transient": True}
                done += 1
                st["wall_s"] = round(time.monotonic() - t0, 1)
                st["scratch_kb_now"] = peak_scratch
                trouble = trouble + 1 if st.get("transient") else 0
                fs.write(json.dumps(st) + "\n")
                fs.flush()
                print(done, len(todo), st["full_name"], st.get("clone_mode"), "clone", st.get("clone_s"), "head", st.get("head_s"), "hist", st.get("history_s"),
                      "rep", st.get("replicate_s"), "snap", st.get("snapshot_s"), "kb", st.get("disk_kb_peak"), st.get("error") or "", flush=True)
            if trouble >= TROUBLE_AFTER:
                pause = min(3600, 300 * 2**pauses)
                pauses, trouble = pauses + 1, 0
                print(f"{TROUBLE_AFTER} transient failures in a row: pausing {pause} s", flush=True)
                time.sleep(pause)
            elif finished and trouble == 0:
                pauses = 0
    still_open = [m["full_name"] for m in metas if not repo_out(run, m["full_name"]).exists()]
    summary = {"run": run, "left_for_a_later_resume": len(still_open), "repositories": len(metas), "processed_now": done, "wall_seconds": round(time.monotonic() - t0), "workers": WORKERS,
               "peak_scratch_kb": peak_scratch, "grammar": GRAMMAR_VERSION, "calibrate": calibrate}
    with (run_dir / "runs.jsonl").open("a") as f:
        f.write(json.dumps(summary) + "\n")
    print(json.dumps(summary), flush=True)
    if still_open and len(still_open) < len(todo):
        sys.exit(75)  # some repositories failed for a passing reason and this pass made progress: the unit runs once more


if __name__ == "__main__":
    main(sys.argv[1:])
