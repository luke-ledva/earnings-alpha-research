"""Cross-sectional tests on monthly entry cross-sections.

A month's cross-section keeps ONE row per company (the most recent quarter that became public
that month). Quarters that become public together for the same company are not independent,
so keeping them all would overcount names.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as sps

from earnings_alpha.statistics.inference import newey_west

MIN_NAMES = 15          # minimum names in a month for a cross-sectional statistic
COST_BPS = 10.0         # assumed one-way trading cost per unit of traded notional (sensitivity only)


def monthly_cross_section(ds: pd.DataFrame) -> pd.DataFrame:
    d = ds.dropna(subset=["entry_date"]).copy()
    d["month"] = d.entry_date.dt.to_period("M")
    d = d.sort_values("quarter_end").drop_duplicates(["cik", "month"], keep="last")
    return d


def monthly_ic(cs: pd.DataFrame, sig: str, ret: str, residual_on: str | None = None) -> pd.Series:
    """Spearman rank IC by month. If residual_on is given, the signal is first purged of that
    variable cross-sectionally (e.g., 12-1 momentum), so the IC is the signal's own information."""
    out = {}
    for m, g in cs.groupby("month"):
        g = g.dropna(subset=[sig, ret] + ([residual_on] if residual_on else []))
        if len(g) < MIN_NAMES or g[sig].nunique() < 2:
            continue
        x = g[sig].values
        if residual_on:
            z = g[residual_on].values
            A = np.column_stack([np.ones(len(z)), z])
            beta, *_ = np.linalg.lstsq(A, x, rcond=None)
            x = x - A @ beta
        out[m] = sps.spearmanr(x, g[ret].values).correlation
    return pd.Series(out, dtype=float)


def quintile_spread(cs: pd.DataFrame, sig: str, ret: str, sign: int) -> tuple[pd.Series, pd.DataFrame]:
    """Monthly return of the top-minus-bottom quintile, signed so that a positive value means
    the signal's expected direction worked. Also returns mean return by quintile."""
    spreads, means = {}, []
    for m, g in cs.groupby("month"):
        g = g.dropna(subset=[sig, ret])
        if len(g) < MIN_NAMES:
            continue
        q = pd.qcut(g[sig].rank(method="first"), 5, labels=False) + 1
        mm = g.groupby(q)[ret].mean()
        if len(mm) < 5:
            continue
        means.append(mm.rename(m))
        spreads[m] = sign * (mm.loc[5] - mm.loc[1])
    qtab = pd.DataFrame(means).mean().rename("mean_return") if means else pd.Series(dtype=float)
    return pd.Series(spreads, dtype=float), qtab


COST_SCENARIOS = {  # name: (one-way trading cost in bp, annual short borrow fee)
    "base_10bp": (10.0, 0.0),
    "conservative_25bp_50bp_borrow": (25.0, 0.005),
    "stress_50bp_100bp_borrow": (50.0, 0.010),
}


def long_short_net(cs: pd.DataFrame, sig: str, ret: str, sign: int, cost_bps: float = COST_BPS,
                   borrow_annual: float = 0.0, horizon_days: int = 21) -> pd.DataFrame:
    """Monthly dollar-neutral top-vs-bottom quintile portfolio, gross and net of an assumed cost.

    Turnover is the share of long and short names replaced versus the previous month. Cost is
    2 legs x 2 trades (enter and exit) x cost_bps x turnover, per unit of gross exposure. This is a
    sensitivity estimate, not an execution model.
    """
    rows, prev = [], None
    for m, g in cs.groupby("month"):
        g = g.dropna(subset=[sig, ret])
        if len(g) < MIN_NAMES:
            continue
        q = pd.qcut(g[sig].rank(method="first"), 5, labels=False) + 1
        long_names = set(g.loc[q == 5, "cik"]) if sign > 0 else set(g.loc[q == 1, "cik"])
        short_names = set(g.loc[q == 1, "cik"]) if sign > 0 else set(g.loc[q == 5, "cik"])
        gross = g.loc[g.cik.isin(long_names), ret].mean() - g.loc[g.cik.isin(short_names), ret].mean()
        if prev is None:
            turn = np.nan
        else:
            pl, ps = prev
            turn_l = 1 - len(pl & long_names) / max(len(long_names), 1)
            turn_s = 1 - len(ps & short_names) / max(len(short_names), 1)
            turn = (turn_l + turn_s) / 2
        cost = 0.0 if np.isnan(turn) else 2 * 2 * (cost_bps / 1e4) * turn
        # Short-leg borrow fee over the holding period, on one unit of short exposure (a dollar-neutral book).
        cost += borrow_annual * horizon_days / 252
        # The leg choice already encodes the expected direction, so gross is long minus short, unsigned.
        rows.append({"month": m, "gross": gross, "turnover": turn, "cost": cost,
                     "net": gross - cost, "names": len(g)})
        prev = (long_names, short_names)
    return pd.DataFrame(rows).set_index("month") if rows else pd.DataFrame()


def fama_macbeth(cs: pd.DataFrame, sigs: list[str], ret: str, controls: list[str] | None = None) -> pd.DataFrame:
    """Monthly cross-sectional OLS of returns on signals (z-scored within month, winsorised
    at 1/99 percent). Returns the time series of slopes, one column per variable."""
    cols = sigs + (controls or [])
    series = {}
    for m, g in cs.groupby("month"):
        g = g.dropna(subset=cols + [ret])
        if len(g) < MIN_NAMES:
            continue
        X = g[cols].copy()
        for c in cols:
            lo, hi = X[c].quantile([0.01, 0.99])
            X[c] = X[c].clip(lo, hi)
            sd = X[c].std(ddof=0)
            X[c] = (X[c] - X[c].mean()) / sd if sd > 0 else 0.0
        y = g[ret].clip(*g[ret].quantile([0.01, 0.99])).values
        A = np.column_stack([np.ones(len(g)), X.values])
        beta, *_ = np.linalg.lstsq(A, y, rcond=None)
        series[m] = pd.Series(beta[1:], index=cols)
    return pd.DataFrame(series).T if series else pd.DataFrame(columns=cols)


def nw_lags(horizon_days: int) -> int:
    """Months of overlap for a horizon: a 63-day return spans about 3 monthly entries."""
    return max(1, int(np.ceil(horizon_days / 21)))


def winsorize_by_month(cs: pd.DataFrame, col: str, p: float = 0.01) -> pd.DataFrame:
    """Clip ``col`` at the p and 1-p quantiles within each monthly cross-section (robustness check)."""
    out = cs.copy()
    out[col] = out.groupby("month")[col].transform(lambda x: x.clip(*x.quantile([p, 1 - p]).values))
    return out
