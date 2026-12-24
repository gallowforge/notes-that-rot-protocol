import numpy as np

from ntr.rates import DAY, MONTH, QUARTERS, merged_levels, poisson, poisson_within, split


def test_split_puts_exposure_and_event_in_the_right_age_band_and_quarter():
    start = np.array([QUARTERS[2][1] + 80 * DAY])  # 80 days into the first quarter of 2026 (90 days long)
    c = split(start, start + 40 * DAY, np.array([1]), np.array([[7]]))
    cells = {(int(a), int(q)): (e, round(m * MONTH, 3)) for a, q, e, m in zip(c["age"], c["quarter"], c["events"], c["months"])}
    # days 0-7 and 7-10 in Q1, 10-30 and 30-40 in Q2; the event on day 40 falls into the third age band
    assert cells == {(0, 2): (0, 7.0), (1, 2): (0, 3.0), (1, 3): (0, 20.0), (2, 3): (1, 10.0)}
    cut = split(start, start + 40 * DAY, np.array([1]), np.array([[7]]), max_age=30)
    assert cut["events"].sum() == 0 and abs(cut["months"].sum() * MONTH - 30) < 1e-3


def sim(R=600, beta=0.7, seed=3, frailty=0.0):
    rng = np.random.default_rng(seed)
    repo = np.repeat(np.arange(R), 4)
    x = np.tile([0, 1, 0, 1], R).astype(float)
    q = np.tile([0, 0, 1, 1], R).astype(float)
    f = np.exp(rng.normal(0, frailty, R))[repo] if frailty else 1.0
    months = rng.uniform(5, 30, len(x))
    y = rng.poisson(0.03 * f * months * np.exp(beta * x - 1.2 * q))
    return y.astype(float), months, np.column_stack([x, q]), repo


def test_poisson_recovers_the_hazard_ratio_with_period_in_the_model():
    y, m, X, repo = sim()
    r = poisson(y, m, X, ["x", "q"], repo, ["x"])["hazard_ratio"]["x"]
    assert r["ci"][0] < np.exp(0.7) < r["ci"][1] and r["ci"][1] / r["ci"][0] < 1.6
    y, m, X, repo = sim(frailty=1.2)
    r = poisson_within(y, m, X, ["x", "q"], repo, ["x"])
    assert r["hazard_ratio"]["x"]["ci"][0] < np.exp(0.7) < r["hazard_ratio"]["x"]["ci"][1] and r["repositories_with_both_groups"]["x"] == r["repositories_with_events"]


def test_the_interval_covers_the_truth_about_as_often_as_it_should():
    hit = 0
    for s in range(200):
        y, m, X, repo = sim(R=150, beta=0.3, seed=s, frailty=0.8)
        lo, hi = poisson(y, m, X, ["x", "q"], repo, ["x"])["hazard_ratio"]["x"]["ci"]
        hit += lo < np.exp(0.3) < hi
    assert 178 <= hit <= 199


def test_levels_without_enough_events_are_merged():
    lv = merged_levels(np.array([0, 1, 2, 3]), np.array([1.0, 20.0, 0.0, 9.0]))
    assert len(set(lv)) == 2 and lv[0] == lv[1]
