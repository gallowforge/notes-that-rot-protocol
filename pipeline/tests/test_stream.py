from ntr import stream


def test_only_repositories_that_never_returned_count_as_crashed(tmp_path):
    (tmp_path / "started.log").write_text("+ a/a\n+ b/b\n- a/a\n+ c/c\n+ b/b\n+ a/a\n")
    assert stream.starts_without_end(tmp_path) == {"b/b": 2, "c/c": 1, "a/a": 1}
    assert stream.starts_without_end(tmp_path / "nothing") == {}


def test_discard_refuses_everything_but_an_own_clone(tmp_path, monkeypatch):
    import pytest

    monkeypatch.setattr(stream, "SCRATCH", tmp_path / "scratch")
    (tmp_path / "scratch").mkdir()
    outside = tmp_path / "a__b.git"
    outside.mkdir()
    unmarked = tmp_path / "scratch" / "a__b.git"
    unmarked.mkdir()
    link = tmp_path / "scratch" / "c__d.git"
    link.symlink_to(outside)
    for p in (outside, unmarked, link, tmp_path / "scratch"):
        with pytest.raises(AssertionError):
            stream.discard(p)
    assert outside.is_dir() and unmarked.is_dir()
    stream._mark(unmarked).write_text("x")
    stream.discard(unmarked)
    assert not unmarked.exists() and not stream._mark(unmarked).exists()


# ---- one repository from clone to file (the clone is made from a local repository)
import json  # noqa: E402

import pytest  # noqa: E402

from ntr.gitrepo import FetchFailed  # noqa: E402
from ntr.lastday import LAST_DAY  # noqa: E402

NOTE = "Entry: `src/a.py`.\n" + "This line says something about how the project is worked on.\n" * 8


@pytest.fixture
def local(builder, tmp_path_factory, monkeypatch):
    root = tmp_path_factory.mktemp("stream")
    monkeypatch.setattr(stream, "SCRATCH", root / "scratch" / "stream")
    monkeypatch.setattr(stream, "STREAM_DIR", root / "out")

    def clone(name, dest, branch, since):
        if branch == "gone":
            return False, "fatal: Remote branch gone not found in upstream origin", 0.1
        if name == "x/away":
            return False, "remote: Repository not found.", 0.1
        if name == "x/net":
            return False, "Could not resolve host", 0.1
        import subprocess

        subprocess.run(["git", "clone", "-q", "--bare", str(builder.path), str(dest)], check=True, capture_output=True)
        return True, "", 0.1

    monkeypatch.setattr(stream, "guarded_clone", clone)
    return builder


def read(run, name):
    import gzip

    p = stream.repo_out(run, name)
    return json.load(gzip.open(p, "rt")) if p.exists() else None


def test_a_repository_is_read_at_the_last_day_or_at_the_commit_the_list_names(local):
    c1 = local.commit({"src/a.py": "x", "AGENTS.md": NOTE})
    local.t = 1_798_100_000  # 24 December 2026
    local.commit(delete=["src/a.py"])
    st = stream.process({"full_name": "x/y", "branch": "gone"}, "r", False)
    d = read("r", "x/y")
    assert (d["rev"], d["last_day"], d["history"]["head"]) == (c1, LAST_DAY, c1) and d["history"]["rows"][0]["event"] == "still_true"
    assert not st.get("transient") and "default branch" in st["clone_mode"] and not list(stream.SCRATCH.iterdir())
    local.commit({"src/b.py": "x"})
    tip = local._git("rev-parse", "HEAD")
    stream.process({"full_name": "x/z", "rev": tip}, "r", False)
    d = read("r", "x/z")
    assert (d["rev"], d["last_day"], d["history"]["rows"][0]["event"]) == (tip, None, "became_false")


def test_a_repository_that_began_after_the_last_day_says_so(local):
    local.t = 1_798_100_000
    local.commit({"src/a.py": "x", "AGENTS.md": NOTE})
    stream.process({"full_name": "x/y"}, "r", False)
    assert read("r", "x/y")["error"].startswith("no commit up to the last day")


def test_a_repository_that_is_gone_is_recorded_and_a_network_failure_is_not(local, monkeypatch):
    local.commit({"src/a.py": "x", "AGENTS.md": NOTE})
    assert stream.process({"full_name": "x/away"}, "r", False)["error"].startswith("gone:") and read("r", "x/away")["error"]
    assert stream.process({"full_name": "x/net"}, "r", False)["transient"] and read("r", "x/net") is None

    def lost(*a, **k):
        raise FetchFailed("blob")

    for part in ("analyse_history", "head"):
        with monkeypatch.context() as m:
            m.setattr(*((stream, "analyse_history") if part != "head" else (stream.head_stage, "analyse")), lost)
            st = stream.process({"full_name": "x/y"}, "r", False)
            assert st["transient"] and st["error"].startswith("download failed") and read("r", "x/y") is None


def test_a_crash_of_the_program_is_recorded_with_the_repository(local, monkeypatch):
    local.commit({"src/a.py": "x", "AGENTS.md": NOTE})
    with monkeypatch.context() as m:
        m.setattr(stream, "analyse_history", lambda *a, **k: 1 / 0)
        stream.process({"full_name": "x/h"}, "r", False)
        assert "ZeroDivisionError" in read("r", "x/h")["history_error"]
    with monkeypatch.context() as m:
        m.setattr(stream.head_stage, "analyse", lambda *a, **k: 1 / 0)
        stream.process({"full_name": "x/e"}, "r", False)
        assert "ZeroDivisionError" in read("r", "x/e")["error"]


def test_the_end_of_the_run_records_what_never_could_be_read(local, tmp_path, monkeypatch, capsys):
    lst = tmp_path / "l.jsonl"
    lst.write_text("".join(json.dumps({"full_name": n}) + "\n" for n in ("x/done", "x/open", "x/killer")))
    stream.write_out("r", "x/done", {"ok": 1})
    (stream.STREAM_DIR / "r" / "started.log").write_text("+ x/killer\n" * stream.MAX_STARTS)
    stream.main(["r", str(lst), "--close"])
    assert read("r", "x/done") == {"ok": 1}
    assert read("r", "x/open")["error"].startswith("unreadable:") and read("r", "x/killer")["error"].startswith("crashed:")
