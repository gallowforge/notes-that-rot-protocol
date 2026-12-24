from ntr import history
from ntr.fetch import clone_dir


def run(builder, monkeypatch, min_bytes=0):
    """min_bytes=0: the notes of these tests are shorter than a real note has to be."""
    monkeypatch.setattr(history, "clone_dir", lambda name: builder.path)
    monkeypatch.setattr(history, "MIN_BYTES", min_bytes)
    r = history.analyse_history({"full_name": "t/t"})
    assert not r.get("error"), r
    return {(x["ctype"], x["target"]): x for x in r["rows"]}, r


def test_claim_lives(builder, monkeypatch):
    note1 = "Entry: `src/main.py`. Old: `src/legacy/old.py`. Run `make lint` and `npm run build`. See `src/tmp.py`, `docs/never.md`? [x](docs/never.md)\n"
    pkg1 = '{"scripts":{"build":"x","lint":"y"}}'
    builder.commit({"src/main.py": "x", "src/legacy/old.py": "x", "src/tmp.py": "x", "Makefile": "lint:\n\techo\n", "package.json": pkg1}, days=1)
    c_born = builder.commit({"AGENTS.md": note1}, days=1)
    builder.commit({"src/other.py": "x"}, days=5)  # unrelated
    c_del = builder.commit(delete=["src/legacy/old.py"], days=10)  # claim becomes false
    c_pkg = builder.commit({"package.json": '{"scripts":{"lint":"y"}}'}, days=10)  # script removed -> false
    note2 = note1.replace(" Old: `src/legacy/old.py`.", "").replace(", `docs/never.md`? [x](docs/never.md)", "")
    c_fix = builder.commit({"AGENTS.md": note2}, days=20)  # note repaired: stale path removed
    note3 = note2.replace("See `src/tmp.py`", "")
    c_rm = builder.commit({"AGENTS.md": note3}, delete=["src/tmp.py"], days=3)  # removed together with its target
    c_ren = builder.commit(rename=[("Makefile", "GNUmakefile")], days=2)  # still a makefile: stays true
    builder.commit({"package.json": pkg1}, days=4)  # script restored
    rows, r = run(builder, monkeypatch)

    main = rows[("path", "src/main.py")]
    assert main["born_sha"] == c_born and main["born_verdict"] == "true" and main["event"] == "still_true"
    assert abs(main["event_days"] - 54) < 0.01

    old = rows[("path", "src/legacy/old.py")]
    assert (old["event"], old["event_sha"]) == ("became_false", c_del)
    assert abs(old["event_days"] - 15) < 0.01
    assert (old["repair"], old["repair_sha"]) == ("removed", c_fix) and abs(old["repair_days"] - 30) < 0.01

    build = rows[("cmd_pkg_script", "build")]
    assert (build["event"], build["event_sha"]) == ("became_false", c_pkg)
    assert build["repair"] == "target_restored" and abs(build["repair_days"] - 29) < 0.01

    tmp = rows[("path", "src/tmp.py")]
    assert (tmp["event"], tmp["event_sha"], tmp["cochange"]) == ("removed_true", c_rm, True)

    lint = rows[("cmd_make", "lint")]
    assert lint["event"] == "still_true"

    never = rows[("path", "docs/never.md")]
    assert never["born_verdict"] == "false" and never["event"] is None
    assert (never["repair"], never["repair_sha"]) == ("removed", c_fix)
    assert r["stats"]["inconsistent"] == 0


def test_instruction_file_rename_is_followed(builder, monkeypatch):
    builder.commit({"lib/a.py": "x", "CLAUDE.md": "Core lives in `lib/a.py` and nothing else matters here.\n" * 3})
    c1 = builder._git("rev-parse", "HEAD")
    builder.commit(rename=[("CLAUDE.md", "AGENTS.md")], days=30)
    builder.commit(rename=[("lib/a.py", "lib/b.py")], days=30)
    rows, r = run(builder, monkeypatch)
    a = rows[("path", "lib/a.py")]
    assert a["born_sha"] == c1 and a["file"] == "AGENTS.md"
    assert a["event"] == "became_false" and abs(a["event_days"] - 60) < 0.01 and a["repair"] == "still_false"


def test_suffix_resolved_claim_follows_its_target(builder, monkeypatch):
    builder.commit({"pkg/core/util/x.py": "x", "AGENTS.md": "Helpers are in `util/x.py` inside the core package of this repo.\n" * 2})
    builder.commit(rename=[("pkg/core/util/x.py", "pkg/base/util/x.py")], days=3)  # still matches by suffix
    c = builder.commit(delete=["pkg/base/util/x.py"], files={"pkg/base/y.py": "x"}, days=3)
    rows, r = run(builder, monkeypatch)
    x = rows[("path", "util/x.py")]
    assert (x["event"], x["event_sha"]) == ("became_false", c)
    assert r["stats"]["inconsistent"] == 0


def test_deleted_instruction_files_are_followed_to_their_deletion(builder, monkeypatch):
    builder.commit({"src/a.py": "x", "src/b.py": "x", "src/c.py": "x"}, days=1)
    c1 = builder.commit({"CLAUDE.md": "Entry: `src/a.py`. Helper: `src/b.py`. Core: `src/c.py`.\n" + "words about the project\n" * 30}, days=1)
    c2 = builder.commit(delete=["src/b.py"], days=5)  # goes stale while the file is still there
    c3 = builder.commit(delete=["CLAUDE.md"], days=10)  # the whole note is deleted, never to return
    builder.commit({"AGENTS.md": "A new note. Entry: `src/a.py`.\n"}, days=3)
    rows, r = run(builder, monkeypatch)
    by_file = {(x["fid"], x["target"]): x for x in r["rows"]}
    fid = "CLAUDE.md#" + c3[:12]
    assert [e["fid"] for e in r["ended_files"]] == [fid] and r["ended_files"][0]["mirror_of"] is None
    a, b = by_file[(fid, "src/a.py")], by_file[(fid, "src/b.py")]
    assert a["file_ended"] and a["born_sha"] == c1
    assert (a["event"], a["event_sha"], a["removed_with_file"]) == ("removed_true", c3, True) and abs(a["event_days"] - 15) < 0.01
    assert (b["event"], b["event_sha"]) == ("became_false", c2) and (b["repair"], b["repair_sha"]) == ("removed", c3) and b["removed_with_file"]
    live = by_file[("AGENTS.md", "src/a.py")]
    assert not live["file_ended"] and live["event"] == "still_true"
    # switched off, the deleted note is invisible: this is the survivorship the option exists to remove
    monkeypatch.setattr(history, "clone_dir", lambda name: builder.path)
    off = history.analyse_history({"full_name": "t/t"}, with_ended=False)
    assert {x["fid"] for x in off["rows"]} == {"AGENTS.md"}


def test_a_renamed_file_is_not_counted_as_deleted_and_a_deleted_mirror_is_not_followed(builder, monkeypatch):
    body = "Entry: `src/a.py`.\n" + "the same long note under two names\n" * 30
    builder.commit({"src/a.py": "x"}, days=1)
    builder.commit({"CLAUDE.md": body, "GEMINI.md": body}, days=1)
    builder.commit(rename=[("CLAUDE.md", "AGENTS.md")], days=2)  # a rename: one file, followed through
    c = builder.commit(delete=["GEMINI.md"], days=2)  # a copy of the other note, deleted
    rows, r = run(builder, monkeypatch)
    assert {x["fid"] for x in r["rows"]} == {"AGENTS.md"}
    assert [(e["fid"], e["mirror_of"]) for e in r["ended_files"]] == [("GEMINI.md#" + c[:12], "AGENTS.md")]
    assert r["stats"]["ended"]["mirror"] == 1


def test_a_copy_of_a_living_note_does_not_inherit_its_history(builder, monkeypatch):
    note = "Core lives in `lib/a.py` and nothing else matters here.\n" * 5
    builder.commit({"lib/a.py": "x", "AGENTS.md": note + "Read `lib/a.py`.\n"})
    builder.commit({"x.txt": "1"}, days=30)
    c_copy = builder.commit({"CLAUDE.md": note + "And something of its own: `x.txt`, `lib/a.py`, `lib`.\n" * 12}, days=30)
    _, r = run(builder, monkeypatch)
    born = {x["born_sha"] for x in r["rows"] if x["file"] == "CLAUDE.md"}
    assert born <= {c_copy}


def test_a_rename_with_edits_is_followed_and_an_unrelated_deletion_is_not(builder, monkeypatch):
    note = "".join(f"Line {i} of the guide says that `lib/a.py` is where rule {i} lives.\n" for i in range(12))
    c1 = builder.commit({"lib/a.py": "x", "docs/ai-guide.md": note, "docs/old.md": "something else entirely\n" * 9})
    builder.commit({"AGENTS.md": note.replace("Line 3", "Third line"), "z": "1"}, delete=["docs/ai-guide.md", "docs/old.md"], days=10)
    rows, _ = run(builder, monkeypatch)
    assert rows[("path", "lib/a.py")]["born_sha"] == c1
    c3 = builder.commit({"GEMINI.md": "This one is new: `lib/a.py` again, `z` too.\n" * 6}, delete=["z"], days=10)
    _, r = run(builder, monkeypatch)
    assert {x["born_sha"] for x in r["rows"] if x["file"] == "GEMINI.md"} == {c3}


LONG = "This line says something about how the project is worked on.\n" * 8


def test_a_note_cut_to_a_pointer_ends_there_like_a_deleted_one(builder, monkeypatch):
    builder.commit({"src/a.py": "x", "src/b.py": "x"}, days=1)
    c1 = builder.commit({"CLAUDE.md": "Entry: `src/a.py`. Helper: `src/b.py`.\n" + LONG}, days=1)
    c2 = builder.commit(delete=["src/b.py"], days=5)
    c3 = builder.commit({"CLAUDE.md": "Read the wiki.\n"}, days=10)
    builder.commit({"CLAUDE.md": "Read the wiki, please.\n"}, days=10)
    _, r = run(builder, monkeypatch, 200)
    fid = "CLAUDE.md#" + c3[:12]
    rows = {x["target"]: x for x in r["rows"]}
    assert [(e["fid"], e["end_kind"]) for e in r["ended_files"]] == [(fid, "cut_to_pointer")] and r["stats"]["ended"]["cut_to_pointer"] == 1
    assert (rows["src/a.py"]["fid"], rows["src/a.py"]["event"], rows["src/a.py"]["event_sha"], rows["src/a.py"]["born_sha"]) == (fid, "removed_true", c3, c1)
    assert rows["src/a.py"]["removed_with_file"] and rows["src/a.py"]["removal_verdict"] == "true" and not rows["src/a.py"]["cochange"]
    assert (rows["src/b.py"]["event"], rows["src/b.py"]["event_sha"], rows["src/b.py"]["repair"], rows["src/b.py"]["repair_sha"]) == ("became_false", c2, "removed", c3)


def test_a_pointer_that_is_deleted_later_ended_when_it_was_cut_and_a_stub_never_was_a_note(builder, monkeypatch):
    builder.commit({"src/a.py": "x"}, days=1)
    builder.commit({"CLAUDE.md": "Entry: `src/a.py`.\n" + LONG, "GEMINI.md": "See `src/a.py`.\n"}, days=1)
    c3 = builder.commit({"CLAUDE.md": "Moved to the wiki.\n"}, days=10)
    builder.commit(delete=["CLAUDE.md"], days=10)
    _, r = run(builder, monkeypatch, 200)
    assert {(x["fid"], x["event_sha"]) for x in r["rows"]} == {("CLAUDE.md#" + c3[:12], c3)}
    assert r["stats"]["ended"]["always_a_stub"] == 1


def test_a_note_that_grows_back_is_one_file(builder, monkeypatch):
    note = "Entry: `src/a.py`.\n" + LONG
    builder.commit({"src/a.py": "x"}, days=1)
    builder.commit({"CLAUDE.md": note}, days=1)
    builder.commit({"CLAUDE.md": "Being rewritten.\n"}, days=1)
    builder.commit({"CLAUDE.md": note + "Back.\n"}, days=1)
    _, r = run(builder, monkeypatch, 200)
    assert [(f["fid"], f["ended_sha"]) for f in r["files"]] == [("CLAUDE.md", None)]


def test_a_claim_that_moves_to_another_note_in_the_same_commit_is_one_life(builder, monkeypatch):
    body = "Entry: `src/a.py`. Helper: `src/b.py`. Later: `src/c.py`. Wrong from the start: `docs/none/x.md`.\n" + LONG
    builder.commit({"src/a.py": "x", "src/b.py": "x", "src/c.py": "x", "docs/y.md": "x"}, days=1)
    c1 = builder.commit({"CLAUDE.md": body}, days=1)
    c2 = builder.commit(delete=["src/b.py"], days=10)  # stale before the move
    c3 = builder.commit({"CLAUDE.md": "See AGENTS.md\n", "AGENTS.md": "New head.\n" + body}, days=10)  # the move: not a git rename
    c4 = builder.commit(delete=["src/c.py"], days=10)  # breaks after the move
    c5 = builder.commit({"AGENTS.md": "New head.\n" + body.replace(" Helper: `src/b.py`.", "")}, days=10)
    _, r = run(builder, monkeypatch, 200)
    rows = [x for x in r["rows"] if x["ctype"] == "path"]
    assert sorted(x["target"] for x in rows) == ["docs/none/x.md", "src/a.py", "src/b.py", "src/c.py"]  # nothing is born twice
    by = {x["target"]: x for x in rows}
    assert all(x["born_sha"] == c1 and x["fid"] == "CLAUDE.md#" + c3[:12] and x["last_fid"] == "AGENTS.md" and not x["last_file_ended"] for x in rows)
    assert by["src/a.py"]["event"] == "still_true" and abs(by["src/a.py"]["event_days"] - 40) < 0.01 and [m[1] for m in by["src/a.py"]["moves"]] == ["AGENTS.md"]
    assert (by["src/b.py"]["event_sha"], by["src/b.py"]["repair"], by["src/b.py"]["repair_sha"]) == (c2, "removed", c5)  # the move repaired nothing
    assert by["src/c.py"]["event_sha"] == c4
    assert r["stats"]["moved_claims"] == 4


def test_a_copy_removed_while_the_other_note_still_says_it_is_merged_not_repaired(builder, monkeypatch):
    builder.commit({"src/a.py": "x", "src/b.py": "x"}, days=1)
    builder.commit({"CLAUDE.md": "Entry: `src/a.py`, `src/b.py`.\n" + LONG, "AGENTS.md": "Something else. `src/b.py` and `src/a.py`.\n" + "Another text about other things entirely.\n" * 9}, days=1)
    builder.commit(delete=["src/b.py"], days=5)
    builder.commit({"CLAUDE.md": "Shorter now.\n" + LONG}, days=5)
    _, r = run(builder, monkeypatch, 200)
    by = {(x["file"], x["target"]): x for x in r["rows"]}
    assert (by[("CLAUDE.md", "src/a.py")]["event"], by[("CLAUDE.md", "src/a.py")]["moved"]) == ("removed_true", True)
    assert by[("CLAUDE.md", "src/b.py")]["repair"] == "merged" and by[("AGENTS.md", "src/b.py")]["repair"] == "still_false"


def test_a_file_renamed_into_one_beyond_the_cap_was_not_deleted(builder, monkeypatch):
    from ntr import head

    monkeypatch.setattr(head, "MAX_FILES", 1)
    builder.commit({"src/a.py": "x", "AGENTS.md": "Root: `src/a.py`.\n" + LONG, "pkg/CLAUDE.md": "Package note: `src/a.py`.\n" + "One more sentence on the package.\n" * 12}, days=1)
    builder.commit(rename=[("pkg/CLAUDE.md", "pkg/AGENTS.md")], days=3)
    _, r = run(builder, monkeypatch, 200)
    assert {x["fid"] for x in r["files"]} == {"AGENTS.md"} and r["ended_files"] == []
    assert r["stats"]["ended"]["renamed_into_a_file_not_followed"] == 1


def test_a_claim_matched_exactly_that_is_later_found_only_elsewhere_is_dated(builder, monkeypatch):
    builder.commit({"src/auth/login.py": "x"}, days=1)
    builder.commit({"AGENTS.md": "Login is in `auth/login.py` and `src/auth/login.py`.\n" + LONG}, days=1)
    builder.commit(rename=[("src/auth/login.py", "legacy/src/auth/login.py")], days=7)
    _, r = run(builder, monkeypatch, 200)
    x = next(x for x in r["rows"] if x["target"] == "src/auth/login.py")
    assert x["event"] == "still_true" and abs(x["loose_days"] - 7) < 0.01 and x["head_reason"] == "suffix"
