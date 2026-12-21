"""Forward returns after the information date, and signal evaluation.

Timing: a quarter's information is public at its latest filing date ``A``. The
position is entered at the close of the second trading day after ``A`` (one
trading day of conservative delay, plus the close on which it is observed).
Forward returns for horizon h are measured from that entry close. Market-
adjusted returns subtract SPY's total return over the same window.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as sps

HORIZONS = (5, 21, 63)
DELAY_TRADING_DAYS = 1


def entry_index(calendar: pd.DatetimeIndex, available: pd.Timestamp) -> int | None:
    if pd.isna(available):
        return None
    i = calendar.searchsorted(available, side="right")  # first trading day strictly after filing
    e = i + DELAY_TRADING_DAYS
    return e if e < len(calendar) else None


def forward_returns(px: pd.Series, bench: pd.Series, entry: int, h: int):
    if entry is None or entry + h >= len(px):
        return np.nan, np.nan
    r = px.iloc[entry + h] / px.iloc[entry] - 1
    b = bench.iloc[entry + h] / bench.iloc[entry] - 1
    return r, r - b


def build_dataset(signal_tables: dict, prices: dict, bench: pd.Series) -> pd.DataFrame:
    """One row per (company, quarter) with signals, entry date and forward returns."""
    cal = bench.index
    rows = []
    for cik, sig in signal_tables.items():
        px = prices[cik].reindex(cal).ffill()
        bpx = bench.reindex(cal).ffill()
        for q, r in sig.iterrows():
            e = entry_index(cal, r["available"])
            rec = {"cik": cik, "quarter_end": q, "available": r["available"],
                   "entry_date": cal[e] if e is not None else pd.NaT}
            for c in ["revenue_yoy", "revenue_accel", "margin_chg", "cash_conv", "accruals",
                      "leverage", "cash_ratio", "surprise", "momentum_12_1"]:
                rec[c] = r.get(c, np.nan)
            for h in HORIZONS:
                raw, adj = forward_returns(px, bpx, e, h)
                rec[f"ret_{h}d"] = raw
                rec[f"mkt_adj_{h}d"] = adj
            rows.append(rec)
    return pd.DataFrame(rows)


def momentum_12_1(px: pd.Series, cal: pd.DatetimeIndex, entry: int) -> float:
    """Past 12-month return skipping the most recent month, known at the entry close."""
    if entry is None or entry - 252 < 0:
        return np.nan
    p = px.reindex(cal).ffill()
    return float(p.iloc[entry - 21] / p.iloc[entry - 252] - 1)


def block_bootstrap_spearman(x, y, blocks, n_boot=2000, seed=0):
    """Spearman correlation with a 95% CI from a bootstrap that resamples whole
    calendar quarters (the dependence unit), not individual rows."""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"x": x, "y": y, "b": blocks}).dropna()
    if len(df) < 4 or df.x.nunique() < 2:
        return np.nan, np.nan, np.nan, len(df)
    rho = sps.spearmanr(df.x, df.y).correlation
    groups = [g for _, g in df.groupby("b")]
    boots = []
    for _ in range(n_boot):
        pick = rng.integers(len(groups), size=len(groups))
        s = pd.concat([groups[i] for i in pick])
        if len(s) > 3 and s.x.nunique() > 1 and s.y.nunique() > 1:
            boots.append(sps.spearmanr(s.x, s.y).correlation)
    lo, hi = (np.percentile(boots, [2.5, 97.5]) if boots else (np.nan, np.nan))
    return float(rho), float(lo), float(hi), len(df)
