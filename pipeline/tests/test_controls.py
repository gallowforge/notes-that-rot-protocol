"""Controls, influence and sensitivity: small cases with an answer that can be seen by eye."""
import numpy as np

from ntr import controls, influence, sensitivity


def row(**k):
    return {"group": "agent", "ctype": "path", "born_verdict": "true", "born_reason": "exact", "truncated": False, "prevalent": False, "moves": [], "file": "pkg/api/AGENTS.md", "target": "pkg/api"} | k


def test_claims_that_cannot_break():
    assert controls.cannot_break(row()) and controls.cannot_break(row(target="pkg/")) and controls.cannot_break(row(target="pkg/api/AGENTS.md"))
    assert not controls.cannot_break(row(target="pkg/ap")) and not controls.cannot_break(row(target="pkg/api/src")) and not controls.cannot_break(row(target="."))
    assert not controls.cannot_break(row(moves=[[3, "CLAUDE.md"]])) and not controls.cannot_break(row(born_reason="suffix"))


def test_shuffle_keeps_commits_together_and_dates_in_their_repository():
    commit = np.array([0, 0, 1, 2, 3, 4, 4, 5])
    repo = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    when = np.array([10, 10, 11, 12, 20, 21, 21, 22.0])
    seen = set()
    for s in range(30):
        new = controls.shuffle_dates({"commit": commit, "repo": repo, "when": when}, np.random.default_rng(s))
        assert new[0] == new[1] and new[5] == new[6]
        for r in (0, 1):
            first = np.unique(commit[repo == r], return_index=True)[1]
            assert sorted(new[repo == r][first]) == sorted(when[repo == r][first])
        seen.add(tuple(new))
    assert len(seen) > 10


def test_leaving_out_one_repository_is_exact_and_finds_the_one_that_carries():
    num, den = np.array([5.0, 1, 1, 1, 1, 1, 1, 1]), np.full(8, 100.0)
    r = influence.of_sum("x", [(num, den)], list("abcdefgh"), 100.0)
    assert r["estimate"] == 1.5 and r["strongest"] == r["strongest"] | {"repository": "a", "without_it": 1.0}
    assert r["lowest"] == 1.0 and abs(r["highest"] - 100 * 11 / 700) < 1e-4


def test_what_influence_says_about_a_result():
    v = influence.stability
    assert v([1.2, 3], 1, {"a/b": (1.5, [0.9, 2])}, None).startswith("turns on one repository (above; without a/b null value inside")
    assert v([1.2, 3], 1, {"a/b": (1.9, [1.1, 3])}, (1.5, [0.9, 2])).startswith("turns on five")
    assert v([1.2, 3], 1, {"a/b": (1.9, [1.1, 3])}, (1.5, [1.1, 2])).startswith("holds")
    assert v([1.2, 3], 1, {"a/b": (float("nan"), None)}, None).startswith("too few")
    assert v([1.2, 3], None, {}, None) == "no null value"


def test_a_result_that_turns_on_one_repository_is_named():
    num, den = np.array([30.0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1]), np.full(12, 100.0)
    r = influence.of_sum("x", [(num, den)], list("abcdefghijkl"), null=0.015)
    assert set(r["changes_the_conclusion"]) == {"a"} and r["conclusion"].startswith("turns on one repository")


def test_factor_brings_the_splits_to_five_percent():
    rng = np.random.default_rng(3)
    est = rng.normal(0, 1.5, 40_000)  # the true spread is 1.5 times what the intervals say
    f = controls.factor(est, np.full(len(est), 1.96))
    assert abs(f - 1.5) < 0.03 and abs((np.abs(est) > 1.96 * f).mean() - 0.05) < 1e-3


def test_sensitivity_names_the_choice_that_changes_the_conclusion():
    n = "RQ2 hazard ratio against path claims"
    T = {"main analysis": {name: {} for _, name, *_ in sensitivity.PANELS} | {n: {"version": {"est": 2.0, "ci": [1.5, 3.0]}}},
         "S1 x": {n: {"version": {"est": 1.4, "ci": [0.9, 2.0]}}}, "S2a y": {n: {"version": {"est": 1.9, "ci": [1.4, 2.0]}}}}
    d = next(x for x in sensitivity.differences(T) if x["result"] == n)
    assert not d["robust"] and [r["choice"] for r in d["differs_under"]] == ["S1 x"] and d["choices_shown"] == 2
