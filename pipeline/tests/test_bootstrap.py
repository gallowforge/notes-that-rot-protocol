"""The exact bootstrap against brute force: a very large number of random draws must give the same percentiles and p-values."""
import numpy as np
import pytest

from ntr import bootstrap as B


def data(kind, R=300, seed=1):
    r = np.random.default_rng(seed)
    den = np.where(r.random(R) < 0.6, np.round(r.lognormal(3, 1.8, R)), 0.0)
    if kind == "share":
        return r.binomial(den.astype(int), r.beta(0.5, 3, R)).astype(float), den
    if kind == "difference":
        return den * r.normal(0.01, 0.05, R), den
    if kind == "few":  # events in a handful of repositories: the lower end is exactly zero
        n = np.zeros(R)
        n[:2], den[:2] = [3, 5], [40, 60]
        return n, den
    return np.where(den > 0, r.random(R), 0.0), (den > 0).astype(float)  # every repository counted once


@pytest.mark.parametrize("kind", ["share", "difference", "few", "by repository"])
def test_percentiles_and_p_values_agree_with_brute_force(kind):
    n, d = data(kind)
    v = np.concatenate([(W @ n) / (W @ d) for W in B.blocks(len(n), 200_000, 5)])
    sd = v.std()
    for q in (0.025, 0.975):
        assert abs(B.quantile(n, d, q) - np.quantile(v, q)) < 0.025 * sd
    null = float(np.quantile(v, 0.04))
    brute = 2 * min((v <= null).mean(), (v >= null).mean())
    assert B.p_value(n, d, null) == pytest.approx(brute, abs=0.004)


def test_an_interval_without_spread_is_a_point():
    d = np.array([5.0, 7.0, 0.0])
    assert B.interval(np.zeros(3), d) == [0.0, 0.0]
    assert B.interval(d, d) == [1.0, 1.0]
    assert B.interval(np.zeros(3), np.zeros(3)) is None


def test_few_events_reach_down_to_zero():
    n, d = data("few")
    assert B.interval(n, d)[0] == 0.0


def test_mean_of_one_ratio_is_that_ratio():
    n, d = data("share")
    a, b = B.interval(n, d), B.mean_of_ratios([(n, d)])
    assert np.allclose(a, b, atol=0.02 * (a[1] - a[0]))
