"""One case for every branch of the history walk that no other test reaches (second hostile reading of history.py)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from ntr import history
from ntr.check import Tree
from ntr.gitrepo import FetchFailed, Repo

LONG = "This line says something about how the project is worked on.\n" * 8


def walk(builder, min_bytes=0, monkeypatch=None, repo=None, **kw):
    if monkeypatch:
        monkeypatch.setattr(history, "MIN_BYTES", min_bytes)
    return history.analyse_history({"full_name": "t/t"}, repo_path=repo or builder.path, **kw)


def path_rows(r):
    return {x["target"]: x for x in r["rows"] if x["ctype"] == "path"}


@pytest.fixture(autouse=True)
def short_notes(monkeypatch):
    monkeypatch.setattr(history, "MIN_BYTES", 0)


# ---- repositories that cannot be analysed
def test_a_repository_without_commits_or_with_an_unknown_end_is_an_error_not_an_empty_result(builder, monkeypatch):
    assert walk(builder)["error"]
    builder.commit({"a": "x"})
    assert "failed" in walk(builder, rev="0" * 40)["error"]
    monkeypatch.setattr(Repo, "first_parent_meta", lambda self, rev: [])
    assert walk(builder)["error"] == "empty"


def test_a_repository_without_a_note_gives_no_rows_and_no_error(builder):
    builder.commit({"README.md": "See `src/a.py`.", "src/a.py": "x"})
    r = walk(builder)
    assert r["rows"] == [] and r["files"] == [] and "error" not in r


def test_the_walk_stops_at_the_commit_it_is_given(builder):
    builder.commit({"src/a.py": "x", "AGENTS.md": "Entry: `src/a.py`.\n"})
    end = builder.commit({"b": "x"}, days=4)
    builder.commit(delete=["src/a.py", "AGENTS.md"], days=4)
    r = walk(builder, rev=end)
    a = path_rows(r)["src/a.py"]
    assert r["head"] == end and r["n_first_parent"] == 2 and (a["event"], a["event_days"], a["fid"]) == ("still_true", 4, "AGENTS.md")
    assert r["ended_files"] == []


def test_the_time_limit_is_recorded_and_no_direct_check_is_made(builder, monkeypatch):
    builder.commit({"src/a.py": "x", "AGENTS.md": "Entry: `src/a.py`.\n"})
    monkeypatch.setattr(history, "TIME_BUDGET_S", -1)
    r = walk(builder)
    assert r["stats"]["timeout"] and r["rows"] == []


# ---- network failures
@pytest.mark.parametrize("where", ["walk", "end"])
def test_contents_that_cannot_be_fetched_stop_the_repository(builder, monkeypatch, where):
    builder.commit({"src/a.py": "x", "AGENTS.md": "Entry: `src/a.py`.\n"})
    real, n = history.check, []

    def flaky(*a, **k):
        n.append(1)
        if len(n) == (1 if where == "walk" else 2):
            raise FetchFailed("gone")
        return real(*a, **k)

    monkeypatch.setattr(history, "check", flaky)
    with pytest.raises(FetchFailed):
        walk(builder)


def test_a_check_that_crashes_makes_the_claim_uncheckable_and_nothing_else(builder, monkeypatch):
    builder.commit({"src/a.py": "x", "src/b.py": "x", "AGENTS.md": "Entry: `src/a.py`. Other: `src/b.py`.\n"})
    real = history.check

    def bad(c, *a, **k):
        if c.target == "src/a.py":
            raise KeyError("x")
        return real(c, *a, **k)

    monkeypatch.setattr(history, "check", bad)
    rows = path_rows(walk(builder))
    assert (rows["src/a.py"]["born_verdict"], rows["src/a.py"]["born_reason"], rows["src/a.py"]["event"]) == ("nc", "checker_error:KeyError", None)
    assert rows["src/b.py"]["event"] == "still_true"


def test_a_direct_check_that_crashes_at_the_end_counts_as_a_disagreement(builder, monkeypatch):
    builder.commit({"src/a.py": "x", "AGENTS.md": "Entry: `src/a.py`.\n"})
    real, n = history.check, []

    def once(*a, **k):
        n.append(1)
        if len(n) == 2:
            raise KeyError("x")
        return real(*a, **k)

    monkeypatch.setattr(history, "check", once)
    r = walk(builder)
    assert r["stats"]["inconsistent"] == 1 and path_rows(r)["src/a.py"]["head_direct"] == "nc" and path_rows(r)["src/a.py"]["event"] == "still_true"


def test_commit_subjects_are_evidence_only(builder, monkeypatch):
    builder.commit({"src/a.py": "x", "src/b.py": "x", "AGENTS.md": "Entry: `src/a.py`.\n"})
    builder.commit(delete=["src/a.py"])
    assert path_rows(walk(builder))["src/a.py"]["false_subject"] == "c"
    real = Repo.git
    monkeypatch.setattr(Repo, "git", lambda self, *a, **k: 1 / 0 if a[0] == "show" else real(self, *a, **k))
    a = path_rows(walk(builder))["src/a.py"]
    assert a["event"] == "became_false" and a["false_subject"] is None


# ---- prefetching manifests: only ever a saving of time
def test_manifests_are_fetched_in_one_go_and_every_way_out_returns_zero(builder, monkeypatch):
    first = builder.commit({"Makefile": "a:\n\tx\n", "w/Makefile": "c:\n\tx\n", ".gitignore": "x", "o.txt": "x"})
    builder.commit({"Makefile": "b:\n\tx\n"})
    tip = builder.commit(delete=["w/Makefile"])
    repo, asked = builder.repo(), []
    monkeypatch.setattr(repo, "fetch_blobs", asked.append)
    assert history.prefetch_manifests(repo, first, tip, {"path"}) == 0  # paths read no file
    assert history.prefetch_manifests(repo, first, tip, {"cmd_make"}) == 4 and len(asked[0]) == 4  # both makefiles, the later version, .gitignore
    assert history.prefetch_manifests(repo, tip, tip, {"cmd_make"}) == 2
    assert history.prefetch_manifests(repo, "no", tip, {"cmd_make"}) == 0
    assert history.prefetch_manifests(repo, first, tip, {"cmd_deno_task"}) == 1  # .gitignore alone
    monkeypatch.setattr(history, "PREFETCH_CAP", 3)
    assert history.prefetch_manifests(repo, first, tip, {"cmd_make"}) == 0


# ---- the life of a file
def shallow(builder, tmp_path_factory, depth):
    d = tmp_path_factory.mktemp("s") / "r.git"
    subprocess.run(["git", "clone", "-q", "--bare", f"--depth={depth}", f"file://{builder.path}", str(d)], check=True, capture_output=True)
    return d


def test_a_note_older_than_a_shallow_clone_is_marked_truncated(builder, tmp_path_factory):
    builder.commit({"src/a.py": "x", "AGENTS.md": "Entry: `src/a.py`.\n"})
    builder.commit({"b": "x"})
    builder.commit({"GEMINI.md": "Other words: `src/a.py`, `b`.\n"})
    r = walk(builder, repo=shallow(builder, tmp_path_factory, 2))
    assert r["shallow"] and {(x["file"], x["truncated"]) for x in r["rows"]} == {("AGENTS.md", True), ("GEMINI.md", False)}


def test_a_file_that_never_was_on_the_line_has_no_lineage(builder):
    builder.commit({"a": "x"})
    repo = builder.repo()
    idx = {s: i for i, (s, _) in enumerate(repo.first_parent_chain())}
    assert history.build_lineage(repo, "AGENTS.md", idx, set()) is None


def test_a_note_replaced_by_a_link_ends_there(builder):
    builder.commit({"src/a.py": "x", "CLAUDE.md": "Entry: `src/a.py`.\n"})
    (builder.path / "CLAUDE.md").unlink()
    (builder.path / "CLAUDE.md").symlink_to("AGENTS.md")
    c = builder.commit({"AGENTS.md": "Entirely new words here.\n"}, days=3)
    r = walk(builder)
    assert [(e["fid"], e["end_kind"]) for e in r["ended_files"]] == [("CLAUDE.md#" + c[:12], "link")]
    assert path_rows(r)["src/a.py"]["event"] == "removed_true"


def test_a_deleted_file_that_only_looks_like_a_note_and_a_deletion_after_the_end_are_ignored(builder):
    builder.commit({"AGENTS.md": "x", "docs/.clinerules/a.md": "x", ".cursor/rules/pic.png": "x", "CLAUDE.md": "y"})
    end = builder.commit(delete=[".cursor/rules/pic.png"])
    tip = builder.commit(delete=["CLAUDE.md"])
    repo = builder.repo()
    idx = {s: i for i, (s, _) in enumerate(repo.first_parent_chain(end))}
    assert history.ended_instruction_files(repo, tip, idx) == []


def test_a_deleted_note_beyond_the_cap_is_counted(builder, monkeypatch):
    builder.commit({"src/a.py": "x"})
    builder.commit({f"p{i}/AGENTS.md": f"Note {i} says `src/a.py`, word{i} word{i}{i}.\n" for i in range(3)})
    builder.commit(delete=[f"p{i}" for i in range(3)])
    monkeypatch.setattr(history, "MAX_FILES", 2)
    e = walk(builder)["stats"]["ended"]
    assert (e["found"], e["followed"], e["over_cap"]) == (3, 2, 1)


def test_without_deleted_files_a_note_cut_to_a_pointer_is_left_out(builder, monkeypatch):
    builder.commit({"src/a.py": "x", "CLAUDE.md": "Entry: `src/a.py`.\n" + LONG})
    builder.commit({"CLAUDE.md": "See the wiki.\n"})
    monkeypatch.setattr(history, "MIN_BYTES", 200)
    assert walk(builder, with_ended=False)["rows"] == [] and len(walk(builder)["rows"]) == 1


def test_a_second_copy_deleted_earlier_or_later_is_judged_against_the_notes_of_that_moment(builder):
    body = "Entry: `src/a.py`.\n" + "the same long note under two names\n" * 30
    builder.commit({"src/a.py": "x", "GEMINI.md": body})
    builder.commit(delete=["GEMINI.md"], days=2)  # gone before the other note existed: not its copy
    builder.commit({"n": "x"})
    builder.commit({"AGENTS.md": body}, days=2)
    r = walk(builder)
    assert [e["mirror_of"] for e in r["ended_files"]] == [None] and len(r["rows"]) == 2


# ---- comparison documents
def test_documents_start_where_the_first_note_starts(builder):
    builder.commit({"src/a.py": "x", "src/b.py": "x", "README.md": "Old: `src/gone.py`.\n"})
    builder.commit({"README.md": "Code: `src/a.py`.\n"})
    c = builder.commit({"AGENTS.md": "Some words.\n", "docs/z": "x"})
    late = builder.commit({"README.md": "Code: `src/a.py`, `src/b.py`.\n", "CONTRIBUTING.md": "Tests: `src/b.py`.\n", ".github/CONTRIBUTING.md": "Second guide: `src/a.py`.\n"})
    r = walk(builder)
    got = {(x["file"], x["target"]): (x["born_sha"], x["prevalent"], x["file_type"], x["group"]) for x in r["rows"]}
    assert got == {("README.md", "src/a.py"): (c, True, "README.md", "doc"), ("README.md", "src/b.py"): (late, False, "README.md", "doc"),
                   (".github/CONTRIBUTING.md", "src/a.py"): (late, False, "CONTRIBUTING.md", "doc")}  # one guide at most
    assert {x["group"] for x in walk(builder, with_docs=False)["files"]} == {"agent"}


def test_a_readme_that_a_note_links_to_is_the_note(builder):
    (builder.path / "CLAUDE.md").symlink_to("README.md")
    builder.commit({"src/a.py": "x", "README.md": "Code: `src/a.py`.\n", "AGENTS.md": "Own words.\n"})
    assert all(f["group"] == "agent" for f in walk(builder)["files"])


# ---- the life of a claim
def test_a_claim_written_again_later_is_counted_but_not_followed(builder):
    builder.commit({"src/a.py": "x", "AGENTS.md": "Entry: `src/a.py`.\n"})
    c = builder.commit({"AGENTS.md": "Nothing.\n"}, days=2)
    builder.commit({"AGENTS.md": "Entry: `src/a.py`, again.\n"}, days=2)
    r = walk(builder)
    assert len(r["rows"]) == 1 and (r["rows"][0]["event"], r["rows"][0]["event_sha"]) == ("removed_true", c) and r["files"][0]["respawns"] == 1


def test_a_claim_that_can_no_longer_be_checked_ends_there(builder):
    builder.commit({"Makefile": "go:\n\tx\n", "AGENTS.md": "Run `make go`.\n"})
    c = builder.commit({"Makefile": "include $(X)\n"}, days=2)
    builder.commit({"Makefile": "a:\n\tx\n"}, days=2)
    x = walk(builder)["rows"][0]
    assert (x["event"], x["event_sha"], x["false_reason"], x["repair"], x["event_days"]) == ("censored_nc", c, "dynamic", None, 2)


def test_edits_of_the_line_and_of_the_target_are_dated(builder, monkeypatch):
    builder.commit({"src/a.py": "x", "src/d/b.py": "x", "AGENTS.md": "Entry: `src/a.py`. Folder: `src/d`.\n"})
    builder.commit({"AGENTS.md": "The entry: `src/a.py`. Folder: `src/d`.\n"})
    builder.commit({"src/a.py": "y"})
    builder.commit({"src/d/c.py": "y"})
    rows = path_rows(walk(builder))
    assert rows["src/a.py"]["line_touch"] == [0, 1] and rows["src/a.py"]["target_touch"] == [2] and rows["src/a.py"]["struct_touch"] == []
    assert rows["src/d"]["target_touch"] == [3] and rows["src/d"]["struct_touch"] == [3]
    monkeypatch.setattr(history, "MAX_TOUCHES", 0)
    assert path_rows(walk(builder))["src/a.py"]["touch_capped"]


def test_a_file_that_becomes_a_link_or_a_folder_is_still_there(builder):
    builder.commit({"src/a.py": "x", "src/b": "x", "AGENTS.md": "See `src/a.py` and `src/b`.\n"})
    (builder.path / "src/a.py").unlink()
    (builder.path / "src/a.py").symlink_to("b")
    builder.commit(days=2)
    builder.commit(delete=["src/b"])
    builder.commit({"src/b/c.py": "x"})
    rows = path_rows(walk(builder))
    assert rows["src/a.py"]["event"] == "still_true" and rows["src/a.py"]["struct_touch"] == [1]


def test_a_moved_claim_prefers_the_file_that_says_exactly_the_same_and_counts_on(builder):
    builder.commit({"src/a.py": "x", "CLAUDE.md": "Entry: `src/a.py`.\n" + LONG})
    builder.commit(delete=["src/a.py"], files={"src/z.py": "x"}, days=5)
    builder.commit({"CLAUDE.md": LONG, "sub/AGENTS.md": "Entry of the part: `src/a.py`.\n", "GEMINI.md": "Words. `src/a.py`\n"}, days=1)  # stale when it moves
    c = builder.commit({"src/a.py": "x"}, days=5)
    r = walk(builder)
    moved = [x for x in r["rows"] if x["moves"]]
    assert len(moved) == 1 and r["stats"]["moved_claims"] == 1 and (moved[0]["event"], moved[0]["repair"], moved[0]["repair_sha"], moved[0]["repair_days"]) == ("became_false", "target_restored", c, 6)
    assert [x["carried"] for x in r["rows"] if not x["moves"]] == [True]  # the second place it was copied to is not new wording


def test_claims_that_say_exactly_the_same_are_paired_first(builder):
    """Two claims about one script leave a note together, only one of them comes up in the other note: that one goes on, whichever stood first."""
    pkg = '{"scripts": {"build": "x"}}'
    one, two = "Run `cd core && npm run build`.\n", "Run `cd app && npm run build`.\n"
    for first, second in ((one, two), (two, one)):
        (at := builder.path / f"r{first is one}").mkdir()
        b = type(builder)(at)
        b.commit({"core/package.json": pkg, "app/package.json": pkg, "CLAUDE.md": first + second + LONG})
        b.commit({"CLAUDE.md": LONG, "AGENTS.md": two + LONG}, days=3)
        rows = {(x["attrs"]["cwd"], bool(x["moves"]), x["event"]) for x in walk(b)["rows"] if x["target"] == "build"}
        assert rows == {("app", True, "still_true"), ("core", False, "removed_true")}


def test_two_processes_read_the_same_history_in_the_same_way(builder):
    """Python shuffles the order of its sets anew in every process. Which of several equal claims goes on in another file must not depend on it."""
    pkg = '{"scripts": {"build": "x"}}'
    dirs = [f"d{i}" for i in range(6)]
    builder.commit({f"{d}/package.json": pkg for d in dirs} | {"CLAUDE.md": "".join(f"Run `cd {d} && npm run build`.\n" for d in dirs) + LONG})
    builder.commit({"CLAUDE.md": LONG, "AGENTS.md": "In the main folder: `npm run build`.\n" + LONG, "package.json": pkg}, days=3)
    code = ("import json, sys; from ntr import history; history.MIN_BYTES = 0; r = history.analyse_history({'full_name': 't/t'}, repo_path=__import__('pathlib').Path(sys.argv[1]));"
            "print(json.dumps([r['rows'], r['files']]))")
    got = {subprocess.run([sys.executable, "-c", code, str(builder.path)], env=dict(os.environ, PYTHONHASHSEED=str(n)), capture_output=True, text=True, check=True).stdout for n in range(6)}
    assert len(got) == 1 and "moves" in got.pop()


# ---- what counts as restored (history rules 3)
@pytest.mark.parametrize("edit", [False, True])
def test_a_stale_path_is_restored_where_the_note_names_it_and_not_somewhere_else(builder, edit):
    """Before rules 3 an edit of the note was enough to make a path that exists only elsewhere count as restored."""
    builder.commit({"src/a.py": "x", "src/k": "x", "AGENTS.md": "Entry: `src/a.py`.\n"})
    builder.commit(delete=["src/a.py"])
    builder.commit({"old/src/a.py": "x", **({"AGENTS.md": "Entry: `src/a.py`. More.\n"} if edit else {})})
    r = walk(builder)
    assert path_rows(r)["src/a.py"]["repair"] == "still_false" and r["stats"]["inconsistent"] == 0
    c = builder.commit({"src/a.py": "x"})
    assert (path_rows(walk(builder))["src/a.py"]["repair"], path_rows(walk(builder))["src/a.py"]["repair_sha"]) == ("target_restored", c)


def test_a_stale_path_is_restored_where_it_was_last_found(builder):
    builder.commit({"pkg/core/util/x.py": "x", "pkg/k": "x", "AGENTS.md": "Helpers are in `util/x.py`.\n"})
    builder.commit(delete=["pkg/core/util/x.py"])
    c = builder.commit({"pkg/core/util/x.py": "x"})
    r = walk(builder)
    assert path_rows(r)["util/x.py"]["repair_sha"] == c and r["stats"]["inconsistent"] == 0


def test_a_stale_version_comes_back_with_the_manifest_that_confirmed_it(builder):
    """Before rules 3 a version confirmed by a manifest in a subfolder never came back."""
    pkg = lambda v: {"web/app/package.json": '{"dependencies":{"react":"^%s"}}' % v}
    builder.commit({**pkg("18.2.0"), "AGENTS.md": "Stack: React 18.\n"})
    c1 = builder.commit(pkg("19.0.0"), days=2)
    c2 = builder.commit(pkg("18.3.0"), days=3)
    r = walk(builder)
    v = next(x for x in r["rows"] if x["ctype"] == "version")
    assert (v["event_sha"], v["repair"], v["repair_sha"], v["repair_days"]) == (c1, "target_restored", c2, 3) and r["stats"]["inconsistent"] == 0


# ---- ways out that only a damaged or unusual repository takes
def test_a_file_whose_history_cannot_be_followed_is_left_out_and_the_rest_is_kept(builder, monkeypatch):
    builder.commit({"src/a.py": "x", "AGENTS.md": "Entry: `src/a.py`.\n", "CLAUDE.md": "Other words, `src/a.py`.\n", "pkg/AGENTS.md": "Third text on `src/a.py`.\n", "README.md": "Fourth: `src/a.py`.\n"})
    builder.commit(delete=["pkg"], days=3)
    real = history.build_lineage
    for lost in ("CLAUDE.md", "pkg/AGENTS.md", "README.md"):
        monkeypatch.setattr(history, "build_lineage", lambda repo, p, *a: None if p == lost else real(repo, p, *a))
        assert {x["file"] for x in walk(builder)["rows"]} == {"AGENTS.md", "CLAUDE.md", "pkg/AGENTS.md", "README.md"} - {lost}


def test_a_deletion_in_the_very_first_commit_has_nothing_before_it(builder, monkeypatch):
    c = builder.commit({"src/a.py": "x", "AGENTS.md": "Entry: `src/a.py`.\n"})
    monkeypatch.setattr(history, "ended_instruction_files", lambda *a: [("CLAUDE.md", c, "deleted")])
    r = walk(builder)
    assert r["ended_files"] == [] and {x["fid"] for x in r["rows"]} == {"AGENTS.md"}


def test_commits_outside_the_line_are_not_versions_and_a_history_that_starts_in_the_fog_is_truncated(builder, monkeypatch):
    c1 = builder.commit({"AGENTS.md": "one\n"})
    c2 = builder.commit({"AGENTS.md": "two\n"})
    repo = builder.repo()
    lin = history.build_lineage(repo, "AGENTS.md", {c2: 0}, set())
    assert [v[0] for v in lin.versions] == [0] and not lin.truncated
    changes = repo.log_changes(["AGENTS.md"], renames=False)
    monkeypatch.setattr(repo, "log_changes", lambda *a, **k: changes[:1])  # the commit that added it is beyond the horizon
    assert history.build_lineage(repo, "AGENTS.md", {c1: 0, c2: 1}, {c2}).truncated


def test_a_file_renamed_more_often_than_the_limit_starts_at_the_last_rename_followed(builder, monkeypatch):
    note = "Entry: `src/a.py`.\n" + LONG
    builder.commit({"src/a.py": "x", "n0.md": note})
    for i in range(3):
        builder.commit(rename=[(f"n{i}.md", f"n{i + 1}.md")])
    builder.commit(rename=[("n3.md", "AGENTS.md")])
    assert path_rows(walk(builder))["src/a.py"]["born_idx"] == 0
    monkeypatch.setattr(history, "MAX_HOPS", 2)
    assert path_rows(walk(builder))["src/a.py"]["born_idx"] == 3


def test_a_document_replaced_by_a_link_and_back_has_no_claims_in_between(builder):
    builder.commit({"src/a.py": "x", "AGENTS.md": "Words.\n"})
    builder.commit({"README.md": "Code: `src/a.py`.\n"})
    r = walk(builder)
    assert [(x["file"], x["prevalent"]) for x in r["rows"]] == [("README.md", False)]
