import numpy as np
import pandas as pd
import pytest

from earnings_alpha.signals.signals import as_of, compute_signals


def make_table(n=12, seed=0, revenue_growth=0.10):
    rng = np.random.default_rng(seed)
    ends = pd.date_range("2021-03-31", periods=n, freq="QE")
    rev = 100 * (1 + revenue_growth) ** (np.arange(n) / 4) * (1 + 0.01 * rng.standard_normal(n))
    filed = ends + pd.Timedelta(days=40)
    t = pd.DataFrame({
        "revenue": rev, "operating_income": rev * 0.2, "net_income": rev * 0.15, "ocf": rev * 0.18,
        "assets": rev * 5, "liabilities": rev * 3, "long_term_debt": rev * 1.0, "cash": rev * 0.5,
        "cik": 1,
    }, index=pd.DatetimeIndex(ends, name="end"))
    for c in ["revenue", "operating_income", "net_income", "ocf", "assets", "long_term_debt", "cash"]:
        t[f"{c}_available"] = pd.Series(filed, index=t.index)
    return t


def test_yoy_growth_matches_manual_calculation():
    t = make_table(revenue_growth=0.0)
    t["revenue"] = np.arange(1, len(t) + 1) * 10.0
    s = compute_signals(t)
    i = 8  # two years in
    expected = t["revenue"].iloc[i] / t["revenue"].iloc[i - 4] - 1
    assert s["revenue_yoy"].iloc[i] == pytest.approx(expected)


def test_acceleration_is_change_in_yoy_growth():
    t = make_table()
    s = compute_signals(t)
    i = 9
    assert s["revenue_accel"].iloc[i] == pytest.approx(s["revenue_yoy"].iloc[i] - s["revenue_yoy"].iloc[i - 1])


def test_cash_conversion_undefined_when_net_income_negative():
    t = make_table()
    t["net_income"] = -1.0
    assert compute_signals(t)["cash_conv"].isna().all()


def test_signals_do_not_use_future_quarters():
    """Changing values after quarter q must not change signals at or before q."""
    t = make_table(seed=3)
    base = compute_signals(t)
    shocked = t.copy()
    shocked.iloc[7:, shocked.columns.get_loc("revenue")] *= 5
    shocked.iloc[7:, shocked.columns.get_loc("operating_income")] *= -3
    after = compute_signals(shocked)
    cols = ["revenue_yoy", "revenue_accel", "margin_chg", "surprise", "accruals"]
    pd.testing.assert_frame_equal(base[cols].iloc[:7], after[cols].iloc[:7])


def test_point_in_time_view_hides_late_filings():
    """Before quarter k is filed, its revenue and the growth built on it must be unavailable."""
    t = make_table(seed=5)
    k = 9
    cutoff = t["revenue_available"].iloc[k] - pd.Timedelta(days=1)
    view = as_of(t, cutoff)
    assert pd.isna(view["revenue_yoy"].iloc[k])
    assert pd.isna(view["revenue_accel"].iloc[k])
    full = compute_signals(t)
    assert full["revenue_yoy"].iloc[k - 1] == pytest.approx(view["revenue_yoy"].iloc[k - 1])


def test_point_in_time_is_identical_to_full_data_when_everything_is_public():
    t = make_table(seed=6)
    decision = t["revenue_available"].max() + pd.Timedelta(days=1)
    pd.testing.assert_frame_equal(as_of(t, decision)[["revenue_yoy", "accruals"]],
                                  compute_signals(t)[["revenue_yoy", "accruals"]])


def test_restated_value_not_used_before_its_filing():
    """Editing a quarter's value must not change signals computed before its filing date."""
    t = make_table(seed=7)
    k = 8
    cutoff = t["revenue_available"].iloc[k] - pd.Timedelta(days=1)
    edited = t.copy()
    edited.iloc[k, edited.columns.get_loc("revenue")] *= 1.5
    a = as_of(t, cutoff)
    b = as_of(edited, cutoff)
    pd.testing.assert_frame_equal(a[["revenue_yoy", "revenue_accel"]], b[["revenue_yoy", "revenue_accel"]])


def test_availability_covers_inputs_eight_quarters_back():
    """surprise at quarter 8 uses revenue from quarter 0. A late filing for quarter 0
    must therefore delay the availability of quarter 8's signal."""
    t = make_table(seed=3)
    late = pd.Timestamp("2030-01-01")
    t.iloc[0, t.columns.get_loc("revenue_available")] = late
    s = compute_signals(t)
    assert s["available"].iloc[8] == late
    # Before that filing, the quarter-8 surprise is not visible.
    assert s.loc[s.index[8], "available"] > pd.Timestamp("2021-01-01")


def test_company_with_no_filings_for_some_inputs_does_not_crash():
    """Companies with an entirely empty input (e.g., no debt tags) must still produce signals."""
    t = make_table(seed=5)
    t["long_term_debt_available"] = pd.NaT
    t["long_term_debt"] = np.nan
    s = compute_signals(t)
    assert s["revenue_yoy"].notna().any()
