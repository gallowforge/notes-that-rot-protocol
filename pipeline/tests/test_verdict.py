"""The verdict program, with made-up results whose answer is known: a clean one, one that a single repository decides, one that only the label error
decides, and samples that disagree."""

import ast
import copy
import json
import math
import re
from pathlib import Path

import pytest

from ntr import study, verdict

H2D, H3A, H3B, H4 = study.OPEN
CLEAN = {"est": 1.6, "ci": [1.3, 1.97], "p": 0.00001}
NOTHING = {"est": 1.02, "ci": [0.8, 1.3], "p": 0.87}


def world(**tests):
    """Results of a made-up run. tests: name -> {est, ci, p}; H4 gets the same number in both weightings."""
    res, inf, rob, main = {}, {}, {}, {}
    for name in study.OPEN:
        x = tests.get(name, {"est": -0.02, "ci": [-0.03, -0.01], "p": 1e-6} if name == H4 else CLEAN)
        rows, keys, _ = verdict.TESTS[name]
        res[name] = {w: x | {"p_against_the_margin": x["p"]} for w in ("by_use", "by_repository")} if name == H4 else {"hr": x["est"], "ci": x["ci"], "p": x["p"]}
        main[name] = study.both_ways([(x["est"], x["p"])] * 2)[0] if name == H4 else x["p"]
        for r in rows:
            inf[r] = {"what": r, "estimate": x["est"], "ci": x["ci"], "p": x["p"], "null": study.H4_MARGIN if name == H4 else 1.0, "without": {f"r/{i}": dict(x) for i in range(3)}}
        for k in keys:
            rob[k] = {"under": {s: dict(x) for s in ("E1", "E4c", "E4d")}}
    C = {"p_values": main, "results": res, "factor_on_hazard_ratios": 1.0, "factor_on_the_interval_of_H4_by_use": {"path": 1.0}}
    return [C, inf, rob, {"S1 other": {}}, True]


def by(name, w):
    return verdict.tests(*w)[name]


def test_holm_by_hand():
    h = verdict.holm({"a": 0.001, "b": 0.02, "c": 0.04, "d": None})
    # four tests counted: 0.001 x 4, 0.02 x 3, 0.04 x 2; b fails at 0.05 / 3 and stops c
    assert [h[k]["significant"] for k in "abcd"] == [True, False, False, False]
    assert [h[k]["adjusted"] for k in "abcd"] == [0.004, 0.06, 0.08, None]
    assert h["a"]["level"] == 0.0125 and h["b"]["level"] == h["c"]["level"] == pytest.approx(0.05 / 3)
    all_in = verdict.holm({"a": 0.001, "b": 0.01, "c": 0.02, "d": 0.05})
    assert all(x["significant"] for x in all_in.values()) and all_in["d"]["level"] == 0.05


def test_the_answers():
    r = verdict.of_ratio
    assert r(1.6, 0.001, [1.2, 2.1], 0.0125, 0) == r(1.6, 0.001, [1.2, 2.1], 0.0125, 1) == "supported"
    assert r(0.6, 0.001, [0.4, 0.8], 0.0125, 1) == "contradicted"
    assert r(1.02, 0.8, [0.8, 1.3], 0.05, 0) == "alike" and r(1.4, 0.2, [0.8, 2.4], 0.05, 0) == "undecided"
    assert r(1.3, 0.03, [1.03, 1.45], 0.0125, 0) == "undecided"  # not significant at its level, and the interval does not hold 1
    assert verdict.of_h4([(-0.01, 0.001), (-0.02, 0.004)], 0.0125) == "supported"
    assert verdict.of_h4([(-0.01, 0.001), (-0.02, 0.02)], 0.0125) == "undecided"
    assert verdict.of_h4([(0.05, 0.001), (-0.02, 0.001)], 0.0125) == "contradicted"


def test_a_clean_result_is_supported():
    T = verdict.tests(*world())
    assert {x["verdict"] for x in T.values()} == {"supported"} and all(not x["decided_by"] for x in T.values())


def test_one_repository_decides():
    w = world()
    w[1][verdict.TESTS[H3B][0][0]]["without"]["r/1"] = {"est": 1.3, "ci": [0.95, 1.8], "p": 0.1}
    x = by(H3B, w)
    assert x["verdict"] == "not established" and x["answer_before_the_checks"] == "supported" and x["decided_by"] == ["one repository"]
    assert x["notes"] == ["without r/1: undecided"]
    assert by(H3A, w)["verdict"] == "supported"
    # the other direction: "no difference" that depends on one repository is not claimed either
    w = world(**{H3B: NOTHING})
    w[1][verdict.TESTS[H3B][0][0]]["without"]["r/2"] = {"est": 1.6, "ci": [1.2, 2.1], "p": 0.0005}
    assert by(H3B, w)["verdict"] == "not established" and by(H3B, w)["answer_before_the_checks"] == "alike"


def test_one_repository_decides_at_the_corrected_level_only():
    """Without it the 95% interval still excludes 1, but the p-value misses the level that Holm's procedure gives the test."""
    w = world()
    w[1][verdict.TESTS[H3B][0][0]]["without"]["r/1"] = {"est": 1.4, "ci": [1.02, 1.9], "p": 0.04}
    w[0]["p_values"][H3B] = w[0]["results"][H3B]["p"] = 1e-9  # the smallest p of the four: its level is 0.0125
    assert by(H3B, w)["level"] == 0.0125 and by(H3B, w)["verdict"] == "not established"


def test_only_label_error_decides():
    w = world()
    w[2][verdict.TESTS[H3A][1][0]]["under"]["E1"] = {"est": 1.4, "ci": [0.9, 2.2], "p": 0.13}
    x = by(H3A, w)
    assert x["verdict"] == "not established" and x["decided_by"] == ["label error"] and x["notes"] == ["under E1: undecided"]


def test_the_comparison_of_two_groups_also_has_to_stand_when_the_errors_sit_in_one_of_them():
    w = world()
    w[2][verdict.TESTS[H2D][1][0]]["under"]["E4c"] = {"est": 1.1, "ci": [0.9, 1.35], "p": 0.4}
    assert by(H2D, w)["verdict"] == "supported"  # events of README and CONTRIBUTING have labels: E1 holds their own share
    w[4] = False
    assert by(H2D, w)["verdict"] == "not established" and by(H2D, w)["notes"] == ["under E4c: alike"]


def test_an_undecided_result_stays_undecided_whatever_the_checks_say():
    w = world(**{H3A: {"est": 1.4, "ci": [0.8, 2.4], "p": 0.2}})
    w[1][verdict.TESTS[H3A][0][0]]["without"]["r/0"] = {"est": 2.0, "ci": [1.4, 2.9], "p": 0.0001}
    x = by(H3A, w)
    assert x["verdict"] == "undecided" and x["notes"] == ["without r/0: supported"] and x["decided_by"] == []


def two_samples(w, name, a, b):
    k, kind = verdict.TESTS[name][1][0]
    w[3] = {"S2a: cohort": {"repositories": 9, k: {kind: a}}, "S2b: fresh": {"repositories": 9, k: {kind: b}}}
    return w


def test_samples_that_disagree():
    up, down, more = {"est": 2.0, "ci": [1.6, 2.5]}, {"est": 0.6, "ci": [0.45, 0.8]}, {"est": 1.2, "ci": [1.05, 1.37]}
    x = by(H3B, two_samples(world(), H3B, up, down))
    assert x["verdict"] == "not established" and x["decided_by"] == ["the two samples"]
    x = by(H3B, two_samples(world(), H3B, up, more))
    assert x["verdict"] == "supported" and "no pooled size" in x["notes"][0] and x["samples"][0]["fresh"]["est"] == 1.2
    assert by(H3B, two_samples(world(), H3B, up, up))["notes"] == []
    assert by(H3B, world())["samples"] == "one sample only"
    none = two_samples(world(), H3B, up, up)
    none[3]["S2b: fresh"][verdict.TESTS[H3B][1][0][0]] = {}
    assert by(H3B, none)["samples"] == [{"note": "too few events in one of the samples"}]


def test_a_missing_input_stops_the_program():
    for i, cut in ((1, lambda t: t.pop(verdict.TESTS[H3B][0][0])), (2, lambda t: t[verdict.TESTS[H3B][1][0]]["under"].pop("E1")), (2, lambda t: t.pop(verdict.TESTS[H3B][1][0]))):
        w = world()
        cut(w[i])
        with pytest.raises(SystemExit):
            verdict.tests(*w)


def test_a_test_with_too_few_events_gives_no_result_and_still_counts():
    w = world()
    w[0]["p_values"][H3A] = None
    T = verdict.tests(*w)
    assert T[H3A]["verdict"] == "too few events" and T[H2D]["level"] <= 0.05 and min(x["level"] for x in T.values() if x["level"]) == 0.0125


def test_a_small_difference_is_called_small():
    w = world(**{H3B: {"est": 1.2, "ci": [1.1, 1.31], "p": 1e-5}})
    assert by(H3B, w)["verdict"] == "supported" and by(H3B, w)["difference_is_small"]
    assert "a small difference" in verdict.page({"tests": verdict.tests(*w), "findings": {}, "numbers": {}})


def found(name, ci, est):
    inf, rob = {}, {}
    for i, k, null, _ in verdict.FINDINGS[name]:
        x = {"est": est, "ci": ci}
        inf[i] = {"what": i, "estimate": est, "ci": ci, "null": null, "without": {"r/0": x | {"p": None}}}
        rob[k] = {"under": {"E1": dict(x)}}
    return inf, rob


def test_findings_of_the_slice():
    name = "the share of breaking changes to path claims that the same commit corrects rose"
    N2 = {"N2 shuffled dates, path": {"real_slope_outside": True}}
    see = lambda i, r, n2=N2: verdict.findings(i, r, {}, n2)[name]
    i, r = found(name, [-15.0, -4.0], -9.0)
    assert see(i, r)["verdict"] == "replicated" and see(i, r, {"N2 shuffled dates, path": {"real_slope_outside": False}})["verdict"] == "not replicated"
    i[verdict.FINDINGS[name][1][0]]["without"]["r/0"] = {"est": -5.0, "ci": [-11.0, 1.0], "p": None}  # inside repositories
    assert see(i, r)["verdict"] == "not established" and see(i, r)["decided_by"] == ["one repository"]
    i, r = found(name, [-15.0, -4.0], -9.0)
    r[verdict.FINDINGS[name][0][1]]["under"]["E1"]["ci"] = [-12.0, 0.5]
    assert see(i, r)["decided_by"] == ["label error"]
    assert see(*found(name, [-5.0, 2.0], -1.0))["verdict"] == "not replicated" and see(*found(name, [2.0, 9.0], 5.0))["verdict"] == "the opposite"
    assert verdict.findings({}, {}, {}, {})[name]["verdict"] == "too few events"


def test_numbers_without_a_null_value():
    row = {"what": "RQ3 share of stale claims repaired, path", "estimate": 0.5, "ci": [0.4, 0.6], "null": None, "lowest": 0.45, "highest": 0.55}
    n = lambda **k: verdict.numbers({"x": row | k} | {row["what"]: row | k}, {("RQ3 share of stale claims repaired", "path"): {"under": {"E1": {"est": k.get("e1", 0.52)}}}})[row["what"]]
    assert n()["verdict"] == "stands" and n(lowest=0.39)["verdict"] == n(e1=0.61)["verdict"] == "not established"


def test_p_value_from_an_interval():
    assert verdict.normal_p(2.0, [2.0 / math.exp(0.196), 2.0 * math.exp(0.196)], 1.0) < 1e-9
    assert abs(verdict.normal_p(1.96, [0.0, 3.92], 0.0) - 0.05) < 1e-4


def test_no_other_module_gives_a_verdict():
    """The words of the verdicts appear in no text that another module prints or writes (comments and docstrings may explain them)."""
    words = re.compile(r"\b(supported|not established|replicated|undecided)\b", re.I)
    for f in Path(verdict.__file__).parent.glob("*.py"):
        if f.name == "verdict.py":
            continue
        tree = ast.parse(f.read_text())
        docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)}
        said = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and words.search(n.value)]
        assert not said, f"{f.name}: {said[:2]}"


def test_the_page_and_the_file(tmp_path, monkeypatch):
    C, inf, rob, V, _ = world()
    base = tmp_path / "stream" / "x"
    base.mkdir(parents=True)
    monkeypatch.setattr(verdict, "DATA_DIR", tmp_path)
    monkeypatch.setattr(verdict.labels, "with_documents", lambda: True)
    for f in verdict.FINDINGS:
        i, r = found(f, [2.0, 4.0], 3.0)
        inf, rob = inf | i, rob | r
    write = lambda n, x: (base / f"{n}.json").write_text(json.dumps(x))
    write("controls", {"calibrated": C, "N2 shuffled dates, path": {"real_slope_outside": True}, "N2 shuffled dates, command": {"real_slope_outside": True}})
    write("influence", [x | {"lowest": 0, "highest": 1} for x in inf.values()])
    write("robust", {"results": [{"result": a, "kind": k} | copy.deepcopy(x) for (a, k), x in rob.items()]})
    write("study_variants", V)
    verdict.main(["x"])
    T = json.loads((base / "verdicts.json").read_text())
    assert T["tests"][H2D]["verdict"] == "supported" and T["findings"]["version claims go stale faster than path claims"]["verdict"] == "replicated"
    assert (base / "verdicts.md").read_text().count("| supported |") == 4


def test_verdicts_in_words():
    fell = {"verdict": "not established", "answer_before_the_checks": "supported", "notes": ["without a/b: undecided"]}
    assert verdict.said(fell) == "not established (before the checks: supported)"
    assert verdict.said({"verdict": "supported", "difference_is_small": True}) == "supported, a small difference"
    T = {"numbers": {"x": {"verdict": "stands", "notes": []}, "y": {"verdict": "not established", "notes": ["under E1 it is 3"]}}}
    assert verdict.numbers_in_words(T) == "Of 2 numbers without a null value 1 stand. Not established: y (under E1 it is 3)."
    far, near = {"est": 2.0, "ci": [1.8, 2.2]}, {"est": 0.5, "ci": [0.45, 0.55]}
    assert "contradict" in verdict.samples_in_words(far, near, "H2d") and "same side" in verdict.samples_in_words(far, {"est": 1.2, "ci": [1.1, 1.3]}, "H2d")
    assert "no contradiction" in verdict.samples_in_words(far, {"est": 2.1, "ci": [1.0, 4.0]}, "H2d")
