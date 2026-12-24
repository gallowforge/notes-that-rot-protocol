"""Reading a clone: what git does not answer must never look like an absent file or an empty one."""

import subprocess

import pytest

from ntr import gitrepo
from ntr.gitrepo import FetchFailed, Repo, commit_trace, run_git
from ntr.lastday import END, LAST_DAY, last_commit


def answer(rc=0, out=b"", err=b""):
    return subprocess.CompletedProcess([], rc, out, err)


def test_a_failed_listing_raises_and_an_absent_path_is_left_out(builder):
    c = builder.commit({"a/b.py": "x", "a/[c].py": "x"})
    r = builder.repo()
    got = r.ls_paths(c, ["a", "a/b.py", "a/[c].py", "no", "/x", "../y", ""])
    assert set(got) == {"a", "a/b.py", "a/[c].py"} and got["a"][1] == "tree"
    with pytest.raises(RuntimeError):
        r.ls_paths("0" * 40, ["a"])


def test_a_lost_blob_raises_after_a_second_attempt_and_a_large_one_is_none(builder, monkeypatch):
    builder.commit({"a": "x" * 50, "b": "y"})
    r = builder.repo()
    oid = {p: o for _, _, o, p in r.ls_tree_all("HEAD")}
    assert r.read_blobs([oid["a"], oid["b"]], max_bytes=10) == {oid["a"]: None, oid["b"]: b"y"} and r.read_blob(oid["b"]) == b"y"
    tries = []
    monkeypatch.setattr(r, "fetch_blobs", lambda o: tries.append(o))
    with pytest.raises(FetchFailed):
        r.read_blobs(["1" * 40])
    assert len(tries) == 2
    monkeypatch.setattr(r, "missing", lambda o: [])
    with pytest.raises(FetchFailed):  # git says it has the blob and then does not give it
        r.read_blobs(["2" * 40])
    with pytest.raises(FetchFailed):
        monkeypatch.setattr(gitrepo, "run_git", lambda *a, **k: answer(128))
        r.read_blobs(["3" * 40])


def test_the_blob_cache_is_emptied_when_it_grows_large(builder):
    builder.commit({"a": "x"})
    r = builder.repo()
    r._blob_cache, r._blob_bytes = {"old": b""}, 300_000_001
    oid = r.ls_tree_all("HEAD")[0][2]
    assert r.read_blob(oid) == b"x" and "old" not in r._blob_cache and r._blob_bytes == 1


def test_missing_blobs_are_fetched_in_batches_from_the_origin(builder, monkeypatch):
    builder.commit({"a": "x"})
    r, calls = builder.repo(), []
    monkeypatch.setattr(r, "missing", lambda o: o)
    monkeypatch.setattr(gitrepo, "run_git", lambda args, **k: calls.append((args, k["input"].count(b"\n"))) or answer())
    r.fetch_blobs([f"{i:040d}" for i in range(2500)])
    assert [n for _, n in calls] == [2000, 500] and all("--filter=blob:none" in a for a, _ in calls)
    assert builder.repo().missing([]) == []


def test_git_failures_name_the_command_and_clones_never_check_out(builder, monkeypatch, tmp_path):
    builder.commit({"a": "x"})
    with pytest.raises(RuntimeError, match="rev-parse"):
        builder.repo().git("rev-parse", "--verify", "no-such-ref")
    assert builder.repo().git("rev-parse", "HEAD").strip() == builder.repo().head() and builder.repo().log_changes([]) == []
    seen = []
    monkeypatch.setattr(gitrepo, "run_git", lambda args, **k: seen.append(args) or answer())
    gitrepo.clone("u", tmp_path / "x", shallow_since="2025-01-01")
    gitrepo.clone("u", tmp_path / "x")
    assert "--bare" in seen[0] and "--filter=blob:none" in seen[0] and "--shallow-since=2025-01-01T00:00:00Z" in seen[0] and len(seen[1]) == len(seen[0]) - 1


def test_a_commit_listed_for_two_batches_of_paths_is_one_commit(builder):
    builder.commit({"a": "x", "b": "x"})
    c = builder.commit({"a": "y", "b": "y"})
    paths = ["a"] + [f"none{i}" for i in range(1499)] + ["b"]
    got = builder.repo().log_changes(paths, diff_filter="M", renames=False)
    assert [(x["sha"], sorted(ch[1] for ch in x["changes"])) for x in got] == [(c, ["a", "b"])]


def test_the_source_of_a_rename(builder):
    note = "".join(f"Rule {i}: do {i} things.\n" for i in range(20))
    root = builder.commit({"AGENTS.md": note, "x.py": "code\n" * 20, "z/AGENTS.md": note})
    r = builder.repo()
    oid = {p: o for _, _, o, p in r.ls_tree_all(root)}["AGENTS.md"]
    assert r.rename_source(root, "AGENTS.md", oid) is None  # the first commit has nothing before it
    c = builder.commit({"CLAUDE.md": "new\n"}, delete=["x.py"])
    assert r.rename_source(c, "CLAUDE.md", "0" * 40) is None  # only code went away
    c = builder.commit({"GEMINI.md": "Entirely different.\n"}, delete=["CLAUDE.md"])
    assert r.rename_source(c, "GEMINI.md", {p: o for _, _, o, p in r.ls_tree_all(c)}["GEMINI.md"]) is None
    c = builder.commit(rename=[("z/AGENTS.md", "docs.md")], delete=["AGENTS.md"])
    assert r.rename_source(c, "docs.md", oid) == "AGENTS.md"  # two equal files went: the first by name


def test_traces_of_automation_and_of_agents():
    assert commit_trace("dependabot[bot]", "x@y", "GitHub", "z", "bump") == 1
    assert commit_trace("Ann", "x@y", "GitHub", "z", "fix\n\nCo-authored-by: Claude <x>") == 2
    assert commit_trace("Ann", "x@y", "Ann", "z", "sweep the floor") == 0


def test_chains_skip_what_git_cut_short(builder, monkeypatch):
    builder.commit({"a": "x"})
    r = builder.repo()
    assert r.first_parent_meta()[0][:2] == r.first_parent_chain()[0] and r.shallow_commits() == set()
    monkeypatch.setattr(r, "git", lambda *a, **k: "\x01" + "a" * 40 + "\x001")
    assert r.first_parent_meta() == []


# ---- the last day
def test_the_last_day_ends_at_midnight_utc(builder):
    assert LAST_DAY == "2026-12-23"
    assert last_commit(type("R", (), {"first_parent_chain": lambda self: []})()) is None
    builder.t = int(END) - 1 - 86400
    a = builder.commit({"a": "1"})
    assert last_commit(builder.repo()) == a
    builder.t = int(END) - 86400
    b = builder.commit({"a": "2"})  # the first second of the day after
    assert b != a and last_commit(builder.repo()) == a


def test_when_every_commit_is_too_late_there_is_none(builder):
    builder.t = int(END)
    builder.commit({"a": "1"})
    assert last_commit(builder.repo()) is None


def test_a_history_is_cut_at_the_start_of_a_day_and_not_at_the_time_of_the_run():
    out = subprocess.run(["git", "rev-parse", gitrepo.cut_at("2025-01-01").replace("shallow-", "")], capture_output=True, text=True).stdout.strip()
    assert out == "--max-age=1735689600"
