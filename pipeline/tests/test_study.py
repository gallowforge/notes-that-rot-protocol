import numpy as np

from ntr.study import Curves, boot_p, ratio


def test_kaplan_meier_and_cumulative_incidence_on_a_hand_example():
    # 10 claims: events at day 10 and 40, competing removal at day 20, the rest censored at day 100
    dur = np.array([10, 20, 40, 100, 100, 100, 100, 100, 100, 100], dtype=float)
    cause = np.array([1, 2, 1, 0, 0, 0, 0, 0, 0, 0])
    c = Curves(dur, cause).at()
    # horizons 30, 90, 180, 365
    assert abs(c["km_event_free"][0] - 0.9) < 1e-9  # one event among ten by day 30
    assert abs(c["km_event_free"][1] - 0.9 * (1 - 1 / 8)) < 1e-9  # second event with eight at risk
    assert abs(c["cif_event"][0] - 0.1) < 1e-9 and abs(c["cif_competing"][0] - 0.1) < 1e-9
    assert abs(c["cif_event"][1] - 0.2) < 1e-9  # with no censoring before day 40 the incidence is the plain share
    assert c["at_risk_after"][0] == 8 and c["at_risk_after"][2] == 0
    # weights: doubling every claim changes nothing
    c2 = Curves(dur, cause).at(np.full(10, 2.0))
    assert np.allclose(c["cif_event"], c2["cif_event"])


def test_median_time_to_event():
    dur = np.array([1, 2, 3, 4, 5, 6], dtype=float)
    assert Curves(dur, np.ones(6, int)).median() == 3.0
    assert Curves(dur, np.zeros(6, int)).median() is None


def test_cluster_ratio_and_bootstrap_p():
    rng = np.random.default_rng(1)
    R = 200
    W = rng.multinomial(R, np.full(R, 1 / R), size=500).astype(float)
    num, den = rng.poisson(2, R).astype(float), np.full(R, 100.0)
    r = ratio(num, den, W, 100.0)
    assert abs(r["est"] - num.sum() / den.sum() * 100) < 1e-6 and r["ci"][0] < r["est"] < r["ci"][1]
    assert boot_p(np.random.default_rng(2).normal(5, 1, 2000)) < 0.01
    assert boot_p(np.random.default_rng(2).normal(0, 1, 2000)) > 0.5


def test_corrected_false_share_hand_example():
    import numpy as np

    from ntr.study import corrected_false_share

    # 10% flagged false; of flagged false 80% really false, 10% really true, 10% not a claim; of flagged true 2% false, 98% true
    pi = np.full(4000, 0.10)
    r = corrected_false_share(pi, {"false": 80, "true": 10, "not_a_claim": 10}, {"false": 2, "true": 98})
    expected = (0.10 * 0.80 + 0.90 * 0.02) / (0.10 * 0.90 + 0.90 * 1.00)
    assert abs(r["est"] - expected) < 1e-4
    assert r["ci"][0] < expected < r["ci"][1] and r["ci"][1] - r["ci"][0] < 0.12
    # no labels, no estimate: never a made-up number
    assert corrected_false_share(pi, {}, {"true": 5})["est"] is None


def test_restricted_mean_time_and_repository_mean():
    from ntr.study import concentration, repo_mean, rmst

    # one event at day 60 of two claims: 60 full days, then half the claims for 120 days
    c = Curves(np.array([60.0, 200.0]), np.array([1, 0]))
    assert abs(rmst(c) - 120.0) < 1e-9
    W = np.ones((200, 3))
    m = repo_mean(np.array([90.0, 0.0, 0.0]), np.array([100.0, 1.0, 0.0]), W)
    assert m["est"] == 0.45 and m["repos"] == 2  # pooled it would be 0.89
    k = concentration(np.array([8.0, 1.0, 1.0]))
    assert k["effective_repositories"] == round(100 / 66, 1) and k["largest_share"] == 0.8


def test_breaking_changes_are_split_into_left_stale_and_corrected_at_once_by_period():
    from ntr.rates import DAY, QUARTERS
    from ntr.study import periods

    q1 = QUARTERS[2][1]
    # repo 0, commit 5: one claim left stale, one corrected; repo 1, commit 9 (next quarter): corrected; one claim removed while true
    ri, cause = np.array([0, 0, 1, 1]), np.array([1, 2, 2, 2])
    C = np.array([[q1, q1 + 10 * DAY, 0, 5, 300, q1 + 30 * DAY, 3], [q1, q1 + 10 * DAY, 1, 5, 300, q1 + 30 * DAY, np.inf],
                  [q1, q1 + 100 * DAY, 1, 9, 300, q1 + 30 * DAY, np.inf], [q1, q1 + 100 * DAY, 0, 9, 300, q1 + 30 * DAY, np.inf]])
    per, fix = periods(ri, cause, C, 2, np.ones((200, 2)))
    a = fix["all"]
    assert (a["breaking_changes"], a["corrected_in_the_same_commit"], a["commits"]) == (3, 2, 2) and a["share_of_commits_that_left_a_claim_stale"]["est"] == 0.5
    assert fix["by_quarter"]["2026Q1"]["share_corrected_at_once"]["est"] == 0.5 and fix["by_quarter"]["2026Q2"]["share_corrected_at_once"]["est"] == 1.0
    assert per["around_the_cohort_scan"]["before"]["became_stale"] == 1 and per["around_the_cohort_scan"]["after"]["became_stale"] == 0
    assert abs(per["around_the_cohort_scan"]["before"]["claim_months"] - (10 + 10 + 30 + 30) / 30.44) < 0.1


def test_variants_reshape_one_row():
    from ntr.study import reshape

    r = {"born_verdict": "true", "born_reason": "exact", "subtype": "inline", "last_file_ended": False, "event": "still_true", "event_days": None, "observed_days": 100.0,
         "loose_idx": 7, "loose_days": 40.0, "moved": False, "repair": None, "repair_days": None, "false_idx": None}
    x = reshape(r, "S16")
    assert (x["event"], x["event_days"], x["false_idx"], x["repair"], x["repair_days"]) == ("became_false", 40.0, 7, "still_false", 60.0)
    assert reshape(dict(r, born_reason="suffix"), "S6") is None and reshape(r, "S6") is r and reshape(r, None) is r
    assert reshape(dict(r, event="censored_nc", event_days=9.0), "S5a")["event"] == "became_false" and reshape(dict(r, event="censored_nc"), "S5b")["event"] == "removed_true"


def test_a_bare_name_that_cannot_be_false_is_recognised():
    from ntr.study import bare_name

    assert bare_name({"ctype": "path", "subtype": "inline", "target": "config.py", "attrs": {}})
    assert not bare_name({"ctype": "path", "subtype": "link", "target": "config.py", "attrs": {}})
    assert not bare_name({"ctype": "path", "subtype": "inline", "target": "src/config.py", "attrs": {}}) and not bare_name({"ctype": "cmd_make", "subtype": "", "target": "x"})


def test_h4_needs_both_weightings_below_the_margin():
    from ntr.study import OPEN, both_ways, confirm

    def cell(use, repo, p=0.0005):
        t = {"by_use": {"est": use, "p": p}, "by_repository": {"est": repo, "p": p}}
        return {"tests": {"H4 checks per use, structural trigger minus 7-day time-to-live": t}}

    of = lambda c: confirm({"models": {}, "breaking_changes": {}, "replay": {"commits/agent/path": c}})["p_values"][OPEN[3]]
    assert of(cell(0.01, -0.02)) == 0.0005 and both_ways([(0.01, 0.001), (-0.02, 0.03)]) == (0.03, -1)
    assert of(cell(0.03, -0.3)) == 0.001 and both_ways([(0.03, 0.0005), (-0.3, 0.0005)]) == (0.001, 1)  # above the margin in one weighting: speaks against H4
    assert confirm({"models": {}, "breaking_changes": {}, "replay": {}})["p_values"] == dict.fromkeys(OPEN)


def test_a_rate_is_corrected_for_false_events_and_for_missed_staleness():
    from ntr.study import corrected_cross_section, corrected_rate

    W = np.random.default_rng(0).multinomial(50, np.full(50, 1 / 50), size=1000).astype(float)
    ev, mo = np.full(50, 2.0), np.full(50, 100.0)  # 100 events, 5,000 months
    alive = {"changed": np.full(50, 10.0), "quiet": np.full(50, 30.0)}  # 2,000 claims called true, their numbers from the data that are analysed
    strata = {"changed": {"labelled": 20, "false": 2, "labelled_strict": 10, "false_strict": 1}, "quiet": {"labelled": 10, "false": 0, "labelled_strict": 10, "false_strict": 0}}
    r = corrected_rate(ev, mo, alive, W, (45, 60), strata)
    # 100 x 0.75 real events + 2,000 x (500 x 0.1 / 2,000 = 2.5%) = 75 + 50 = 125 over 5,000 months
    assert abs(r["est"] - 2.5) < 1e-9 and r["ci"][0] < 2.5 < r["ci"][1] and r["events_missed_estimated"] == 50.0
    c = corrected_cross_section(np.full(50, 1.0), np.full(50, 1.0), np.full(50, 38.0), {"changed": np.full(50, 9.5), "quiet": np.full(50, 28.5)}, W, {"false": 20, "true": 10, "not_claim": 10}, {"real": 45, "not_real": 15}, strata)
    assert abs(c["est"] - (50 * 0.5 + 50 * 0.75 + 1900 * 0.025) / (50 * 0.75 + 50 + 1900)) < 1e-5 and c["ci"][0] < c["est"] < c["ci"][1]
    assert corrected_rate(ev, mo, alive, W, (0, 0), strata)["est"] is None
    # a claim that was never at the named place cannot have gone stale unseen: without the one false label of that sort nothing is missed
    strata["changed"] |= {"labelled_strict": 9, "false_strict": 0}
    assert corrected_rate(ev, mo, alive, W, (45, 60), strata)["est"] == 1.5 and corrected_rate(ev, mo, alive, W, (45, 60), strata, strict=False)["est"] == 2.5
    assert corrected_rate(ev, mo, alive | {"elsewhere": np.ones(50)}, W, (45, 60), strata)["est"] is None  # claims for which no label exists


def test_a_note_that_ends_with_its_target_is_neither_corrected_nor_stale():
    from ntr.rates import QUARTERS
    from ntr.study import periods

    t = QUARTERS[3][1] + 86400.0
    W = np.random.default_rng(0).multinomial(4, np.full(4, 0.25), size=300).astype(float)
    # four repositories, one claim each: left stale, corrected at once, note ended in that commit, removed while still true
    cause = np.array([1, 2, 2, 2])
    C = np.array([[t, t + 10 * 86400, code, 5, 200, np.nan, np.inf] for code in (0, 1, 2, 0)], dtype=float)
    _, fix = periods(np.arange(4), cause, C, 4, W)
    a = fix["all"]
    assert (a["breaking_changes"], a["corrected_in_the_same_commit"], a["not_counted_the_note_ended_in_that_commit"], a["commits"]) == (2, 1, 1, 2)
    assert a["share_corrected_at_once"]["est"] == 0.5


def test_a_repository_weighted_rate_is_not_decided_by_one_short_claim():
    from ntr.study import rate_by_repository

    W = np.random.default_rng(0).multinomial(3, np.full(3, 1 / 3), size=300).astype(float)
    # two ordinary repositories (10 claims, 60 months, 1 event) and one claim that broke within the hour
    r = rate_by_repository(np.array([1.0, 1.0, 1.0]), np.array([60.0, 60.0, 0.001]), np.array([10.0, 10.0, 1.0]), W)
    assert abs(r["est"] - 100 * 1.2 / 12.001) < 0.01


def test_the_variant_with_the_repositories_seen_before_reads_them_too(monkeypatch):
    from ntr import study

    asked = []
    monkeypatch.setattr(study, "run", lambda runs, **k: asked.append((k["variant"], runs, k["skip"])) or {})
    monkeypatch.setattr(study, "headline", lambda o: {})
    for v in ("S2a", "S2c"):
        study.one_variant((["cohort", "fresh"], {"a/b"}, v))
    assert asked == [("S2a", ["cohort", "fresh"], {"a/b"}), ("S2c", ["cohort", "fresh", "calib", "fresh215"], None)]


def test_copies_are_not_looked_for_in_half_a_run(monkeypatch):
    import pytest

    from ntr import study

    monkeypatch.setattr(study, "stream_files", lambda runs: iter(["x"] * 499 if runs == ["calib"] else []))
    with pytest.raises(SystemExit, match="499 repositories and not 500"):
        study.excluded_files(["cohort"])
