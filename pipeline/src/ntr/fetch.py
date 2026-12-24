"""Clone the sampled repositories cheaply: bare, blob-less, default branch only.

Small and medium repositories get their full commit/tree history (no blobs).
Very large ones are cut with --shallow-since a month before the oldest
instruction file appeared, which is all the history the study needs.

Run:  python -m ntr.fetch [N_WORKERS]
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import gh
from .gitrepo import Repo, clone
from .paths import CLONE_DIR, OUT_DIR, SAMPLE_DIR, WORKERS

BIG_REPO_KB = 300_000  # GitHub "size" above which history is cut with --shallow-since
MAX_IFILES = 10


def clone_dir(full_name: str) -> Path:
    return CLONE_DIR / (full_name.replace("/", "__") + ".git")


def file_history_api(full_name: str, branch: str, path: str) -> dict:
    """Commits touching `path` on the default branch: count, first and last date (2 API calls)."""
    r = gh.api(f"repos/{full_name}/commits", {"path": path, "sha": branch, "per_page": 1})
    if r["status"] != 200 or not r["body"]:
        return {"path": path, "n_commits": 0, "first": None, "last": None}
    last_date = r["body"][0]["commit"]["committer"]["date"]
    m = re.search(r'[?&]page=(\d+)[^>]*>;\s*rel="last"', r["headers"].get("link", ""))
    n = int(m.group(1)) if m else 1
    first_date = last_date
    if n > 1:
        r2 = gh.api(f"repos/{full_name}/commits", {"path": path, "sha": branch, "per_page": 1, "page": n})
        if r2["status"] == 200 and r2["body"]:
            first_date = r2["body"][0]["commit"]["committer"]["date"]
    return {"path": path, "n_commits": n, "first": first_date, "last": last_date}


def du_kb(path: Path) -> int:
    out = subprocess.run(["du", "-sk", str(path)], capture_output=True, text=True).stdout.split()
    return int(out[0]) if out else 0


def fetch_one(meta: dict) -> dict:
    name = meta["full_name"]
    dest = clone_dir(name)
    files = sorted(meta["ifiles"], key=lambda f: (f["path"].count("/"), f["path"]))[:MAX_IFILES]
    hist = [file_history_api(name, meta["default_branch"], f["path"]) for f in files]
    rec = {"full_name": name, "size_kb": meta.get("size_kb"), "api_file_history": hist}
    firsts = [h["first"] for h in hist if h["first"]]
    shallow_since = None
    if (meta.get("size_kb") or 0) > BIG_REPO_KB and firsts:
        d = datetime.fromisoformat(min(firsts).replace("Z", "+00:00")) - timedelta(days=30)
        shallow_since = d.astimezone(timezone.utc).strftime("%Y-%m-%d")
    rec["mode"] = f"shallow-since {shallow_since}" if shallow_since else "full"
    if dest.exists() and (dest / "HEAD").exists() and (dest / ".ntr_done").exists():
        rec.update(json.loads((dest / ".ntr_done").read_text()))
        rec["cached_clone"] = True
        return rec
    if dest.exists():
        subprocess.run(["gio", "trash", str(dest)], capture_output=True)
    t0 = time.monotonic()
    try:
        p = clone(f"https://github.com/{name}.git", dest, shallow_since=shallow_since)
        ok, err = p.returncode == 0, p.stderr.decode(errors="replace")[-300:]
    except subprocess.TimeoutExpired:
        ok, err = False, "timeout"
    secs = round(time.monotonic() - t0, 1)
    info = {"ok": ok, "clone_seconds": secs, "error": None if ok else err}
    if ok:
        repo = Repo(dest)
        chain = repo.first_parent_chain()
        info.update(head=repo.head(), n_first_parent=len(chain), shallow=bool(repo.shallow_commits()), disk_kb_after_clone=du_kb(dest),
                    head_time=chain[-1][1] if chain else None, first_time=chain[0][1] if chain else None)
        (dest / ".ntr_done").write_text(json.dumps(info))
    rec.update(info)
    return rec


def main(argv: list[str]) -> None:
    workers = min(WORKERS, int(argv[0])) if argv else WORKERS
    sample = json.loads((SAMPLE_DIR / "sample.json").read_text())["repos"]
    CLONE_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / "clones.jsonl"
    t0 = time.monotonic()
    with ThreadPoolExecutor(workers) as ex, out.open("w") as f:
        for i, rec in enumerate(ex.map(fetch_one, sample)):
            f.write(json.dumps(rec) + "\n")
            f.flush()
            print(i + 1, rec["full_name"], rec["mode"], rec.get("ok"), rec.get("clone_seconds"), rec.get("disk_kb_after_clone"), flush=True)
    print("total wall seconds", round(time.monotonic() - t0), "api", gh.STATS, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
