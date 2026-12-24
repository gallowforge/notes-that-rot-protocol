"""The matching rule for stated versions (GRAMMAR.md section 4). Pure functions, no repository access.

A note states a version in one of two ways:

  point claim   "React 18", "Vite 5.2", "pnpm 9.1.0"      one, two or three components
  range claim   "Node 18+", "Python >= 3.10", "Go 1.22 or later"

A manifest states a constraint ("^18.3.1", ">=3.10,<4", "20.11.0", "~> 7.1"). The constraint is turned
into a set of allowed version intervals, and the claim is compared with that set:

  point claim  TRUE   when some allowed version starts with the stated components
               FALSE  when no allowed version does (graded major / minor / patch by the first
                      component that disagrees)
  range claim  against a pinned version:   TRUE when the pin is at or above the stated minimum, else FALSE
               against a minimum or range: TRUE when the manifest's minimum equals the stated one on the
                                           stated components, FALSE when the manifest's minimum is higher
                                           (the note promises more than the manifest allows), and
                                           NOT CHECKABLE when it is lower (the note is stricter than the manifest)
  against a compilation target (Java --release, .NET TargetFramework): TRUE when equal, FALSE when the target
               is newer than the stated version, NOT CHECKABLE when it is older (a newer JDK can build it)
  anything the parser does not understand is NOT CHECKABLE, never FALSE.
"""

from __future__ import annotations

import re

INF = (10**9, 0, 0)
V = tuple[int, int, int]

# constraint texts that are not version constraints at all
_UNPARSEABLE = ("workspace:", "catalog:", "link:", "file:", "git+", "git:", "github:", "http:", "https:", "npm:", "path:", "latest", "lts", "canary", "nightly", "stable", "beta", "alpha", "next", "dev-")
_COMPARATOR = re.compile(r"(\^|~>|~=|~|>=|<=|=>|>|<|===|==|=|!=)?\s*v?(\d+)(?:\.(\d+|\*|x))?(?:\.(\d+|\*|x))?(?:[.\-+][0-9A-Za-z.\-+]*)?", re.I)


def parse_version(text: str) -> tuple[int, ...] | None:
    m = re.fullmatch(r"v?(\d+)(?:\.(\d+))?(?:\.(\d+))?", text.strip())
    return tuple(int(x) for x in m.groups() if x is not None) if m else None


def _pad(parts: tuple[int, ...]) -> V:
    return (tuple(parts) + (0, 0, 0))[:3]  # type: ignore[return-value]


def _bump(parts: tuple[int, ...], at: int) -> V:
    """The first version after every version that shares parts[: at + 1]."""
    p = list(_pad(parts))
    p[at] += 1
    for k in range(at + 1, 3):
        p[k] = 0
    return tuple(p)  # type: ignore[return-value]


def _one(op: str, parts: tuple[int, ...], style: str) -> tuple[V, V, str] | None:
    """One comparator as (low, high, kind); high is exclusive; kind is 'pin', 'min' or 'max'."""
    n = len(parts)
    if op in ("", "=", "==", "==="):
        if op == "" and style == "min":
            return _pad(parts), INF, "min"
        if op == "" and style == "cargo":
            op = "^"
        else:
            return _pad(parts), _bump(parts, n - 1), "pin"
    if op == "^":
        lead = next((k for k in range(n) if parts[k] != 0), n - 1)
        return _pad(parts), _bump(parts, lead), "min"
    if op in ("~", "~>", "~="):
        if op == "~" and style == "npm":
            at = 0 if n == 1 else 1
        else:  # pessimistic: the last stated component may grow
            at = max(0, n - 2)
        return _pad(parts), _bump(parts, at), "min"
    if op in (">=", "=>"):
        return _pad(parts), INF, "min"
    if op == ">":
        return _pad(parts), INF, "min"  # treated as ">=": never used to call a claim false at the boundary
    if op == "<":
        return (0, 0, 0), _pad(parts), "max"
    if op == "<=":
        return (0, 0, 0), _bump(parts, n - 1), "max"
    return None


def allowed(constraint: str, style: str = "pin") -> list[tuple[V, V, str]] | None:
    """Allowed intervals [(low, high, kind)], or None when the text is not understood.

    style: how a bare version is read. 'pin' = that version (prefix); 'min' = at least that version
    (go.mod, rust-version, swift-tools-version); 'cargo' = caret; 'npm' = npm tilde rule, bare = prefix.
    """
    c = constraint.strip().strip("\"'").strip()
    low = c.lower()
    if not c or c in ("*", "x") or any(u in low for u in _UNPARSEABLE) or " - " in c:
        return None
    out: list[tuple[V, V, str]] = []
    for alt in re.split(r"\s*\|\|?\s*", c):
        alt = alt.strip()
        if not alt:
            continue
        lo, hi, kind = (0, 0, 0), INF, None
        pos, seen = 0, False
        text = alt.replace(",", " ")
        while pos < len(text):
            if text[pos].isspace():
                pos += 1
                continue
            m = _COMPARATOR.match(text, pos)
            if not m or m.end() == pos:
                return None
            pos = m.end()
            op = m.group(1) or ""
            if op == "!=":
                continue
            comps = [m.group(2)]
            for g in (m.group(3), m.group(4)):
                if g is None or g in ("*", "x", "X"):
                    break
                comps.append(g)
            one = _one(op, tuple(int(x) for x in comps), style)
            if one is None:
                return None
            seen = True
            a, b, k = one
            lo, hi = max(lo, a), min(hi, b)
            if k != "max":
                kind = "pin" if k == "pin" and kind in (None, "pin") else "min"
        if not seen or lo >= hi:
            return None
        out.append((lo, hi, kind or "max"))
    return out or None


def point(claim: tuple[int, ...], intervals: list[tuple[V, V, str]]) -> bool:
    lo, hi = _pad(claim), _bump(claim, len(claim) - 1)
    return any(lo < b and a < hi for a, b, _ in intervals)


def compare(claim: tuple[int, ...], plus: bool, constraint: str, style: str = "pin") -> tuple[bool | None, str]:
    """(verdict, detail). verdict None = not checkable."""
    target = style == "target"
    iv = allowed(constraint, "pin" if target else style)
    if iv is None:
        return None, "constraint_not_understood"
    k = len(claim)
    if target:  # grammar 1.1: the language level the build aims at, not the toolchain that runs it
        t = iv[0][0]
        if t[:k] == claim[:k]:
            return True, "target_agrees"
        return (False, "target_raised") if t[:k] > claim[:k] else (None, "newer_than_target")
    if not plus:
        if point(claim, iv):
            return True, "compatible"
        if k >= 3 and point(claim[:2], iv):
            return False, "patch"
        if k >= 2 and point(claim[:1], iv):
            return False, "minor"
        return False, "major"
    res: list[bool | None] = []
    for a, _b, kind in iv:
        if kind == "max":
            res.append(None)
        elif kind == "pin":
            res.append(a[:k] >= claim[:k])
        elif a[:k] == claim[:k]:
            res.append(True)
        elif a[:k] > claim[:k]:
            res.append(False)
        else:
            res.append(None)
    if any(r is True for r in res):
        return True, "minimum_agrees"
    if res and all(r is False for r in res):
        return False, "minimum_raised" if all(kind != "pin" for _, _, kind in iv) else "pinned_below"
    return None, "note_stricter_than_manifest"
