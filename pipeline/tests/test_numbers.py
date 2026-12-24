"""The build that fills the numbers into the documents: one rounding, and nothing left open."""

import pytest

from ntr import numbers


def test_rounds_once_and_half_away_from_zero():
    assert numbers.v(1.32486) == "1.32"  # rounding to 1.325 first would give 1.33
    assert numbers.v(0.37487) == "0.37"
    assert numbers.v(0.125) == "0.13" and numbers.v(-0.125) == "-0.13"
    assert numbers.v(28920, 0) == "28,920"
    assert numbers.v(-0.0004, 2, 1, True) == "+0.00"


def test_estimate_with_interval():
    assert numbers.est({"hr": 0.8067, "ci": [0.486, 1.3388]}) == "0.81 (0.49 to 1.34)"
    assert numbers.est({"est": 0.00433, "ci": [-0.00725, 0.02794]}, 3, 1, True) == "+0.004 (-0.007 to +0.028)"


def test_build_fills_and_stops_on_an_error():
    assert numbers.build("a {{v(x, 1, 100)}}% b", {"v": numbers.v, "x": 0.4567}) == "a 45.7% b"
    with pytest.raises(SystemExit):
        numbers.build("{{missing}}", {})


def test_a_statement_that_no_longer_holds_stops_the_build():
    r = numbers.Run.__new__(numbers.Run)
    r.influence = {"x": {"conclusion": "holds without any one", "changes_the_conclusion": {}}}
    assert r.holds("x", "holds") == ""
    with pytest.raises(ValueError):
        r.holds("x", "rests on few")
    with pytest.raises(ValueError):
        r.turns("x")


def test_label_error_table_lists_only_what_changes():
    row = lambda name, changes: {"result": name, "kind": "path", "est": 2.0, "ci": [1.2, 3.0], "null": 1, "under": {"E1": {"est": 1.5, "ci": [0.9, 2.4], "changes": changes}}}
    rows = [row("ratio a", ["significance", "size"]), row("ratio b", ["size"])]
    e = numbers.Errors({"results": rows, "scenarios": {"E1": "as measured"}, "summary": {"E1": {"direction": [], "significance": ["x"], "size": ["x", "y"]}}})
    assert e.hit() == "| ratio a | paths | 2.00 (1.20 to 3.00) | E1: 1.50 (0.90 to 2.40) |"
    assert e.table() == "| E1 as measured | 0 | 1 | 2 |" and e.n() == 2
    assert e.get("ratio b", "path", "E1")["est"] == 1.5


def test_share_left_stale_without_the_checker():
    cell = lambda settled, bad: {"settled": {"k": settled}, "contradicted_of_settled": {"k": bad}}
    c = numbers.label_counts({}, {"breaking_changes": {"left stale/path 2025Q4": cell(12, 2), "corrected/path 2025Q4": cell(35, 5)}}, {})
    assert c["ml"]("path", "2025Q4") == "25"
