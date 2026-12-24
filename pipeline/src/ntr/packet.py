"""Build the labelling packets for the validation (two independent model passes on the same sample).

  python -m ntr.packet build PACKET RUN [RUN ...]     draw the sample of one packet (PLANS) and write validation/PACKET/; a packet that exists is never written again
  python -m ntr.packet recall RUN [RUN ...]    draw the files for the end-to-end recall reading

The packet shows a labeller the claim, the lines around it at the commit that introduced it, links to that
commit on GitHub and a few raw lookups in that commit's file list. It never shows the pipeline's verdict
and never shows another labeller's answers. The key that links items to the pipeline's verdicts is written
outside the packet (validation/PACKET-key.jsonl) and must not be given to a labeller.

Three kinds of item: C = a claim at the commit that introduced it; E = a later commit that the pipeline says made a claim
false; S = a claim at the latest commit, mostly ones the pipeline calls STILL TRUE, to measure the staleness it misses.

Sampling is seeded, stratified by kind (path / command / version) and by the pipeline's verdict at the
introducing commit, and spread over repositories (no repository gives more than 3 claims to a stratum).
"""

from __future__ import annotations

import base64
import csv
import gzip
import json
import random
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from . import gh
from .extract import GRAMMAR_VERSION
from .history import HISTORY_VERSION
from .labels import still_stratum
from .paths import DATA_DIR, ROOT
from .policy import kind_of
from .study import excluded_files, seen_before, stream_files

FOLDER = ROOT / "validation"
SEED = 20261224
SHARE = {"true": 0.4, "false": 0.4, "nc": 0.2}  # claims, by the checker's answer when they were written


@dataclass
class Plan:
    """What one packet holds. Claims at the latest commit: strata at higher risk of an error are drawn more often; the key keeps each stratum's size, so the shares are
    weighted back. Some that the checker calls false are mixed in, so that the sheet does not give the answer away.
      elsewhere: once matched exactly, now found only at another place; changed: something it depends on changed since it was written; quiet: the rest"""

    seed: int
    claims: dict = field(default_factory=dict)
    events: dict = field(default_factory=dict)
    still: dict = field(default_factory=dict)
    still_false: dict = field(default_factory=dict)
    group: str = "agent"  # "doc": README and CONTRIBUTING
    held_out: bool = False  # only repositories that were not processed before the plan was fixed


PLANS = {
    # drawn on 24 December 2026 from the calibration slice: 420 claims, 150 events, 100 + 25 claims at the latest commit
    "packet-v1": Plan(SEED, {"path": 200, "command": 110, "version": 110}, {"path": 75, "command": 45, "version": 30},
                      {"path": {"elsewhere": 14, "changed": 16, "quiet": 10}, "command": {"elsewhere": 8, "changed": 14, "quiet": 8}, "version": {"elsewhere": 0, "changed": 20, "quiet": 10}}, {"path": 9, "command": 8, "version": 8}),
    # README and CONTRIBUTING: path claims reported as gone stale in the two sets already seen, for H2d
    "packet-docs-v1": Plan(SEED + 10, events={"path": 100}, group="doc"),
    # the held-out repositories, labelled and locked before a result is computed on them: 120 claims, 60 events, 80 + 20 claims at the latest commit
    "packet-heldout-v1": Plan(SEED + 20, {"path": 50, "command": 35, "version": 35}, {"path": 30, "command": 20, "version": 10},
                              {"path": {"elsewhere": 0, "changed": 35, "quiet": 15}, "command": {"elsewhere": 0, "changed": 20, "quiet": 10}}, {"path": 12, "command": 8}, held_out=True),
}
PER_REPO = 3
N_RECALL = 40

PLAIN = {
    "path": "a file or folder exists at this path", "cmd_make": "`make` has this target", "cmd_pkg_script": "package.json defines this script",
    "cmd_just": "the justfile has this recipe", "cmd_task": "the Taskfile has this task", "cmd_cargo_alias": "cargo has this alias (or xtask)",
    "cmd_cargo_pkg": "the workspace has a crate with this name", "cmd_go": "this Go package path exists", "cmd_script": "this script file exists",
    "cmd_pymodule": "this Python module exists in the repository", "cmd_composer_script": "composer.json defines this script",
    "cmd_deno_task": "deno.json defines this task", "version": "the project uses this version of this tool or dependency",
}
MANIFESTS = {
    "cmd_make": ("Makefile", "makefile", "GNUmakefile"), "cmd_pkg_script": ("package.json",), "cmd_just": ("justfile", "Justfile", ".justfile"),
    "cmd_task": ("Taskfile.yml", "Taskfile.yaml", "taskfile.yml"), "cmd_cargo_alias": ("config.toml", "Cargo.toml"), "cmd_cargo_pkg": ("Cargo.toml",),
    "cmd_composer_script": ("composer.json",), "cmd_deno_task": ("deno.json", "deno.jsonc"),
    "version": ("package.json", "pyproject.toml", "go.mod", "composer.json", "Cargo.toml", "Gemfile", ".nvmrc", ".node-version", ".python-version", ".tool-versions",
                "mise.toml", "rust-toolchain.toml", "pom.xml", "build.gradle", "build.gradle.kts", "pubspec.yaml", "global.json", "Package.swift", "requirements.txt"),
}


def load_lives(runs: list[str], group: str = "agent", skip: set[str] = frozenset()) -> list[dict]:
    why, _ = excluded_files(runs)
    out = []
    for fn in stream_files(runs):
        d = json.load(gzip.open(fn))
        hist = d.get("history") or {}
        if hist.get("error") or (hist.get("stats") or {}).get("timeout") or d["meta"]["full_name"].lower() in skip:
            continue
        for r in hist.get("rows", []):
            if r["group"] != group or r["truncated"] or (r["repo"], r.get("fid") or r["file"]) in why:
                continue
            assert r["gv"] == GRAMMAR_VERSION and r["hv"] == HISTORY_VERSION, "rows of another grammar or history version cannot go into this packet"
            r["_tip"] = hist["head"]
            out.append(r)
    out.sort(key=lambda r: (r["repo"].lower(), r["file"], r["line"], r["ctype"], r["target"]))
    return out


def not_eligible() -> tuple[set, set]:
    """What was read before the packet was drawn: sixty version claims and the files of both recall readings. Never sampled for validation."""
    rows = lambda f: [json.loads(x) for x in f.open()] if f.exists() else []
    v = {(r["repo"], r["file"], r["target"].split("@")[0]) for r in rows(ROOT / "validation" / "versions-v1" / "sample.jsonl")}
    f = {(r["repo"], r["path"]) for d in ("recall-v1", "recall-v2") for r in rows(ROOT / "validation" / d / "recall_files.jsonl")}
    return v, f


def spread(pool: list[dict], n: int, rng: random.Random, strict: bool = False) -> list[dict]:
    """n items from pool, at most PER_REPO from one repository. If the pool is too small for that, more are taken from one repository (strict: fewer items are drawn)."""
    pool = pool[:]
    rng.shuffle(pool)
    used, picked, rest = Counter(), [], []
    for r in pool:
        if len(picked) < n and used[r["repo"]] < PER_REPO:
            used[r["repo"]] += 1
            picked.append(r)
        else:
            rest.append(r)
    return picked if strict else picked + rest[: max(0, n - len(picked))]


def draw_still(lives: list[dict], plan: Plan) -> tuple[list[dict], dict]:
    """Claims at the latest commit: a risk-weighted sample of those the pipeline calls true, mixed with some it calls false."""
    rng = random.Random(plan.seed + 3)
    out, report = [], {}
    tip = [r for r in lives if r["born_verdict"] == "true" and not r["last_file_ended"]]
    for k, quota in plan.still.items():
        pools = {h: [r for r in tip if kind_of(r) == k and r["event"] == "still_true" and still_stratum(r) == h] for h in quota}
        short = 0
        for h in ("elsewhere", "quiet", "changed"):  # what a small stratum cannot give is taken from "changed"
            got = spread(pools[h], quota[h] + (short if h == "changed" else 0), rng)
            short += max(0, quota[h] - len(got))
            out += [dict(r, _stratum=h, _verdict="true") for r in got]
            report[f"still/{k}/{h}"] = {"population": len(pools[h]), "sampled": len(got)}
        pool = [r for r in tip if kind_of(r) == k and r["event"] == "became_false" and r["repair"] == "still_false"]
        got = spread(pool, plan.still_false[k], rng)
        out += [dict(r, _stratum="false", _verdict="false") for r in got]
        report[f"still/{k}/false"] = {"population": len(pool), "sampled": len(got)}
    rng.shuffle(out)
    return out, report


def draw(lives: list[dict], plan: Plan) -> tuple[list[dict], list[dict], dict]:
    rng = random.Random(plan.seed)
    claims, report = [], {}
    for k, quota in plan.claims.items():
        pools = {v: [r for r in lives if kind_of(r) == k and r["born_verdict"] == v] for v in SHARE}
        want = {v: round(quota * s) for v, s in SHARE.items()}
        got = {v: spread(pools[v], want[v], rng) for v in SHARE}
        short = quota - sum(len(x) for x in got.values())
        if short > 0:  # a stratum was too small: the shortfall goes to the "true" stratum, then to "nc"
            for v in ("true", "nc", "false"):
                have = {id(r) for r in got[v]}
                extra = spread([r for r in pools[v] if id(r) not in have], short, rng)
                got[v] += extra
                short -= len(extra)
                if short <= 0:
                    break
        for v in SHARE:
            claims += got[v]
            report[f"claims/{k}/{v}"] = {"population": len(pools[v]), "sampled": len(got[v])}
    events = []
    for k, quota in plan.events.items():
        pool = [r for r in lives if kind_of(r) == k and r["born_verdict"] == "true" and r["event"] == "became_false" and not (plan.group == "doc" and r["prevalent"])]
        got = spread(pool, quota, rng, strict=plan.group == "doc")
        events += got
        report[f"events/{k}"] = {"population": len(pool), "sampled": len(got)}
    short = sum(plan.events.values()) - len(events)
    if short > 0 and plan.group != "doc":  # too few command or version events in the data so far: the rest are path events, and the shortfall is reported
        have = {id(r) for r in events}
        extra = spread([r for r in lives if kind_of(r) == "path" and r["born_verdict"] == "true" and r["event"] == "became_false" and id(r) not in have], short, rng)
        events += extra
        report["events/path_top_up"] = len(extra)
    rng.shuffle(claims)
    rng.shuffle(events)
    return claims, events, report


def file_at(repo: str, path: str, sha: str) -> str | None:
    r = gh.api(f"repos/{repo}/contents/{path}", {"ref": sha})
    b = r.get("body")
    if r["status"] != 200 or not isinstance(b, dict) or b.get("encoding") != "base64":
        return None
    try:
        return base64.b64decode(b.get("content") or "").decode("utf-8", errors="replace")
    except Exception:
        return None


def find_line(text: str, line: int, r: dict) -> int | None:
    """The line that carries the claim: the recorded one if it does, else the nearest that does, else None."""
    lines = text.splitlines()
    for needle in ((r.get("span") or "").strip(), (r.get("ltext") or "").strip()[:60]):
        if needle and (hits := [i for i, l in enumerate(lines, 1) if needle in l]):
            return line if line in hits else min(hits, key=lambda i: abs(i - line))
    words = (r.get("span") or "").strip("`").split()  # white space was normalised when the claim was read
    hits = [i for i, l in enumerate(lines, 1) if words and " ".join(words) in " ".join(l.split())]
    return line if line in hits else min(hits, key=lambda i: abs(i - line)) if hits else None


def note_at(r: dict, sha: str, names: list[str] | None) -> tuple[str, str | None, int]:
    """(path, text, line) of the note at one commit. The file may have had another name then (it was renamed later), and
    another file may have had its present name. The instruction file whose recorded line carries the claim's text is
    used; if there is none, the file of that name, then any instruction file that carries the text elsewhere."""
    from .ifiles import classify

    text = file_at(r["repo"], r["file"], sha)
    here = find_line(text, r["line"], r) if text else None
    if here == r["line"]:
        return r["file"], text, here
    best = (r["file"], text, here) if here else None
    for cand in sorted((n for n in names or [] if not n.endswith("/") and n != r["file"] and classify(n)), key=lambda n: (n.count("/"), n))[:20]:
        t = file_at(r["repo"], cand, sha)
        at = find_line(t, r["line"], r) if t else None
        if at == r["line"]:
            return cand, t, at
        if at and best is None:
            best = (cand, t, at)
    return best or (r["file"], text, r["line"])


VERSION_WORDS = {"node": ("node", "engines", "nvm"), "python": ("python",), "go": ("go ",), "php": ("php",), "pnpm": ("pnpm", "packagemanager"), "yarn": ("yarn", "packagemanager"),
                 "bun": ("bun", "packagemanager"), "npm": ("npm", "packagemanager"), "rust": ("rust", "channel"), "java": ("java", "jvm", "compiler", "compatibility"),
                 "dotnet": ("targetframework", "sdk", "version"), "swift": ("swift",), "ruby": ("ruby",), "terraform": ("required_version",), "dart": ("sdk",), "flutter": ("flutter",)}
WHOLE_FILES = (".nvmrc", ".node-version", ".python-version", ".ruby-version", ".java-version", ".tool-versions", "rust-toolchain")


def version_hits(r: dict, sha: str, names: list[str] | None) -> list[tuple[str, list[str]]]:
    """For a version claim: the raw lines of the shallowest manifests that mention the tool or dependency (plain text search)."""
    import re

    tool = (r.get("attrs") or {}).get("tool") or r["target"].split("@")[0]
    key = re.sub(r"[^a-z0-9]", "", tool.lower())
    words = VERSION_WORDS.get(tool.lower(), (key, tool.lower().split("/")[-1]))
    mans = sorted((x for x in (names or []) if x.rsplit("/", 1)[-1] in MANIFESTS["version"] or re.search(r"(^|/)requirements[\w.\-]*\.txt$", x)), key=lambda x: (x.count("/"), x))[:8]
    out = []
    for mpath in mans:
        lines = (file_at(r["repo"], mpath, sha) or "").splitlines()
        if mpath.rsplit("/", 1)[-1] in WHOLE_FILES:
            hits = [l.strip()[:120] for l in lines[:4]]
        else:
            hits = [l.strip()[:120] for l in lines if any(w and w in re.sub(r"[^a-z0-9 _.]", "", l.lower()) for w in words)][:5]
        if hits:
            out.append((mpath, hits))
    return out


def manifest_lines(r: dict, sha: str, names: list[str] | None, note_path: str) -> list[str]:
    """For command and version claims: the raw lines of the nearest manifests that mention the claimed name.
    A plain text search, independent of the pipeline's parsers; the labeller still judges what the lines mean."""
    if names is None or r["ctype"] in ("path", "cmd_script", "cmd_go", "cmd_pymodule"):
        return []
    if r["ctype"] == "version":
        return [f"`{m}`, lines that mention it: " + " ⏎ ".join(h) for m, h in version_hits(r, sha, names)] or ["no manifest at this commit has a line that mentions it"]
    want = MANIFESTS.get(r["ctype"], ())
    here = note_path.rsplit("/", 1)[0] + "/" if "/" in note_path else ""
    cwd = ((r.get("attrs") or {}).get("cwd") or "").strip("/")
    found = [n for n in names if n.rsplit("/", 1)[-1] in want]
    near = sorted(found, key=lambda n: (0 if n.count("/") == 0 else 1 if (here and n.startswith(here) and n.count("/") == here.count("/")) or (cwd and n.startswith(cwd + "/")) else 2, n.count("/"), n))[:3]
    word = r["target"].split("@")[0].split(":")[-1]
    out = []
    for m in near:
        t = file_at(r["repo"], m, sha)
        if t is None:
            out.append(f"`{m}`: (could not be fetched)")
            continue
        hits = [f"{i}: {l.strip()[:140]}" for i, l in enumerate(t.splitlines(), 1) if word and word.lower() in l.lower()][:6]
        out.append(f"`{m}`, lines mentioning `{word}`: " + (" ⏎ ".join(hits) if hits else "none"))
    return out


def names_at(repo: str, sha: str) -> list[str] | None:
    """Every path of the repository at one commit (None when GitHub cannot list it in one answer)."""
    r = gh.api(f"repos/{repo}/git/trees/{sha}", {"recursive": "1"}, bucket="trees",
               reduce=lambda b: {"truncated": b.get("truncated"), "paths": [e["path"] + ("/" if e["type"] == "tree" else "") for e in b.get("tree", [])]})
    b = r.get("body")
    if r["status"] != 200 or not isinstance(b, dict) or b.get("truncated"):
        return None
    return b["paths"]


def excerpt(text: str | None, line: int, around: int = 5) -> str:
    if text is None:
        return "(the file could not be fetched; open the link)"
    lines = text.splitlines()
    lo, hi = max(1, line - around), min(len(lines), line + around)
    if not 1 <= line <= len(lines):
        return "(the claim's line could not be located in this version of the file; open the link)"
    return "\n".join(f"{'>>' if n == line else '  '} {n:4d} | {lines[n - 1][:900 if n == line else 220]}" for n in range(lo, hi + 1))


def lookups(r: dict, names: list[str] | None) -> list[str]:
    """Raw facts from the commit's file list. They are lookups by name, not a judgement."""
    if names is None:
        return ["(the file list of this commit is too large to show here; use the tree link)"]
    out = []
    t = r["target"].split("@")[0] if r["ctype"] == "version" else r["target"]
    if r["ctype"] in ("path", "cmd_script", "cmd_go"):
        t = t.strip("/")
        base = t.rsplit("/", 1)[-1].lower()
        exact = [n for n in names if n.rstrip("/").lower() == t.lower()]
        tail = [n for n in names if n.rstrip("/").lower().endswith("/" + t.lower())]
        same = [n for n in names if n.rstrip("/").rsplit("/", 1)[-1].lower() == base]
        out.append(f"entries equal to `{t}`: {exact[:3] or 'none'}")
        out.append(f"entries ending in `/{t}`: {tail[:6] or 'none'}" + (f" (+{len(tail) - 6} more)" if len(tail) > 6 else ""))
        out.append(f"entries named `{base}` anywhere: {same[:8] or 'none'}" + (f" (+{len(same) - 8} more)" if len(same) > 8 else ""))
        first = t.split("/")[0].lower()
        if "/" in t:
            out.append(f"top-level entry `{first}`: {'present' if any(n.rstrip('/').lower() == first for n in names) else 'absent'}")
    else:
        want = MANIFESTS.get(r["ctype"], ())
        found = sorted((n for n in names if n.rsplit("/", 1)[-1] in want), key=lambda n: (n.count("/"), n))
        out.append(f"manifests of the relevant kind at this commit ({len(found)}): {found[:10] or 'none'}")
        if r["ctype"] == "cmd_pymodule":
            mod = r["target"].replace(".", "/")
            out.append(f"entries matching the module path `{mod}`: {[n for n in names if mod in n][:6] or 'none'}")
    return out


def url_file(r: dict, sha: str) -> str:
    return f"https://github.com/{r['repo']}/blob/{sha}/{r['file']}?plain=1#L{r['line']}"


def claim_md(it: dict) -> str:
    return (f"\n---\n\n## {it['item']}\n\n- repository: `{it['repository']}`, file `{it['file']}`, line {it['line']}, commit `{it['commit'][:12]}`\n"
            f"- the claim: **{it['claim_reads_as']}**: `{it['claim_target']}`" + (f" (working directory stated: `{it['working_directory_stated']}`)" if it["working_directory_stated"] else "") + "\n"
            f"- text matched: `{(it['claim_text'] or '').replace('`', chr(39))[:160]}`\n- [the file at that commit]({it['link_file_at_commit']}) · [the repository at that commit]({it['link_tree_at_commit']})\n\n"
            f"```text\n{it['excerpt']}\n```\n\nLookups in that commit's file list (facts, not a judgement):\n" + "".join(f"- {x}\n" for x in it["lookups"]))


def cmd_build(args: list[str]) -> None:
    name, runs = args[0], args[1:]
    plan, PACKET, KEY = PLANS[name], FOLDER / name, FOLDER / f"{name}-key.jsonl"
    if KEY.exists():
        raise SystemExit(f"{name} exists: a packet that was drawn is never drawn again")
    seen_versions, seen_files = not_eligible()
    lives = [r for r in load_lives(runs, plan.group, seen_before() if plan.held_out else frozenset()) if (r["repo"], r["file"]) not in seen_files and (r["ctype"] != "version" or (r["repo"], r["file"], r["target"].split("@")[0]) not in seen_versions)]
    claims, events, report = draw(lives, plan)
    still, rep_s = draw_still(lives, plan)
    report |= rep_s
    PACKET.mkdir(parents=True, exist_ok=True)
    key_rows, items_c, items_e, items_s = [], [], [], []
    for n, r in enumerate(claims, 1):
        iid = f"C{n:03d}"
        names = names_at(r["repo"], r["born_sha"])
        then_path, text, line = note_at(r, r["born_sha"], names)
        r = dict(r, file=then_path, line=line)  # the name the note had at that commit
        items_c.append({
            "item": iid, "grammar": GRAMMAR_VERSION, "repository": r["repo"], "file": r["file"], "commit": r["born_sha"], "line": r["line"],
            "claim_kind": kind_of(r), "claim_reads_as": PLAIN.get(r["ctype"], r["ctype"]), "claim_target": r["target"], "claim_text": r.get("span") or r.get("ltext"),
            "working_directory_stated": (r.get("attrs") or {}).get("cwd") or None, "excerpt": excerpt(text, r["line"]),
            "link_file_at_commit": url_file(r, r["born_sha"]), "link_tree_at_commit": f"https://github.com/{r['repo']}/tree/{r['born_sha']}",
            "lookups": lookups(r, names) + manifest_lines(r, r["born_sha"], names, then_path),
        })
        key_rows.append({"item": iid, "kind": "claim", "repo": r["repo"], "file": r["file"], "line": r["line"], "ctype": r["ctype"], "subtype": r["subtype"], "target": r["target"],
                         "born_sha": r["born_sha"], "pipeline_verdict": r["born_verdict"], "pipeline_reason": r["born_reason"], "gv": r["gv"]})
    for n, r in enumerate(events, 1):
        iid = f"E{n:03d}"
        then_path, text, line = note_at(r, r["born_sha"], names_at(r["repo"], r["born_sha"]))
        after_names = names_at(r["repo"], r["false_sha"])
        after_path = note_at(r, r["false_sha"], after_names)[0]  # the note still makes the claim after this commit
        r = dict(r, file=then_path, line=line)
        items_e.append({
            "item": iid, "grammar": GRAMMAR_VERSION, "repository": r["repo"], "file": r["file"], "claim_kind": kind_of(r), "claim_reads_as": PLAIN.get(r["ctype"], r["ctype"]),
            "claim_target": r["target"], "claim_text": r.get("span") or r.get("ltext"), "introduced_in_commit": r["born_sha"], "line_then": r["line"],
            "excerpt_when_introduced": excerpt(text, r["line"]), "link_file_when_introduced": url_file(r, r["born_sha"]),
            "commit_in_question": r["false_sha"], "commit_subject": r.get("false_subject"), "link_commit": f"https://github.com/{r['repo']}/commit/{r['false_sha']}",
            "link_file_after_commit": f"https://github.com/{r['repo']}/blob/{r['false_sha']}/{after_path}?plain=1",
            "lookups_after_commit": lookups(r, after_names) + manifest_lines(r, r["false_sha"], after_names, after_path),
            "link_tree_after_commit": f"https://github.com/{r['repo']}/tree/{r['false_sha']}",
            "what_the_commit_did_to_the_paths_involved": [f"{st} {a}" + (f" -> {b}" if b else "") for st, a, b in (r.get("false_changes") or [])] or ["(not recorded)"],
        })
        key_rows.append({"item": iid, "kind": "event", "repo": r["repo"], "file": r["file"], "line": r["line"], "ctype": r["ctype"], "subtype": r["subtype"], "target": r["target"],
                         "born_sha": r["born_sha"], "false_sha": r["false_sha"], "pipeline_reason": r["false_reason"], "repair": r["repair"], "event_days": r["event_days"], "gv": r["gv"]} | ({"group": "doc"} if plan.group == "doc" else {}))
    for n, r in enumerate(still, 1):
        iid = f"S{n:03d}"
        sha, path = r["_tip"], (r["last_fid"] or r["file"]).split("#")[0]
        names, text = names_at(r["repo"], sha), file_at(r["repo"], path, sha)
        r = dict(r, file=path)
        line = find_line(text or "", r["line"], r) or r["line"]
        r["line"] = line
        items_s.append({
            "item": iid, "grammar": GRAMMAR_VERSION, "repository": r["repo"], "file": path, "commit": sha, "line": line,
            "claim_kind": kind_of(r), "claim_reads_as": PLAIN.get(r["ctype"], r["ctype"]), "claim_target": r["target"], "claim_text": r.get("span") or r.get("ltext"),
            "working_directory_stated": (r.get("attrs") or {}).get("cwd") or None, "excerpt": excerpt(text, line),
            "link_file_at_commit": url_file(r, sha), "link_tree_at_commit": f"https://github.com/{r['repo']}/tree/{sha}",
            "lookups": lookups(r, names) + manifest_lines(r, sha, names, path),
        })
        key_rows.append({"item": iid, "kind": "still", "repo": r["repo"], "file": path, "line": line, "ctype": r["ctype"], "subtype": r["subtype"], "target": r["target"], "commit": sha,
                         "pipeline_verdict": r["_verdict"], "stratum": r["_stratum"], "stratum_size": report[f"still/{kind_of(r)}/{r['_stratum']}"]["population"],
                         "pipeline_reason": r["head_reason"], "gv": r["gv"]})
    for fn, rows in (("claims.jsonl", items_c), ("events.jsonl", items_e), ("still.jsonl", items_s)):
        if not rows:
            continue
        with (PACKET / fn).open("w") as f:
            for it in rows:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
    for fn, title, items in (("claims.md", "Claims to label", items_c), ("still.md", "Claims at the latest commit to label", items_s)):
        if not items:
            continue
        with (PACKET / fn).open("w") as f:
            f.write(f"# {title} ({len(items)} items, grammar {GRAMMAR_VERSION})\n\nRead CODEBOOK.md first. One answer row per item in your answer sheet.\n")
            for it in items:
                f.write(claim_md(it))
    with (PACKET / "events.md").open("w") as f:
        f.write(f"# History events to label ({len(items_e)} items, grammar {GRAMMAR_VERSION})\n\nRead CODEBOOK.md first. One answer row per item in your answer sheet.\n")
        for it in items_e:
            f.write(f"\n---\n\n## {it['item']}\n\n- repository: `{it['repository']}`, file `{it['file']}`\n- the claim: **{it['claim_reads_as']}**: `{it['claim_target']}`\n"
                    f"- introduced in commit `{it['introduced_in_commit'][:12]}` at line {it['line_then']}: [the file then]({it['link_file_when_introduced']})\n\n"
                    f"```text\n{it['excerpt_when_introduced']}\n```\n\n- the commit in question: [`{it['commit_in_question'][:12]}`]({it['link_commit']}): {it['commit_subject'] or ''}\n"
                    f"- [the note after that commit]({it['link_file_after_commit']}) · [the repository after that commit]({it['link_tree_after_commit']})\n- what that commit did to the paths involved:\n"
                    + "".join(f"  - `{x}`\n" for x in it["what_the_commit_did_to_the_paths_involved"])
                    + "\nLookups in the file list after that commit (facts, not a judgement):\n" + "".join(f"- {x}\n" for x in it["lookups_after_commit"]))
    for fn, columns, items in (("claims", ["is_claim", "truth", "elsewhere"], items_c), ("events", ["event", "why_not"], items_e), ("still", ["is_claim", "truth", "elsewhere"], items_s)):
        if not items:
            continue
        with (PACKET / f"answers_{fn}_TEMPLATE.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["item", "grammar", *columns, "confidence", "note"])
            for it in items:
                w.writerow([it["item"], GRAMMAR_VERSION] + [""] * (len(columns) + 2))
    if still:  # how each of these claims was matched when it was written, for ntr.labels
        (FOLDER / f"{name}-still-match.json").write_text(json.dumps({f"S{n:03d}": r["born_reason"] for n, r in enumerate(still, 1)}, indent=0) + "\n")
    with KEY.open("w") as f:
        for k in key_rows:
            f.write(json.dumps(k) + "\n")
    (PACKET / "SAMPLE.json").write_text(json.dumps({"grammar": GRAMMAR_VERSION, "seed": plan.seed, "runs": runs, "claims": len(items_c), "events": len(items_e), "still": len(items_s), "history_rules": HISTORY_VERSION,
                                                     "repositories": len({r["repo"] for r in claims + events + still}), "per_repository_cap_in_a_stratum": PER_REPO,
                                                     "strata": {k: (v if isinstance(v, int) else v["sampled"]) for k, v in report.items() if not k.startswith("still/")},
                                                     "still_per_kind": {k: sum(1 for r in still if kind_of(r) == k) for k in plan.still}}, indent=1))
    print(json.dumps(report, indent=1))
    print("claims", len(items_c), "events", len(items_e), "still", len(items_s), "repos", len({r['repo'] for r in claims + events}), "api", gh.STATS)


def cmd_recall(runs: list[str]) -> None:
    """Instruction files (one per repository, 25 to 160 lines, spread over file types) printed in full with the extracted claims marked.

    Usage: recall OUT N RUN...  Repositories of an earlier reading are never drawn again.
    """
    out_name, n_files, runs = runs[0], int(runs[1]), runs[2:]
    earlier = {json.loads(x)["repo"] for f in (ROOT / "validation").glob("recall-v*/recall_files.jsonl") if f.parent.name != out_name for x in f.open()}
    from .extract import extract

    why, _ = excluded_files(runs)
    files = []
    for fn in stream_files(runs):
        d = json.load(gzip.open(fn))
        h = d.get("head") or {}
        for f in h.get("files", []):
            if f["group"] == "agent" and (f["repo"], f["path"]) not in why and 25 <= f["lines"] <= 160:
                files.append(dict(f, head=h.get("head")))
    rng = random.Random(SEED + 1)
    files.sort(key=lambda f: (f["repo"].lower(), f["path"]))
    by_type = defaultdict(list)
    for f in files:
        by_type[f["type"]].append(f)
    for lst in by_type.values():
        rng.shuffle(lst)
    picked, repos = [], set(earlier)
    while len(picked) < n_files and any(by_type.values()):
        for t in sorted(by_type):
            lst = by_type[t]
            while lst and lst[-1]["repo"] in repos:
                lst.pop()
            if lst and len(picked) < n_files:
                f = lst.pop()
                repos.add(f["repo"])
                picked.append(f)
    out_dir = ROOT / "validation" / out_name
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "recall_sheet.txt").open("w") as out, (out_dir / "recall_files.jsonl").open("w") as idx:
        for k, f in enumerate(picked, 1):
            text = file_at(f["repo"], f["path"], f["head"]) or ""
            claims = extract(text, f["path"])
            by_line = defaultdict(list)
            for c in claims:
                by_line[c.line].append(f"{c.ctype}:{c.target}")
            names = names_at(f["repo"], f["head"]) or []
            top = sorted({n.split("/")[0] for n in names})[:60]
            out.write(f"=== R{k:02d}  {f['repo']}  {f['path']}  ({f['type']}, {f['lines']} lines, {len(claims)} claims extracted)  commit {f['head'][:12]}\n    top-level entries: {top}\n")
            for n, line in enumerate(text.splitlines(), 1):
                out.write(f"{n:4d}| {line}" + (("   <== " + "; ".join(by_line[n])) if n in by_line else "") + "\n")
            out.write("\n")
            idx.write(json.dumps({"rid": f"R{k:02d}", "repo": f["repo"], "path": f["path"], "commit": f["head"], "type": f["type"], "lines": f["lines"], "n_claims": len(claims), "gv": GRAMMAR_VERSION}) + "\n")
    print("recall files", len(picked), Counter(f["type"] for f in picked))


def cmd_versions(runs: list[str]) -> None:
    """A first-pass review sheet for the version extractor: 60 version claims at their introducing commit with the manifest lines that mention the tool."""
    import re

    lives = [r for r in load_lives(runs) if r["ctype"] == "version"]
    rng = random.Random(SEED + 2)
    picked = []
    for v in ("true", "false", "nc"):
        pool = [r for r in lives if r["born_verdict"] == v]
        rng.shuffle(pool)
        used = Counter()
        for r in pool:
            if used[r["repo"]] < 2 and sum(1 for x in picked if x["born_verdict"] == v) < 20:
                used[r["repo"]] += 1
                picked.append(r)
    out_dir = ROOT / "validation" / "versions-v2"
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "sheet.txt").open("w") as out, (out_dir / "sample.jsonl").open("w") as idx:
        for n, r in enumerate(picked, 1):
            tool = (r.get("attrs") or {}).get("tool") or r["target"].split("@")[0]
            names = names_at(r["repo"], r["born_sha"]) or []
            _, text, line = note_at(r, r["born_sha"], names)
            out.write(f"=== V{n:02d} {r['repo']} {r['file']}:{r['line']} @{r['born_sha'][:10]}  claim {r['target']} (subtype {r['subtype']})  VERDICT {r['born_verdict']} / {r['born_reason']}\n")
            out.write(excerpt(text, line, around=1) + "\n")
            for mpath, hits in version_hits(r, r["born_sha"], names):
                out.write(f"      {mpath}: " + " | ".join(hits) + "\n")
            out.write("\n")
            idx.write(json.dumps({"vid": f"V{n:02d}", "repo": r["repo"], "file": r["file"], "line": r["line"], "born_sha": r["born_sha"], "target": r["target"], "subtype": r["subtype"],
                                  "verdict": r["born_verdict"], "reason": r["born_reason"], "gv": r["gv"]}) + "\n")
    print("version claims in the data:", len(lives), Counter(r["born_verdict"] for r in lives), "sampled", len(picked), "api", gh.STATS)


if __name__ == "__main__":
    {"build": cmd_build, "recall": cmd_recall, "versions": cmd_versions}[sys.argv[1]](sys.argv[2:])
