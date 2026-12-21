import numpy as np
import pandas as pd

from earnings_alpha.backtesting.cross_section import (long_short_net, monthly_cross_section, monthly_ic,
                                                      quintile_spread)


def synthetic(n_months=12, n_names=30, seed=0, sign=+1):
    """Returns that load on the signal with the sign given. A correct test reports a positive
    expected-direction result for the matching sign and for the opposite sign with the flipped
    expected direction."""
    rng = np.random.default_rng(seed)
    rows = []
    for m in range(n_months):
        x = rng.standard_normal(n_names)
        ret = sign * 0.05 * x + 0.001 * rng.standard_normal(n_names)
        for i in range(n_names):
            rows.append({"cik": i, "entry_date": pd.Timestamp("2021-01-15") + pd.DateOffset(months=m),
                         "quarter_end": pd.Timestamp("2020-12-31"), "sig": x[i], "ret": ret[i]})
    return pd.DataFrame(rows)


def test_quintile_spread_is_positive_when_expected_direction_holds():
    cs = monthly_cross_section(synthetic(sign=+1))
    sp, _ = quintile_spread(cs, "sig", "ret", sign=+1)
    assert sp.mean() > 0


def test_quintile_spread_flips_sign_for_lower_is_better_signal():
    cs = monthly_cross_section(synthetic(sign=-1))
    sp, _ = quintile_spread(cs, "sig", "ret", sign=-1)
    assert sp.mean() > 0


def test_long_short_gross_is_positive_when_expected_direction_holds_for_both_signs():
    for sign in (+1, -1):
        cs = monthly_cross_section(synthetic(sign=sign, seed=2))
        ls = long_short_net(cs, "sig", "ret", sign=sign)
        assert ls.gross.mean() > 0, f"sign={sign}"


def test_monthly_cross_section_keeps_one_row_per_company_per_month():
    d = synthetic()
    d = pd.concat([d, d.assign(quarter_end=pd.Timestamp("2021-03-31"))])  # duplicate company-months
    cs = monthly_cross_section(d)
    assert not cs.duplicated(["cik", "month"]).any()


def test_monthly_ic_is_high_for_informative_signal():
    cs = monthly_cross_section(synthetic(sign=+1, seed=4))
    ic = monthly_ic(cs, "sig", "ret")
    assert ic.mean() > 0.5


def test_borrow_fee_reduces_net_return_but_not_gross():
    cs = monthly_cross_section(synthetic(sign=+1, seed=7))
    base = long_short_net(cs, "sig", "ret", sign=+1, cost_bps=10, borrow_annual=0.0)
    borrowed = long_short_net(cs, "sig", "ret", sign=+1, cost_bps=10, borrow_annual=0.05)
    assert np.allclose(base.gross, borrowed.gross)
    assert (borrowed.net < base.net).all()
