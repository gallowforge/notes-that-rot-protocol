"""The label error carried into the analysis: what an undone event becomes, how often, and where."""

import json
import math
from datetime import datetime, timezone

import pytest

from ntr import labelerror, labels, robust


@pytest.fixture(autouse=True)
def label_files(tmp_path, monkeypatch):
    ev = {k: {"labels": {"real": 80, "not_real": 20}, "why_not": {"not_a_claim": 5, "still_there": 5, "moved_note_still_right": 10}} for k in ("path", "command", "version")}
    (tmp_path / "packet-x-results.json").write_text(json.dumps({"audited": {"events": ev}}))
    monkeypatch.setattr(labels, "FOLDER", tmp_path)
    for f in (labelerror.measured, labelerror.share):
        f.cache_clear()
    yield
    for f in (labelerror.measured, labelerror.share):
        f.cache_clear()


def row(n, month=1, year=2026, **k):
    t = datetime(year, month, 15, tzinfo=timezone.utc).timestamp()
    return dict(dict(repo=f"r/{n}", ctype="path", group="agent", stars=10, born_verdict="true", born_time=t, event="became_false", event_days=0.0, false_idx=5, false_sha=f"s{n}", false_reason="x", event_sha=None, repair="removed", repair_days=12.0,
                     end_idx=9, cochange=False, removed_with_file=False, moved=False, removal_verdict=None), **k)


def test_measured_error_is_undone_at_the_measured_rate_and_in_the_measured_ways():
    rows = [row(n) for n in range(4000)]
    out = [labelerror.apply(r, "E1/3") for r in rows]
    undone = [o for o in out if o is None or o["event"] != "became_false"]
    want = labelerror.share("path", "3")
    assert abs(len(undone) / 4000 - want) < 0.03
    assert 0.1 < want < 0.35
    assert abs(sum(o is None for o in undone) / len(undone) - 0.25) < 0.07
    fixed = [o for o in undone if o and o["cochange"]]
    assert abs(len(fixed) / len(undone) - 0.5) < 0.07
    true = [o for o in undone if o and not o["cochange"]]
    assert all(o["event"] == "removed_true" and o["event_days"] == 12.0 and o["repair"] is None for o in true)


def test_events_of_one_commit_are_undone_together():
    a = [labelerror.apply(row(1, target=x), "E2/0") for x in range(5)]
    assert len({None if o is None else o["event"] for o in a}) == 1


def test_scenarios_put_the_errors_where_they_say():
    late, early = [row(n, 11) for n in range(500)], [row(n, 11, 2025) for n in range(500)]
    wrong = lambda rows, v: sum(o is None or o["event"] != "became_false" for o in (labelerror.apply(r, v) for r in rows))
    assert wrong(late, "E3a/0") == 0 < wrong(early, "E3a/0")
    assert wrong(early, "E3b/0") == 0 < wrong(late, "E3b/0")
    assert wrong([row(n, stars=5000) for n in range(500)], "E4b/0") == 0 < wrong([row(n, stars=5000) for n in range(500)], "E4a/0")
    assert wrong([row(n, group="doc") for n in range(500)], "E4c/0") == 0 < wrong([row(n) for n in range(500)], "E4c/0")
    assert wrong([row(n) for n in range(500)], "E4d/0") == 0 < wrong([row(n, group="doc") for n in range(500)], "E4d/0")


def test_injection_makes_the_stated_share_of_stale_claims_wrong():
    q1 = dict(month=11, year=2025)
    fixed = [row(n, event="removed_true", cochange=True, removal_verdict="false", event_sha=f"c{n}", **q1) for n in range(4000)]
    turned = sum(labelerror.apply(r, "I40")["event"] == "became_false" for r in fixed)
    assert abs(turned / (4000 + turned) - 0.40) < 0.02  # as many true stale claims as corrected ones
    assert all(labelerror.apply(row(n, 11, event="removed_true", cochange=True, event_sha=f"c{n}"), "I40")["event"] == "removed_true" for n in range(200))


def test_rubins_rule():
    same = [{"est": 2.0, "ci": [1.0, 4.0]}] * 5
    c = robust.combine(same, True)
    assert c["est"] == 2.0 and abs(c["ci"][0] - 1.0) < 1e-3 and c["share_of_variance_from_labels"] == 0
    apart = [{"est": x, "ci": [x - 1.96, x + 1.96]} for x in (0.0, 1.0, 2.0)]
    c = robust.combine(apart, False)
    assert c["est"] == 1.0 and abs(c["ci"][1] - (1 + 1.96 * math.sqrt(1 + 4 / 3))) < 1e-3
