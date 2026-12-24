import subprocess

import pytest

from ntr.gitrepo import Repo


class Builder:
    """Builds a small throwaway git repository, one commit at a time."""

    def __init__(self, path):
        self.path = path
        self.t = 1_700_000_000
        self._git("init", "-q", "-b", "main")

    def _git(self, *args, env=None):
        base = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "PATH": "/usr/bin:/bin",
                "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        base.update(env or {})
        return subprocess.run(["git", *args], cwd=self.path, check=True, capture_output=True, text=True, env=base).stdout.strip()

    def commit(self, files=None, delete=(), rename=(), days=1):
        """files: {path: text}; delete: paths; rename: [(old, new)]. Returns the commit sha."""
        for old, new in rename:
            (self.path / new).parent.mkdir(parents=True, exist_ok=True)
            self._git("mv", old, new)
        for p in delete:
            self._git("rm", "-q", "-r", p)
        for p, text in (files or {}).items():
            f = self.path / p
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        self._git("add", "-A")
        self.t += int(days * 86400)
        d = f"{self.t} +0000"
        self._git("commit", "-q", "--allow-empty", "-m", "c", env={"GIT_AUTHOR_DATE": d, "GIT_COMMITTER_DATE": d})
        return self._git("rev-parse", "HEAD")

    def repo(self):
        return Repo(self.path)


@pytest.fixture
def builder(tmp_path):
    return Builder(tmp_path)
