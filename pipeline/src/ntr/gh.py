"""Read-only, disk-cached access to the GitHub API through the `gh` CLI.

Every response is cached under ``data/cache/gh/`` keyed by the request, so a
request is never sent twice. Only GET requests are ever made.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

from .paths import CACHE_DIR

# Minimum spacing between uncached requests, per rate-limit bucket (seconds).
# code search: 10/min, search: 30/min, core: 5000/h.
_SPACING = {"code_search": 6.6, "search": 2.2, "core": 0.05}
_last_call: dict[str, float] = {}

STATS = {"cached": 0, "fetched": 0, "by_bucket": {}}


def _key(endpoint: str, params: dict[str, Any] | None) -> str:
    blob = json.dumps([endpoint, sorted((params or {}).items())], sort_keys=True)
    return hashlib.sha1(blob.encode()).hexdigest()


def _parse(raw: str) -> dict[str, Any]:
    head, _, body = raw.partition("\r\n\r\n")
    if not _:
        head, _, body = raw.partition("\n\n")
    lines = head.splitlines()
    status = int(lines[0].split()[1]) if lines and lines[0].startswith("HTTP/") else 0
    headers = {}
    for line in lines[1:]:
        k, sep, v = line.partition(":")
        if sep:
            headers[k.strip().lower()] = v.strip()
    try:
        parsed = json.loads(body) if body.strip() else None
    except json.JSONDecodeError:
        parsed = {"_raw": body[:2000]}
    return {"status": status, "headers": headers, "body": parsed}


def _blocked(res: dict[str, Any]) -> bool:
    """A repository that GitHub has closed to everybody answers 403 for ever; a rate limit answers 403, too, but passes."""
    b = res.get("body")
    return res["status"] == 403 and isinstance(b, dict) and ("block" in b or "access blocked" in str(b.get("message", "")).lower())


def _github_answers() -> bool:
    try:
        return _parse(subprocess.run(["gh", "api", "-i", "-X", "GET", "rate_limit"], capture_output=True, text=True, timeout=60).stdout)["status"] == 200
    except subprocess.TimeoutExpired:
        return False


def cached(endpoint: str, params: dict[str, Any] | None = None, bucket: str = "core") -> dict[str, Any]:
    """An answer that is already on disk. Raises FileNotFoundError when it is not; never asks the network."""
    return json.loads((CACHE_DIR / "gh" / bucket / (_key(endpoint, params) + ".json")).read_text())


def api(
    endpoint: str,
    params: dict[str, Any] | None = None,
    bucket: str = "core",
    reduce: Callable[[Any], Any] | None = None,
    cache_dir: Path | None = None,
) -> dict[str, Any]:
    """GET ``endpoint`` with query ``params``. Returns {status, headers, body}.

    ``reduce`` optionally shrinks a successful body before it is cached (used
    for very large recursive tree listings). 404/409/451 responses are cached
    too (they are answers); rate-limit and server errors are retried.
    """
    cdir = (cache_dir or CACHE_DIR) / "gh" / bucket
    cdir.mkdir(parents=True, exist_ok=True)
    cfile = cdir / (_key(endpoint, params) + ".json")
    if cfile.exists():
        STATS["cached"] += 1
        return json.loads(cfile.read_text())

    cmd = ["gh", "api", "-i", "-X", "GET", endpoint, "-H", "Accept: application/vnd.github+json"]
    for k, v in (params or {}).items():
        cmd += ["-f", f"{k}={v}"]

    for attempt in range(6):
        wait = _SPACING.get(bucket, 0.05) - (time.monotonic() - _last_call.get(bucket, 0.0))
        if wait > 0:
            time.sleep(wait)
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=180).stdout
        except subprocess.TimeoutExpired:
            out = ""
        _last_call[bucket] = time.monotonic()
        res = _parse(out)
        status = res["status"]
        if status in (200, 404, 409, 422, 451) or _blocked(res):
            break
        if status in (403, 429):
            h = res["headers"]
            retry_after = int(h.get("retry-after", "0") or 0)
            reset = int(h.get("x-ratelimit-reset", "0") or 0)
            remaining = h.get("x-ratelimit-remaining")
            delay = retry_after or (max(0, reset - int(time.time())) + 2 if remaining == "0" else 30 * (attempt + 1))
            time.sleep(min(delay, 900))
            continue
        time.sleep(5 * (attempt + 1))
    else:
        if not (res["status"] >= 500 and _github_answers()):
            raise RuntimeError(f"gh api failed after retries: {endpoint} {params} status={res['status']}")
        # GitHub works and fails on this one request every time: that is its answer, and it is kept like any other

    STATS["fetched"] += 1
    STATS["by_bucket"][bucket] = STATS["by_bucket"].get(bucket, 0) + 1
    if reduce is not None and res["status"] == 200:
        res["body"] = reduce(res["body"])
    keep = ("link", "x-ratelimit-remaining", "x-ratelimit-reset", "date")
    res["headers"] = {k: v for k, v in res["headers"].items() if k in keep}
    res["request"] = {"endpoint": endpoint, "params": params or {}}
    tmp = cfile.with_name(f"{cfile.name}.tmp{os.getpid()}-{threading.get_ident()}")
    tmp.write_text(json.dumps(res))
    os.replace(tmp, cfile)  # a run that is killed here leaves no half answer behind
    return res
