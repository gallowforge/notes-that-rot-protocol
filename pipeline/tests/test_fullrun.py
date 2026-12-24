"""The two lists of the full run. No test asks the network."""

import gzip
import json

import pytest

from ntr import fullrun, gh, sample


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("the network was asked")

    monkeypatch.setattr(gh.subprocess, "run", refuse)


# ---- the cohort list
def test_the_slice_and_the_pilot_are_left_out_and_the_order_is_fixed():
    cohort = [{"full_name": f"A/r{i}"} for i in range(50)]
    a = fullrun.cohort_order(cohort, {"a/r3", "a/r4"})
    assert a == fullrun.cohort_order(list(reversed(cohort)), {"a/r3", "a/r4"}) and len(a) == 48
    b = fullrun.cohort_order(cohort, {"a/r3", "a/r4"}, {"a/r7"})
    assert b == [m for m in a if m["full_name"] != "A/r7"]  # the others keep their order: the next ones move up


# ---- the candidates
def listing(n=40):
    return [{"full_name": f"o/{lang}{i}", "stars": 60 if i % 2 else 5000, "language": lang, "cell_language": lang, "default_branch": "main"} for lang in ("Go", "Rust") for i in range(n)]


HITS = [{"full_name": f"c/s{i}", "fork": i == 0, "path": "AGENTS.md" if i != 1 else "tests/AGENTS.md"} for i in range(30)] + [{"full_name": "o/Go1", "fork": False, "path": "AGENTS.md"}]


def test_candidates_are_every_new_repository_once_in_an_order_that_does_not_depend_on_the_input():
    taken = {"o/go3", "c/s5"}
    a = fullrun.candidates(listing(), HITS, taken, 1)
    assert a == fullrun.candidates(list(reversed(listing())) + listing(3), list(reversed(HITS)), taken, 1) != fullrun.candidates(listing(), HITS, taken, 2)
    names = [c["full_name"].lower() for c in a]
    assert len(names) == len(set(names)) == 79 + 27 and not taken & set(names)
    assert {c["queue"] for c in a} == {"mid/Go", "mid/Rust", "popular/Go", "popular/Rust", "code_search"}
    assert [c["queue"] for c in a if c["full_name"] == "o/Go1"] == ["mid/Go"]  # found by both: once, where repository search listed it
    assert not {"c/s0", "c/s1"} & set(names)  # a fork, and a test fixture


def test_the_listing_is_read_from_disk_only(tmp_path, monkeypatch):
    monkeypatch.setattr(fullrun, "SAMPLE_DIR", tmp_path)
    monkeypatch.setattr(gh, "CACHE_DIR", tmp_path)
    (tmp_path / "frame_b.json").write_text(json.dumps({"cells": {"Go|50..150": {"page": 3}}}))
    with pytest.raises(FileNotFoundError):
        fullrun.listed()
    q = {"q": f"stars:50..150 language:Go archived:false fork:false pushed:>={sample.PUSHED_SINCE}", "per_page": 100, "page": 3, "sort": "stars"}
    f = tmp_path / "gh" / "search" / (gh._key("search/repositories", q) + ".json")
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"body": {"items": [raw("a/b")]}}))
    assert [(m["full_name"], m["cell_language"]) for m in fullrun.listed()] == [("a/b", "Go")]


# ---- one look-up
def raw(name, **kw):
    return {"full_name": name, "id": 1, "stargazers_count": 70, "language": "Go", "fork": False, "archived": False, "size": 9, "default_branch": "main", "pushed_at": "2026-05-01T00:00:00Z", **kw}


NOTE = {"path": "AGENTS.md", "mode": "100644", "blob": "b", "size": 500, "type": "AGENTS.md"}


def github(monkeypatch, repo, trees):
    asked = []

    def api(endpoint, *a, **k):
        asked.append(endpoint)
        return {"status": 200 if repo else 404, "body": repo}

    monkeypatch.setattr(gh, "api", api)
    monkeypatch.setattr(sample, "probe_tree", lambda name, branch: asked.append(f"{name}@{branch}") or trees.get(branch))
    return asked


@pytest.mark.parametrize("change, why", [({"fork": True}, "fork"), ({"archived": True}, "archived"), ({"disabled": True}, "disabled"), ({"mirror_url": "x"}, "mirror"),
                                         ({"is_template": True}, "template"), ({"pushed_at": "2025-12-31T23:59:59Z"}, "not_pushed_to_in_2026"), ({"pushed_at": None}, "not_pushed_to_in_2026")])
def test_every_condition_holds_for_both_frames(monkeypatch, change, why):
    github(monkeypatch, raw("a/b", **change), {"main": {"ifiles": [NOTE]}})
    assert fullrun.look_up({"full_name": "a/b", "branch": "main"}) == fullrun.look_up({"full_name": "a/b"}) == (why, None)


def test_a_look_up_that_succeeds_and_the_other_ways_to_fail(monkeypatch):
    c = {"full_name": "a/b", "branch": "main"}
    asked = github(monkeypatch, raw("new/name", pushed_at="2026-01-01T00:00:00Z"), {"main": {"ifiles": [NOTE]}})
    assert fullrun.look_up(c) == ("ok", {"full_name": "new/name", "source": "fresh", "branch": "main", "size_kb": 9, "stars": 70, "language": "Go"})
    assert asked == ["a/b@main", "repos/a/b"]
    small, link = dict(NOTE, size=199), dict(NOTE, mode="120000")
    asked = github(monkeypatch, raw("a/b"), {"main": {"ifiles": [small, link]}})
    assert fullrun.look_up(c)[0] == "no_usable_instruction_file" and asked == ["a/b@main"]  # one call is enough for most
    assert fullrun.look_up({"full_name": "a/b"})[0] == "no_usable_instruction_file"
    github(monkeypatch, None, {})
    assert fullrun.look_up(c)[0] == "not_public_any_more"
    github(monkeypatch, raw("a/b"), {})
    assert fullrun.look_up(c)[0] == "no_file_listing"
    asked = github(monkeypatch, raw("a/b", default_branch="trunk"), {"main": {"ifiles": [NOTE]}, "trunk": {"ifiles": [NOTE]}})
    assert fullrun.look_up(c)[1]["branch"] == "trunk" and asked[-1] == "a/b@trunk"  # the default branch was renamed since the listing


# ---- the walk
def world(ok, stars=lambda name: 3, rename={}):
    def look(c):
        n = c["full_name"]
        return ("ok", {"full_name": rename.get(n, n), "stars": c.get("stars", stars(n))}) if ok(n) else ("archived", None)

    return look


def queue(name, n, **kw):
    return [{"queue": name, "full_name": f"{name.replace('/', '-')}/r{i}", **kw} for i in range(n)]


def test_the_walk_keeps_the_first_eligible_ones_with_the_languages_in_turn():
    c = queue("popular/Go", 20, stars=5000) + queue("popular/Rust", 20, stars=5000) + queue("mid/Go", 20, stars=60) + queue("code_search", 20)
    ok = lambda n: not n.endswith("/r1")
    rows, dec, log = fullrun.walk(c, set(), {"small": 3, "mid": 4, "popular": 5}, world(ok))
    names = {b: sorted(m["full_name"] for m in rows if m["band"] == b) for b in ("small", "mid", "popular")}
    assert names["popular"] == ["popular-Go/r0", "popular-Go/r2", "popular-Go/r3", "popular-Rust/r0", "popular-Rust/r2"]
    assert names["mid"] == ["mid-Go/r0", "mid-Go/r2", "mid-Go/r3", "mid-Go/r4"] and names["small"] == ["code_search/r0", "code_search/r2", "code_search/r3"]
    assert log["short"] == {"small": 0, "mid": 0, "popular": 0} and log["outcomes"] == {"ok": 12, "archived": 4} and len(dec) == log["looked_at"] == 16
    for ahead in (1, 50):  # how many are asked at once changes nothing
        assert fullrun.walk(c, set(), {"small": 3, "mid": 4, "popular": 5}, world(ok), ahead)[:2] == (rows, dec)


def test_a_repository_already_in_the_study_is_not_taken_again_under_a_new_name():
    c = queue("code_search", 4)
    rows, dec, _ = fullrun.walk(c, {"old/one"}, {"small": 2}, world(lambda n: True, rename={"code_search/r0": "Old/One", "code_search/r2": "code_search/r1"}))
    assert sorted(m["full_name"] for m in rows) == ["code_search/r1", "code_search/r3"] and [d["outcome"] for d in dec] == ["already_in_the_study", "ok", "already_in_the_study", "ok"]


def test_a_band_that_runs_out_is_filled_first_from_code_search_and_then_from_the_next_band():
    stars = lambda n: 5000 if n in ("code_search/r0", "code_search/r3") else 60 if n == "code_search/r1" else 3
    c = queue("popular/Go", 1, stars=5000) + queue("mid/Go", 6, stars=60) + queue("code_search", 8)
    rows, _, log = fullrun.walk(c, set(), {"small": 2, "mid": 3, "popular": 5}, world(lambda n: True, stars))
    by = {b: sorted(m["full_name"] for m in rows if m["band"] == b) for b in ("small", "mid", "popular")}
    assert by["popular"] == ["code_search/r0", "code_search/r3", "popular-Go/r0"]  # one from the list, two that code search had put by
    assert log["short"] == {"small": 0, "mid": 0, "popular": 2} and log["popular_filled_from_mid"] == 2 and len(by["mid"]) == 5 and len(rows) == 10


def test_when_everything_runs_out_the_sample_is_smaller_and_the_log_says_so():
    rows, _, log = fullrun.walk(queue("mid/Go", 2, stars=60) + queue("code_search", 1), set(), {"small": 4, "mid": 1, "popular": 3}, world(lambda n: True))
    assert len(rows) == 3 and log["kept"] == {"small": 1, "mid": 2, "popular": 0} and log["short"] == {"small": 3, "mid": 0, "popular": 3} and log["small_filled_from_mid"] == 1


# ---- the commands
def test_the_three_commands(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fullrun, "SAMPLE_DIR", tmp_path)
    put = lambda f, names: (tmp_path / f).write_text("".join(json.dumps({"full_name": n}) + "\n" for n in names))
    put("cohort.jsonl", [f"k/r{i}" for i in range(9)])
    put("calibration_slice.jsonl", ["K/r1"])
    put("fresh_pilot.jsonl", ["K/r2", "o/go0"])
    monkeypatch.setattr(fullrun, "N", 5)
    fullrun.main(["cohort"])
    assert len(fullrun.read("full_cohort.jsonl")) == 5 and not {"k/r1", "k/r2"} & fullrun.names_in("full_cohort.jsonl")
    monkeypatch.setattr(fullrun, "listed", listing)
    (tmp_path / "frame_a.json").write_text(json.dumps({"hits": HITS}))
    fullrun.main(["candidates"])
    h = capsys.readouterr().out.split("SHA-256 ")[-1][:64]
    assert h == __import__("hashlib").sha256((tmp_path / "fresh_candidates.jsonl").read_bytes()).hexdigest()
    look = world(lambda n: True)
    monkeypatch.setattr(fullrun.walk, "__defaults__", (look, 8))
    fullrun.main(["fresh"])
    rows = fullrun.read("full_fresh.jsonl")
    assert len(rows) == 5 and [sum(m["band"] == b for m in rows) for b in ("small", "mid", "popular")] == [1, 1, 3]
    assert json.loads((tmp_path / "full_fresh_log.json").read_text())["looked_at"] == len(fullrun.read("full_fresh_decisions.jsonl")) == 5
    with pytest.raises(SystemExit):
        fullrun.main([])


def test_the_file_listing_of_a_repository(monkeypatch):
    answers = {("a/b", True): (200, {"truncated": False, "tree": [{"path": "AGENTS.md", "mode": "100644", "sha": "1", "size": 300}, {"path": "x.py", "mode": "100644", "sha": "2"}]}),
               ("a/big", True): (200, {"truncated": True, "tree": [{"path": "a/AGENTS.md", "mode": "100644", "sha": "1", "size": 300}]}),
               ("a/big", False): (200, {"truncated": False, "tree": [{"path": "a/AGENTS.md", "mode": "100644", "sha": "1", "size": 300}, {"path": "CLAUDE.md", "mode": "100644", "sha": "3", "size": 250}]}),
               ("a/huge", True): (200, {"truncated": True, "tree": []}), ("a/huge", False): (404, None), ("a/empty", True): (409, None)}

    def api(endpoint, params=None, reduce=None, **k):
        status, body = answers[(endpoint[len("repos/"):].split("/git/")[0], bool(params))]
        return {"status": status, "body": reduce(body) if status == 200 else body}

    monkeypatch.setattr(gh, "api", api)
    assert [f["path"] for f in sample.probe_tree("a/b", "main")["ifiles"]] == ["AGENTS.md"]
    assert [f["path"] for f in sample.probe_tree("a/big", "main")["ifiles"]] == ["a/AGENTS.md", "CLAUDE.md"]  # cut short: the top folder is asked for too
    assert sample.probe_tree("a/huge", "main")["ifiles"] == [] and sample.probe_tree("a/empty", "main") is None
    with pytest.raises(ValueError):
        sample.band_of(-1)


# ---- the second attempt
def test_a_repository_that_met_a_time_limit_gets_one_second_attempt(tmp_path, monkeypatch):
    monkeypatch.setattr(fullrun, "DATA_DIR", tmp_path)
    monkeypatch.setattr(fullrun, "SAMPLE_DIR", tmp_path)
    repos = tmp_path / "stream" / "r" / "repos"
    repos.mkdir(parents=True)

    def put(name, **record):
        (repos / f"{name}.json.gz").write_bytes(gzip.compress(json.dumps({"meta": {"full_name": name}, **record}).encode()))

    put("slow-clone", error="clone_timeout")
    put("slow-walk", history={"stats": {"timeout": True}})
    put("too-large", error="clone_too_large")
    put("gone", error="gone: 404")
    put("fine", history={"stats": {"timeout": False}})
    put("no-history", history=None)
    names = lambda: [json.loads(x)["full_name"] for x in (tmp_path / "r_again.jsonl").open()]
    fullrun.main(["again", "r"])
    assert names() == ["slow-clone", "slow-walk"]
    assert sorted(f.name for f in repos.iterdir()) == ["fine.json.gz", "gone.json.gz", "no-history.json.gz", "too-large.json.gz"]
    put("slow-clone", error="clone_timeout")  # the second attempt met the limit too: it stays
    put("slow-walk", history={"stats": {"timeout": False}})
    fullrun.main(["again", "r"])
    assert names() == ["slow-clone", "slow-walk"] and (repos / "slow-clone.json.gz").exists() and (repos / "slow-walk.json.gz").exists()
    with pytest.raises(SystemExit):
        fullrun.main(["again"])
