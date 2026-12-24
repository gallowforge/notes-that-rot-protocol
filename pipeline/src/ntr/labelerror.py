"""The checker's measured errors, carried into every result (PROTOCOL.md, section 8.2).

The labels say how many of the claims reported as gone stale really had. They do not say which of the unlabelled ones
are wrong. So a share of the events is undone at random, the whole analysis is repeated, and this is done many times
(multiple imputation). `ntr.robust` combines the repetitions.

An undone event becomes one of three things, in the proportions the labels show:
  no claim    the text never was a claim about the repository: the row leaves the analysis
  still true  the thing was still there: the claim goes on, and counts as true, until it leaves the note
  corrected   the note no longer said it after that commit: corrected in the breaking commit

Events of one commit are undone together, since one mistake usually hits all claims a commit touched.

Scenarios (variant names are SCENARIO/REPETITION):
  E1  the error as measured, per kind of claim, with its uncertainty (a new draw of the share in every repetition)
  E2  the largest error the 95% intervals allow, per kind of claim
  E3a the same size on average, but falling over the five quarters from twice that to none: an error that would imitate a fall
  E3b the same, rising from none to twice that
  E4a all errors in repositories above 1,000 stars, at twice the rate; E4b all in the others
  E4c errors only in instruction files, none in README and CONTRIBUTING; E4d the mirror image, errors only in README and CONTRIBUTING
  E5  E3a, and changes counted as "corrected" that were none, from none in the first quarter to CORRECTED_WRONG in the last
Injected into data without error (planted truth only):
  Inn with true breaking changes that were corrected at once reported as left stale instead, so that nn% of the stale claims
      reported in the first quarter are wrong, falling evenly to none in the fifth
"""

from __future__ import annotations

import functools
import hashlib
import random
from datetime import datetime, timezone

from . import labels
from .policy import kind_of
from .stats import wilson

SCENARIOS = {"E1": "event errors as measured", "E2": "event errors at the end of their interval", "E3a": "event errors that fall over time", "E3b": "event errors that rise over time",
             "E4a": "event errors only in popular repositories", "E4b": "event errors only in less popular repositories", "E4c": "event errors only in instruction files", "E4d": "event errors only in README and CONTRIBUTING",
             "E5": "errors that fall over time, and wrong corrections that rise"}
FIRST = 2025 * 4 + 3  # 2025Q4, the first of the five quarters
WHY = {"not_a_claim": "no claim", "not_about_this_repository": "no claim", "still_there": "still true", "generated_or_local": "still true", "moved_note_still_right": "corrected", "other": "still true"}


@functools.lru_cache(maxsize=None)
def measured() -> dict:
    """kind -> (real, labelled, upper end of the error share); "types" -> shares of what a wrong event was; "corrected" -> wrong share of corrections.

    All labels are used (`ntr.labels`). Path events of README and CONTRIBUTING have a share of their own once they are labelled ("doc/path")."""
    ev, out, types = labels.pooled()["audited"]["events"], {}, {"no claim": 0.5, "still true": 0.5, "corrected": 0.5}
    for k, e in ev.items():
        n = sum(e["labels"].values())
        real = e["labels"].get("real", 0)
        out[k] = (real, n, 1 - wilson(real, n)[1])
        for w, c in e["why_not"].items():
            types[WHY.get(w, "no claim")] += c
        types["no claim"] += e["labels"].get("cannot_tell", 0)
    out["types"] = {t: c / sum(types.values()) for t, c in types.items()}
    out["corrected"] = 0.1  # an assumption of scenario E5, not a measurement
    return out


def draw(*key) -> float:
    return int.from_bytes(hashlib.sha256("|".join(map(str, key)).encode()).digest()[:7], "big") / 2**56


@functools.lru_cache(maxsize=None)
def share(kind: str, repetition: str) -> float:
    real, n, _ = measured()[kind]
    return random.Random(f"{kind}/{repetition}").betavariate(n - real + 0.5, real + 0.5)


def step(r: dict) -> int:
    """0 for the first of the five quarters (and anything before) to 4 for the last, at the time of the change."""
    t = datetime.fromtimestamp(r["born_time"] + (r["event_days"] or 0.0) * 86400, timezone.utc)
    return min(4, max(0, t.year * 4 + (t.month - 1) // 3 - FIRST))


def group_kind(r: dict) -> str:
    """The kind of claim, for README and CONTRIBUTING under a name of its own when events of theirs have been labelled."""
    k = kind_of(r)
    return f"doc/{k}" if r["group"] == "doc" and f"doc/{k}" in measured() else k


def error(r: dict, scenario: str, repetition: str) -> float:
    k = group_kind(r)
    if scenario == "E1":
        return share(k, repetition)
    top = measured()[k][2]
    fall = 1 - step(r) / 4
    popular = (r["stars"] or 0) > 1000
    return {"E2": top, "E3a": 2 * top * fall, "E3b": 2 * top * (1 - fall), "E4a": 2 * top * popular, "E4b": 2 * top * (not popular), "E4c": top * (r["group"] == "agent"), "E4d": top * (r["group"] == "doc"), "E5": 2 * top * fall}[scenario]


def apply(r: dict, variant: str) -> dict | None:
    scenario, _, repetition = variant.partition("/")
    if r["born_verdict"] != "true":
        return r
    fixed = r["event"] == "removed_true" and r["cochange"] and not r["removed_with_file"] and not r["moved"]
    if scenario[0] == "I":
        e = int(scenario[1:]) / 100 * (1 - step(r) / 4)
        if fixed and draw(variant, r["repo"], r["event_sha"]) < min(1.0, e / (1 - e)):  # with a true share of one half, this makes e of the stale claims wrong
            return dict(r, event="became_false", false_idx=r["end_idx"], false_sha=r["event_sha"], repair="still_false", repair_days=1.0, cochange=False)
        return r
    if scenario == "E5" and fixed and draw(variant, "corrected", r["repo"], r["event_sha"]) < measured()["corrected"] * step(r) / 4:
        return dict(r, cochange=False, removal_verdict="true")  # the text left the note, but nothing had broken
    if r["event"] != "became_false" or draw(variant, r["repo"], r["false_sha"]) >= error(r, scenario, repetition):
        return r
    u, types = draw(variant, "type", r["repo"], r["false_sha"]), measured()["types"]
    if u < types["no claim"]:
        return None
    back = dict(r, false_idx=None, false_sha=None, false_reason=None, cochange=False, removal_verdict=None)
    if u < types["no claim"] + types["corrected"]:
        return dict(back, event="removed_true", end_idx=r["false_idx"], repair=None, repair_days=None, cochange=True, removal_verdict="false", removed_with_file=False, moved=False)
    if r["repair"] in ("removed", "note_ended", "merged"):
        return dict(back, event="removed_true", event_days=(r["event_days"] or 0.0) + (r["repair_days"] or 0.0), repair=None, repair_days=None, removal_verdict="true", moved=r["repair"] == "merged")
    return dict(back, event="still_true", event_days=None, end_idx=None, repair=None, repair_days=None)
