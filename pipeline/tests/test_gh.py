"""The cached reader of GitHub's API: what is an answer, what is a passing failure, and what a kill leaves behind."""

import json
import subprocess
from types import SimpleNamespace

import pytest

from ntr import gh


def answers(monkeypatch, tmp_path, outs):
    """`gh` answers with the given (status, body), one after the other; the last one is repeated. Returns the endpoints that were asked."""
    asked, left = [], list(outs)

    def run(cmd, **_):
        if "rate_limit" in cmd:
            asked.append("rate_limit")
            return SimpleNamespace(stdout="HTTP/2.0 200 OK\n\n{}")
        asked.append(cmd[6])
        x = left.pop(0) if len(left) > 1 else left[0]
        if x == "hangs":
            raise subprocess.TimeoutExpired(cmd, 180)
        return SimpleNamespace(stdout=f"HTTP/2.0 {x[0]} x\n\n{json.dumps(x[1])}" if x else "")

    monkeypatch.setattr(gh, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(gh.subprocess, "run", run)
    monkeypatch.setattr(gh.time, "sleep", lambda s: None)
    return asked


def test_a_repository_closed_by_github_is_an_answer_and_not_a_rate_limit(monkeypatch, tmp_path):
    asked = answers(monkeypatch, tmp_path, [(403, {"message": "Repository access blocked", "block": {"reason": "tos"}})])
    assert gh.api("repos/a/b")["status"] == 403 and gh.api("repos/a/b")["status"] == 403
    assert len(asked) == 1


def test_a_rate_limit_passes(monkeypatch, tmp_path):
    asked = answers(monkeypatch, tmp_path, [(403, {"message": "API rate limit exceeded"}), "hangs", (200, {"id": 1})])
    assert gh.api("repos/a/b")["body"] == {"id": 1} and len(asked) == 3


def test_one_request_that_always_fails_does_not_end_the_run(monkeypatch, tmp_path):
    asked = answers(monkeypatch, tmp_path, [(502, None)])
    assert gh.api("repos/a/b")["status"] == 502 and asked[-1] == "rate_limit"
    n = len(asked)
    assert gh.api("repos/a/b")["status"] == 502 and len(asked) == n


def test_a_dead_line_is_never_taken_for_an_answer(monkeypatch, tmp_path):
    answers(monkeypatch, tmp_path, [None])
    with pytest.raises(RuntimeError):
        gh.api("repos/a/b")
    assert not list(tmp_path.rglob("*.json*"))


def test_a_kill_while_an_answer_is_written_leaves_no_half_answer(monkeypatch, tmp_path):
    answers(monkeypatch, tmp_path, [(200, {"id": 1})])
    with monkeypatch.context() as m:
        m.setattr(gh.os, "replace", lambda a, b: (_ for _ in ()).throw(KeyboardInterrupt()))
        with pytest.raises(KeyboardInterrupt):
            gh.api("repos/a/b")
    assert not list(tmp_path.rglob("*.json"))
    assert gh.api("repos/a/b")["body"] == {"id": 1}
