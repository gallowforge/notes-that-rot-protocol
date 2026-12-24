"""RQ4: replay of invalidation policies on claim histories (version 1).

Population (protocol, D1): claims that were verified TRUE at the commit that introduced them. Such a claim is
"stale" from the commit that made it false until it is repaired or removed.

A USE is a moment at which someone, human or agent, works in the repository and could read the note.
Use points, per scheme:
  commits        every commit on the default branch after the claim was written (main analysis)
  agent          only commits with a visible coding-agent trace (sensitivity)
  agent_or_bot   agent traces or automation accounts (sensitivity)
  uniform        20 moments per instruction file, uniform in time between its first version and HEAD (sensitivity)

At a use of a claim, a policy either FLAGS the claim ("do not rely on it") or lets it pass. Policies:

  never               nothing is ever flagged
  age>D               flag when the claim's line was last written more than D days ago            (no check is run)
  touched             flag when anything the claim depends on changed since its line was written  (no check is run)
  touched-struct      as above, but only deletions, additions and renames count for path claims   (no check is run)
  check-at-use        run the claim's static check at every use                                    (always right; pure cost)
  every-N-commits     run every check each N commits; a use sees the result of the last run
  every-N-days        run every check each N days;    a use sees the result of the last run
  ttl-D               keep the last check's result for D days, then re-check at the next use
  trigger+check       re-check at the next use after something the claim depends on, or the note itself, changed
  trigger-struct+check  the same with the narrower trigger

For every policy: stale uses caught, false alarms (flags on claims that are true), and checks executed.
Everything is computed with interval arithmetic over the commit chain, so no use point is ever enumerated.
"""

from __future__ import annotations

import bisect
import random
from collections import defaultdict

AGES = (7, 30, 90, 180)
EVERY_COMMITS = (10, 50, 200)
EVERY_DAYS = (1, 7, 30)
TTLS = (7, 30, 90)
K_UNIFORM = 20
DAY = 86400
SCHEMES = ("commits", "agent", "agent_or_bot", "uniform")
PATH_TYPES = ("path", "cmd_script", "cmd_go", "cmd_pymodule")
POLICIES = (
    ["never"] + [f"age>{d}d" for d in AGES] + ["touched", "touched-struct", "check-at-use"]
    + [f"every-{n}-commits" for n in EVERY_COMMITS] + [f"every-{n}-days" for n in EVERY_DAYS] + [f"ttl-{d}d" for d in TTLS]
    + ["trigger+check", "trigger-struct+check"]
)
FLAG_ONLY = {"never", "touched", "touched-struct"} | {f"age>{d}d" for d in AGES}


def _file_key(r: dict) -> tuple:
    """The file a claim lives in; a claim that moved lives in a chain of files."""
    return (r["repo"], r.get("fid") or r["file"]) + tuple(f"{at}:{fid}" for at, fid in r.get("moves") or ())


def kind_of(row: dict) -> str:
    if row["ctype"] == "path":
        return "path"
    return "version" if row["ctype"] == "version" else "command"


class Uses:
    """Use points of one scheme as weights over chain positions, with prefix sums."""

    def __init__(self, weights: list[int]):
        self.w = weights
        self.cum = [0]
        for x in weights:
            self.cum.append(self.cum[-1] + x)
        n = len(weights)
        self.nxt = [n] * (n + 1)  # first position >= i that has a use
        for i in range(n - 1, -1, -1):
            self.nxt[i] = i if weights[i] else self.nxt[i + 1]

    def count(self, a: int, b: int) -> int:
        """Uses at positions a..b inclusive."""
        if b < a:
            return 0
        return self.cum[min(b, len(self.w) - 1) + 1] - self.cum[max(a, 0)]


def replay_repo(rows: list[dict], files: list[dict], chain: dict) -> dict:
    """Counters for one repository: out[scheme]["group|file"][kind] = {"uses", "stale", "claims", "policies": {name: [caught, false_alarms, checks]}}."""
    off, times, trace = chain["offset"], chain["times"], chain.get("trace") or [0] * len(chain["times"])
    n = len(times)
    mono: list[int] = []
    for t in times:  # commit times are not always increasing
        mono.append(max(t, mono[-1]) if mono else t)
    out: dict = {s: defaultdict(lambda: defaultdict(lambda: {"uses": 0, "stale": 0, "claims": 0, "policies": {p: [0, 0, 0] for p in POLICIES}})) for s in SCHEMES}
    if n < 2:
        return _plain(out)
    base = {"commits": Uses([1] * n), "agent": Uses([1 if f & 2 else 0 for f in trace]), "agent_or_bot": Uses([1 if f & 3 else 0 for f in trace])}
    versions = {(f["repo"], f.get("fid") or f["file"]): [v - off for v in f["version_idx"]] for f in files}
    gone = {(f["repo"], f.get("fid") or f["file"]) for f in files if f.get("ended_sha")}
    # a claim that moved to another note was read there from then on: its "file" is the first note up to the move, then the second
    for r in rows:
        if r.get("moves"):
            key = _file_key(r)
            if key not in versions and key[:2] in versions:
                vs, last_file = versions[key[:2]], key[:2]
                for at, fid in r["moves"]:
                    nxt = versions.get((r["repo"], fid))
                    if nxt is None:  # the second note is not analysed: the claim is followed there, its file versions are not known
                        continue
                    vs, last_file = [v for v in vs if v < at - off] + [v for v in nxt if v >= at - off], (r["repo"], fid)
                if vs:
                    versions[key] = vs
                    if last_file in gone:
                        gone.add(key)
    uniform: dict[tuple, Uses] = {}
    for key, vs in versions.items():
        rng = random.Random("|".join(str(x) for x in key))
        w = [0] * n
        # the moments are spread over the file's own life: to the tip, or to its deletion for a file that is gone
        t0, t1 = mono[max(0, vs[0])], (mono[min(n - 1, max(0, vs[-1]))] if key in gone else mono[-1])
        for _ in range(K_UNIFORM):
            w[min(n - 1, max(0, bisect.bisect_right(mono, rng.uniform(t0, t1)) - 1))] += 1
        uniform[key] = Uses(w)
    ttl_cache: dict[tuple, list[int]] = {}

    def ttl_checks(u: Uses, tag, b: int, d: int) -> list[int]:
        """Positions of the lazy re-checks of a claim verified at position b: each at the first use more than d days after the last check."""
        key = (tag, b, d)
        if key not in ttl_cache:
            seq, c = [], b
            while True:
                x = bisect.bisect_right(mono, mono[c] + d * DAY)
                x = u.nxt[max(x, c + 1)] if max(x, c + 1) <= n else n
                if x >= n:
                    break
                seq.append(x)
                c = x
            ttl_cache[key] = seq
        return ttl_cache[key]

    for r in rows:
        if r["born_verdict"] != "true" or r.get("truncated"):
            continue
        b, f = r["born_idx"] - off, (r["false_idx"] - off if r["false_idx"] is not None else None)
        ended = r["event"] in ("removed_true", "censored_nc") or r.get("repair") in ("removed", "merged", "target_restored")
        last = (r["end_idx"] - off - 1) if ended else n - 1
        if b < 0 or last <= b:
            continue
        first = b + 1
        fkey = _file_key(r)
        lt = sorted({x - off for x in r["line_touch"] if b <= x - off <= last} | {b})
        tt = sorted(x - off for x in r["target_touch"])
        st = sorted(x - off for x in r.get("struct_touch", [])) if r["ctype"] in PATH_TYPES else tt
        vv = versions.get(fkey, [])
        trig = sorted(set(tt) | {v for v in vv if v > b})
        trig_s = sorted(set(st) | {v for v in vv if v > b})
        k = kind_of(r)
        for s in SCHEMES:
            u = uniform.get(fkey) if s == "uniform" else base[s]
            if u is None:
                continue
            uses = u.count(first, last)
            if not uses:
                continue
            acc = out[s][r.get("group", "agent") + "|" + (r.get("fid") or r["file"])][k]
            stale = u.count(max(f, first), last) if f is not None else 0
            acc["uses"] += uses
            acc["stale"] += stale
            acc["claims"] += 1
            pol = acc["policies"]

            def flagged(a: int, z: int, name: str, checks: int = 0) -> None:
                """A flag-only policy flags every use at positions a..z."""
                a = max(a, first)
                if z >= a:
                    tot = u.count(a, z)
                    st_ = u.count(max(a, f), z) if f is not None else 0
                    pol[name][0] += st_
                    pol[name][1] += tot - st_

            def caught_from(x: int | None, name: str, checks: int) -> None:
                """A checking policy knows the claim is false from position x on."""
                if f is not None and x is not None and x <= last:
                    pol[name][0] += u.count(max(x, f, first), last)
                pol[name][2] += checks

            # flag-only policies work per stretch between two edits of the claim's line
            for j, l0 in enumerate(lt):
                seg_end = (lt[j + 1] - 1) if j + 1 < len(lt) else last
                for d in AGES:
                    flagged(bisect.bisect_right(mono, mono[l0] + d * DAY), seg_end, f"age>{d}d")
                for name, touches in (("touched", tt), ("touched-struct", st)):
                    i = bisect.bisect_right(touches, l0)
                    if i < len(touches):
                        flagged(touches[i], seg_end, name)
            caught_from(f, "check-at-use", uses)
            for nn in EVERY_COMMITS:
                g0 = -(-(b + off) // nn) * nn - off  # first scheduled run at or after the claim's birth
                runs = (last + off) // nn - (b + off - 1) // nn if last >= b else 0
                x = None if f is None else -(-(f + off) // nn) * nn - off
                caught_from(x, f"every-{nn}-commits", max(0, runs) if g0 <= last else 0)
            for nd in EVERY_DAYS:
                p = nd * DAY
                runs = mono[last] // p - -(-mono[b] // p) + 1
                x = None
                if f is not None:
                    g = -(-mono[f] // p) * p
                    x = bisect.bisect_left(mono, g)
                    x = None if x >= n else max(x, f)
                caught_from(x, f"every-{nd}-days", max(0, runs))
            for d in TTLS:
                seq = ttl_checks(u, fkey if s == "uniform" else s, b, d)
                hi = bisect.bisect_right(seq, last)
                x = None
                if f is not None:
                    i = bisect.bisect_left(seq, f)
                    x = seq[i] if i < hi else None
                caught_from(x, f"ttl-{d}d", hi)
            for name, tr in (("trigger+check", trig), ("trigger-struct+check", trig_s)):
                pts = sorted({u.nxt[t] for t in tr if b < t <= last and u.nxt[t] <= last})
                x = None
                if f is not None:
                    i = bisect.bisect_left(pts, f)
                    # the check that follows the breaking change must itself come from a trigger at or after that change
                    ok = [q for q in pts[i:] if any(f <= t <= q for t in tr)]
                    x = ok[0] if ok else None
                caught_from(x, name, len(pts))
    return _plain(out)


def _plain(out: dict) -> dict:
    return {s: {g: {k: v for k, v in kinds.items()} for g, kinds in groups.items()} for s, groups in out.items()}


def add_into(total: dict, one: dict) -> None:
    """Accumulate the counters of one repository into a running total (same nesting)."""
    for s, groups in one.items():
        for g, kinds in groups.items():
            for k, v in kinds.items():
                t = total.setdefault(s, {}).setdefault(g, {}).setdefault(k, {"uses": 0, "stale": 0, "claims": 0, "policies": {p: [0, 0, 0] for p in POLICIES}})
                t["uses"] += v["uses"]
                t["stale"] += v["stale"]
                t["claims"] += v["claims"]
                for p, x in v["policies"].items():
                    y = t["policies"].setdefault(p, [0, 0, 0])
                    for i in range(3):
                        y[i] += x[i]


def metrics(cell: dict, policy: str) -> dict:
    """The four reported numbers of one policy in one cell."""
    caught, fa, checks = cell["policies"][policy]
    uses, stale = cell["uses"], cell["stale"]
    true_uses = uses - stale
    return {
        "recall": caught / stale if stale else None,
        "false_alarm_rate": fa / true_uses if true_uses else None,
        "checks_per_use": checks / uses if uses else None,
        "missed_per_1000_uses": 1000 * (stale - caught) / uses if uses else None,
        "caught": caught, "false_alarms": fa, "checks": checks,
    }
