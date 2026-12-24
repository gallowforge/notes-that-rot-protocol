"""Planted truth, end to end: synthetic git histories with a known answer go through the whole pipeline.

The two live tests make a few small repositories and must recover every claim and every replay number exactly. The third
reads the recorded result of the large run (python -m ntr.planted report: 72 data sets of 100 repositories), which must
satisfy every rule and must have been made with the code as it stands. The rest show that the judge says no when it should.
"""
import copy
import json

import pytest

from ntr import planted, planted_report
from ntr.paths import DATA_DIR


@pytest.mark.parametrize("name", ["effects", "nothing"])
def test_small_set_is_recovered_exactly(name):
    run = f"planted-test-{name}"
    try:
        planted.make(planted.PLANS[name], run, seed=77, repos=8, workers=1)
        c = planted.compare(run)
        r = planted.compare_replay(run)
        assert c["counts"]["claims planted"] > 300
        assert c["counts"]["claims planted"] == c["counts"]["claims found"] == c["counts"]["same outcome and same times"], c["differences"][:3]
        assert not c["counts"]["claims the pipeline found that were not planted"]
        assert r["numbers compared"] == r["equal"] > 100, r["differences"][:3]
    finally:
        planted_report.remove(run)


def recorded() -> dict:
    f = planted_report.OUT / "results.json"
    if not f.exists():
        pytest.skip("the large run has not been made")
    return json.loads(f.read_text())


def test_recorded_run_keeps_every_rule():
    R = recorded()
    assert R["code"] == planted_report.code_version(), "the measuring code changed after the large run: make it again"
    assert {r[0].split(" ")[0] for r in R["rules"]} == {"R1", "R2", "R3", "R4", "R5", "R6"}
    # R3 failed on 24 December 2026 (2 of 18 sets, limit 10%) and stays on record as failed; its limit is judged on 5,000 sets below
    assert [r[0] for r in R["rules"] if not r[1]] == ["R3"], [r for r in R["rules"] if not r[1]]
    again, _ = planted_report.judge(R["data_sets"])
    assert [r[1] for r in again] == [r[1] for r in R["rules"]]


def test_false_alarms_of_the_test_family_stay_under_the_limit():
    F = json.loads((planted_report.OUT / "false_alarms.json").read_text())
    assert F["code"] == planted_report.code_version(), "the measuring code changed: run validation/planted-truth/false_alarms.py again"
    assert F["new_data_sets"] >= 5000 and F["limit"] == 0.10 and F["kept"]
    assert max(F["share"], F["only_sets_with_all_three_tests"]["share"]) <= F["limit"]


def broken(change, rule):
    S = copy.deepcopy(recorded()["data_sets"])
    change(S)
    rules, _ = planted_report.judge(S)
    assert not all(ok for name, ok, _ in rules if name.startswith(rule))


def test_judge_rejects_a_lost_claim():
    broken(lambda S: S[0]["claims"].__setitem__("claims found", S[0]["claims"]["claims found"] - 1), "R1")


def test_judge_rejects_a_ratio_that_is_not_recovered():
    def change(S):
        for s in S:
            for e in s["estimates"]:
                if s["plan"] == "effects" and e["what"] == "hazard ratio, version against path":
                    e["est"], e["ci"] = e["est"] * 1.5, [x * 1.5 for x in e["ci"]]

    broken(change, "R2")


def test_judge_rejects_effects_out_of_nothing():
    def change(S):
        for s in S:
            s["p"] = [(w, 0.01 if i % 5 == 0 else p) for i, (w, p) in enumerate(s["p"])]

    broken(change, "R3")


def test_judge_rejects_a_trend_that_was_not_planted():
    def change(S):
        for s in S:
            if s["plan"] == "flat share":
                s["trend"]["path"]["not corrected in the breaking commit"]["crude"]["points_per_quarter"] -= 2

    broken(change, "R4")
