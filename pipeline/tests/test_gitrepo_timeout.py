"""A timed-out git command must not leave helper processes behind."""

import subprocess
import time

import pytest

from ntr import gitrepo

FAKE_GIT = """#!/usr/bin/env python3
# stand-in for git: starts a long-lived helper (as git fetch starts index-pack) and waits for it
import subprocess, sys
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
open(sys.argv[0] + ".child", "w").write(str(child.pid))
child.wait()
"""


def test_timeout_kills_the_whole_process_group(monkeypatch, tmp_path):
    fake = tmp_path / "git"
    fake.write_text(FAKE_GIT)
    fake.chmod(0o755)
    monkeypatch.setattr(gitrepo, "NICE", [])
    monkeypatch.setitem(gitrepo.GIT_ENV, "PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    with pytest.raises(subprocess.TimeoutExpired):
        gitrepo.run_git(["status"], timeout=2)
    pid = int((tmp_path / "git.child").read_text())
    time.sleep(0.3)
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    assert state == "" or state.startswith("Z")
