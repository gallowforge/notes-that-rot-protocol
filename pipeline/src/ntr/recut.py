"""Second replication column: the replication mode on clones cut the way the published study cut them.

Ghimire and Damian clone with `--shallow-since` = the creation of the first context file minus two days. Git makes
every commit with at least one parent older than the limit a boundary and drops ALL its parents, so a merge of a
branch that was started earlier hides the branch's own commits too. The calibration run uses full histories (or a
much earlier limit for very large repositories). Running the same replication code on both separates two questions:
were the definitions reproduced (cut clone against their table), and what does the cut do to the numbers (cut
against full).

    python -m ntr.recut RUN      reads data/stream/RUN, writes data/stream/RUN/recut/<repo>.json (resumes)
"""

from __future__ import annotations

import gzip
import json
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

from .gitrepo import Repo, run_git
from .stream import only_one
from .paths import DATA_DIR, WORKERS
from .replicate import replicate_repo

SCRATCH = DATA_DIR / "scratch" / "recut"


def one(src: str, out: str) -> str:
    d = json.load(gzip.open(src))
    if "replication" not in d:
        return "skipped"
    name, g = d["meta"]["full_name"], d["meta"]["gd"]
    since = (datetime.fromtimestamp(g["ctx_created"], timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d")
    dest = SCRATCH / (name.replace("/", "__") + ".git")
    assert dest.parent == SCRATCH and ".." not in name and not dest.is_symlink()
    if dest.is_dir():
        shutil.rmtree(dest)  # left by an interrupted run of this module: only this module writes here
    try:
        p = run_git(["clone", "--bare", "--filter=blob:none", "--single-branch", "--no-tags", "--quiet", f"--shallow-since={since}", f"https://github.com/{name}", str(dest)], timeout=900)
        if p.returncode:
            res = {"repo": name, "since": since, "error": p.stderr.decode(errors="replace")[-200:]}
        else:
            rep = replicate_repo(Repo(dest), name, g["files"], g["scanned_at"], g["ctx_created"])
            res = {"repo": name, "since": since, "snapshot_at": rep["snapshot_at"], "claims": rep["claims"]}
    except Exception as e:
        res = {"repo": name, "since": since, "error": f"{type(e).__name__}: {str(e)[:200]}"}
    finally:
        if dest.is_dir():
            shutil.rmtree(dest)
    with open(out, "w") as f:
        json.dump(res, f)
    return "error" if "error" in res else "ok"


def main(argv: list[str]) -> None:
    lock = only_one()  # noqa: F841
    rd = DATA_DIR / "stream" / argv[0]
    od = rd / "recut"
    od.mkdir(exist_ok=True)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    todo = [(str(f), str(od / f.name.replace(".json.gz", ".json"))) for f in sorted((rd / "repos").glob("*.json.gz")) if not (od / f.name.replace(".json.gz", ".json")).exists()]
    print(len(todo), "to do", flush=True)
    n = {}
    with ProcessPoolExecutor(WORKERS) as ex:
        for i, fut in enumerate(as_completed([ex.submit(one, *t) for t in todo]), 1):
            r = fut.result()
            n[r] = n.get(r, 0) + 1
            if i % 25 == 0 or i == len(todo):
                print(i, n, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
