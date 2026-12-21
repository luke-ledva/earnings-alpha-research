import numpy as np
import pytest

from earnings_alpha.statistics.inference import bh_qvalues, newey_west


def test_newey_west_reduces_to_t_test_without_autocorrelation_lags():
    x = np.array([1.0, -1.0, 2.0, -2.0, 0.5, -0.5, 1.5, -1.5])
    r = newey_west(x, lags=0)
    se = x.std(ddof=0) / np.sqrt(len(x))
    assert r["mean"] == pytest.approx(x.mean())
    assert r["se"] == pytest.approx(se)


def test_newey_west_widens_se_for_positively_autocorrelated_series():
    rng = np.random.default_rng(0)
    e = rng.standard_normal(400)
    x = np.zeros(400)
    for i in range(1, 400):
        x[i] = 0.8 * x[i - 1] + e[i]
    assert newey_west(x, lags=6)["se"] > newey_west(x, lags=0)["se"]


def test_bh_matches_hand_computed_example():
    p = [0.01, 0.04, 0.03, 0.20]
    q = bh_qvalues(p)
    # sorted: .01,.03,.04,.20 -> raw*m/rank: .04,.06,.0533,.20 -> monotone: .04,.0533,.0533,.20
    assert q[0] == pytest.approx(0.04)
    assert q[2] == pytest.approx(0.04 * 4 / 3)
    assert q[1] == pytest.approx(0.04 * 4 / 3)
    assert q[3] == pytest.approx(0.20)


def test_bh_ignores_nan_and_stays_in_unit_interval():
    q = bh_qvalues([np.nan, 0.9, 0.5])
    assert np.isnan(q[0])
    assert np.all((q[1:] >= 0) & (q[1:] <= 1))


def test_newey_west_p_value_uses_t_distribution_for_small_samples():
    from scipy import stats as sps
    rng = np.random.default_rng(1)
    x = rng.standard_normal(12) + 0.8
    r = newey_west(x, lags=0)
    p_normal = 2 * (1 - sps.norm.cdf(abs(r["t"])))
    assert r["p"] > p_normal
