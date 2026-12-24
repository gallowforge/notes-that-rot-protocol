"""Draw the pilot sample of repositories. Fully repeatable from the cache.

Two frames (see PILOT.md / SAMPLING notes written to data/sample/):

Frame A, "code search": GitHub code search for instruction files by file
  name, sliced by file size. Finds mostly small repositories.
Frame B, "repository probe": GitHub repository search sliced by primary
  language and star band; a seeded random subset is probed (one recursive tree
  listing each) for instruction files. Finds the mid and popular bands.

Run:  python -m ntr.sample all
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

from . import gh
from .ifiles import classify
from .paths import SAMPLE_DIR, WORKERS

SEED = 20261224
PUSHED_SINCE = "2026-01-01"
MIN_FILE_BYTES = 200

CODE_QUERIES = {
    "AGENTS.md": ("filename:AGENTS.md", 2),
    "CLAUDE.md": ("filename:CLAUDE.md", 2),
    "GEMINI.md": ("filename:GEMINI.md", 2),
    ".cursorrules": ("filename:.cursorrules", 2),
    "copilot-instructions.md": ("filename:copilot-instructions.md path:.github", 2),
    ".cursor/rules/*.mdc": ("path:.cursor/rules extension:mdc", 1),
    ".windsurfrules": ("filename:.windsurfrules", 1),
    ".clinerules": ("filename:.clinerules", 1),
}
SIZE_SLICES = ["200..1500", "1501..4000", "4001..10000", ">10000"]

LANGUAGES = ["Python", "TypeScript", "JavaScript", "Go", "Rust", "Java", "C++", "C#", "Ruby", "PHP", "Swift", "Kotlin"]
STAR_SLICES = ["50..150", "151..400", "401..1000", "1001..3000", "3001..10000", ">10000"]
PROBES_PER_CELL = 12

BANDS = {"small": (0, 49), "mid": (50, 1000), "popular": (1001, 10**9)}
TARGET = {"small": 75, "mid": 65, "popular": 75}  # over-draw: ~215, near-duplicates are dropped later
SMALL_METADATA_LOOKUPS = 320


def band_of(stars: int) -> str:
    for name, (lo, hi) in BANDS.items():
        if lo <= stars <= hi:
            return name
    raise ValueError(stars)


def frame_a() -> dict:
    """Code search. Returns {hits: [...], totals: {...}}."""
    hits, totals = [], {}
    for ftype, (q, pages) in CODE_QUERIES.items():
        r = gh.api("search/code", {"q": q, "per_page": 1, "page": 1}, bucket="code_search")
        totals[ftype] = {"all_sizes": r["body"].get("total_count"), "incomplete": r["body"].get("incomplete_results")}
        for sl in SIZE_SLICES:
            for page in range(1, pages + 1):
                r = gh.api("search/code", {"q": f"{q} size:{sl}", "per_page": 100, "page": page}, bucket="code_search")
                body = r["body"] or {}
                if page == 1:
                    totals[ftype][f"size:{sl}"] = body.get("total_count")
                for it in body.get("items", []):
                    repo = it["repository"]
                    hits.append(
                        {
                            "full_name": repo["full_name"],
                            "fork": repo["fork"],
                            "path": it["path"],
                            "blob": it["sha"],
                            "query_type": ftype,
                            "size_slice": sl,
                        }
                    )
    return {"hits": hits, "totals": totals}


def _reduce_tree(body: dict) -> dict:
    entries = body.get("tree", [])
    keep = []
    for e in entries:
        t = classify(e["path"])
        if t:
            keep.append({"path": e["path"], "mode": e["mode"], "blob": e["sha"], "size": e.get("size"), "type": t})
    return {"n_entries": len(entries), "truncated": body.get("truncated", False), "ifiles": keep}


def probe_tree(full_name: str, branch: str) -> dict | None:
    """Instruction files in the default-branch tree of a repository (1-2 API calls)."""
    r = gh.api(f"repos/{full_name}/git/trees/{branch}", {"recursive": 1}, reduce=_reduce_tree)
    if r["status"] != 200:
        return None
    out = r["body"]
    if out["truncated"]:
        r2 = gh.api(f"repos/{full_name}/git/trees/{branch}", {}, reduce=_reduce_tree)
        if r2["status"] == 200:
            seen = {e["path"] for e in out["ifiles"]}
            out = dict(out, ifiles=out["ifiles"] + [e for e in r2["body"]["ifiles"] if e["path"] not in seen])
    return out


def _usable(ifiles: list[dict]) -> list[dict]:
    """Regular files (no symlinks) of at least MIN_FILE_BYTES."""
    return [e for e in ifiles if e["mode"] in ("100644", "100755") and (e.get("size") or 0) >= MIN_FILE_BYTES]


def frame_b(rng: random.Random) -> dict:
    """Repository search by language x star slice, then probe a random subset."""
    listed, picks, cells = [], [], {}
    for lang in LANGUAGES:
        for sl in STAR_SLICES:
            page = rng.randint(1, 10)
            q = f"stars:{sl} language:{lang} archived:false fork:false pushed:>={PUSHED_SINCE}"
            r = gh.api("search/repositories", {"q": q, "per_page": 100, "page": page, "sort": "stars"}, bucket="search")
            body = r["body"] or {}
            items = body.get("items", [])
            if not items and page != 1:  # slice has fewer than `page` pages: fall back to page 1
                page = 1
                r = gh.api("search/repositories", {"q": q, "per_page": 100, "page": 1, "sort": "stars"}, bucket="search")
                body = r["body"] or {}
                items = body.get("items", [])
            cells[f"{lang}|{sl}"] = {"total_count": body.get("total_count"), "page": page, "listed": len(items)}
            repos = [_meta(it) for it in items if not it["fork"] and not it["archived"]]
            listed += repos
            picks += [(m, f"{lang}|{sl}") for m in rng.sample(repos, min(PROBES_PER_CELL, len(repos)))]

    def probe(item: tuple[dict, str]) -> dict:
        m, cell = item
        tree = probe_tree(m["full_name"], m["default_branch"])
        rec = dict(m, cell=cell, probe_ok=tree is not None)
        if tree is not None:
            rec.update(n_entries=tree["n_entries"], truncated=tree["truncated"], ifiles=_usable(tree["ifiles"]), n_ifiles_any=len(tree["ifiles"]))
        return rec

    with ThreadPoolExecutor(WORKERS) as ex:  # all random choices were made above, so the order of probing does not matter
        probed = list(ex.map(probe, picks))
    return {"cells": cells, "n_listed": len(listed), "probed": probed}


def _meta(it: dict) -> dict:
    return {
        "full_name": it["full_name"],
        "id": it["id"],
        "stars": it["stargazers_count"],
        "language": it.get("language"),
        "fork": it["fork"],
        "archived": it["archived"],
        "disabled": it.get("disabled", False),
        "size_kb": it.get("size"),
        "default_branch": it["default_branch"],
        "created_at": it.get("created_at"),
        "pushed_at": it.get("pushed_at"),
        "is_template": it.get("is_template", False),
        "mirror_url": it.get("mirror_url"),
    }


def frame_a_metadata(hits: list[dict], rng: random.Random) -> list[dict]:
    """Repository metadata + tree probe for a seeded random subset of code-search repos."""
    names = sorted({h["full_name"] for h in hits if not h["fork"] and classify(h["path"])})
    rng.shuffle(names)
    def look(name: str) -> dict | None:
        r = gh.api(f"repos/{name}")
        if r["status"] != 200:
            return None
        m = _meta(r["body"])
        if m["fork"] or m["archived"] or m["disabled"] or m["mirror_url"]:
            return None
        tree = probe_tree(m["full_name"], m["default_branch"])
        if tree is None:
            return None
        return dict(m, cell="code_search", probe_ok=True, n_entries=tree["n_entries"], truncated=tree["truncated"],
                    ifiles=_usable(tree["ifiles"]), n_ifiles_any=len(tree["ifiles"]))

    with ThreadPoolExecutor(WORKERS) as ex:
        return [m for m in ex.map(look, names[:SMALL_METADATA_LOOKUPS]) if m]


def draw(cands: list[dict], blob_repos: dict[str, set], rng: random.Random) -> tuple[list[dict], dict]:
    """Stratified draw: star band x language round-robin, balancing file types."""
    log = Counter()
    pool = []
    seen = set()
    for c in cands:
        if c["full_name"] in seen:
            continue
        seen.add(c["full_name"])
        files = c.get("ifiles") or []
        if not files:
            log["no_usable_instruction_file"] += 1
            continue
        uniq = [f for f in files if len(blob_repos.get(f["blob"], ())) <= 1]
        log["files_dropped_same_blob_in_other_repo"] += len(files) - len(uniq)
        if not uniq:
            log["repos_dropped_all_files_duplicate"] += 1
            continue
        if c.get("is_template"):
            log["repos_dropped_template"] += 1
            continue
        pool.append(dict(c, ifiles=uniq, band=band_of(c["stars"])))

    sample, type_count = [], Counter()
    for band, target in TARGET.items():
        by_lang = defaultdict(list)
        for c in pool:
            if c["band"] == band:
                by_lang[c["language"] or "(none)"].append(c)
        for lst in by_lang.values():
            lst.sort(key=lambda c: c["full_name"])
            rng.shuffle(lst)
        langs = sorted(by_lang, key=lambda l: (len(by_lang[l]), l))  # rarest language first
        picked = 0
        while picked < target and any(by_lang.values()):
            for lang in langs:
                lst = by_lang[lang]
                if not lst or picked >= target:
                    continue
                # prefer the candidate whose main file type is least represented so far
                best = min(range(len(lst)), key=lambda i: (min(type_count[f["type"]] for f in lst[i]["ifiles"]), i))
                c = lst.pop(best)
                for t in {f["type"] for f in c["ifiles"]}:
                    type_count[t] += 1
                sample.append(c)
                picked += 1
        log[f"drawn_{band}"] = picked
        log[f"pool_{band}"] = sum(1 for c in pool if c["band"] == band)
    return sample, dict(log)


def main(argv: list[str]) -> None:
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    a = frame_a()
    (SAMPLE_DIR / "frame_a.json").write_text(json.dumps(a))
    print("frame A hits", len(a["hits"]), "repos", len({h["full_name"] for h in a["hits"]}), flush=True)
    b = frame_b(rng)
    (SAMPLE_DIR / "frame_b.json").write_text(json.dumps(b))
    print("frame B probed", len(b["probed"]), "with file", sum(1 for p in b["probed"] if p.get("ifiles")), flush=True)
    am = frame_a_metadata(a["hits"], rng)
    (SAMPLE_DIR / "frame_a_meta.json").write_text(json.dumps(am))
    print("frame A metadata", len(am), flush=True)

    # blob hash -> set of repositories it was seen in (exact-duplicate detection across all candidates seen)
    blob_repos: dict[str, set] = defaultdict(set)
    for h in a["hits"]:
        blob_repos[h["blob"]].add(h["full_name"])
    for c in b["probed"] + am:
        for f in c.get("ifiles") or []:
            blob_repos[f["blob"]].add(c["full_name"])

    cands = [p for p in b["probed"] if p.get("probe_ok")] + am
    sample, log = draw(cands, blob_repos, rng)
    dup_blobs = sum(1 for s in blob_repos.values() if len(s) > 1)
    log.update(
        seed=SEED,
        frame_a_hits=len(a["hits"]),
        frame_a_repos=len({h["full_name"] for h in a["hits"]}),
        frame_a_fork_hits=sum(1 for h in a["hits"] if h["fork"]),
        frame_a_excluded_dir_hits=sum(1 for h in a["hits"] if not classify(h["path"])),
        frame_a_metadata_ok=len(am),
        frame_b_listed=b["n_listed"],
        frame_b_probed=len(b["probed"]),
        frame_b_probe_ok=sum(1 for p in b["probed"] if p.get("probe_ok")),
        frame_b_with_any_ifile=sum(1 for p in b["probed"] if p.get("n_ifiles_any")),
        frame_b_with_usable_ifile=sum(1 for p in b["probed"] if p.get("ifiles")),
        distinct_blobs_seen=len(blob_repos),
        blobs_seen_in_more_than_one_repo=dup_blobs,
        api_calls=gh.STATS,
    )
    (SAMPLE_DIR / "sample.json").write_text(json.dumps({"log": log, "repos": sample}, indent=1))
    print(json.dumps(log, indent=1))
    print("sample size", len(sample))


if __name__ == "__main__":
    main(sys.argv[1:])
