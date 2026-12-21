"""Interpretable fundamental signals, computed from quarterly tables.

Every signal for quarter-end ``q`` uses only quarters ending on or before ``q``
(and only values filed by the signal's availability date). ``available`` is the
latest filing date among the inputs used, which is the conservative date the
signal could have been known.

Signals (see DESIGN.md for the economic intuition):
  revenue_yoy     revenue_q / revenue_{q-4} - 1
  revenue_accel   revenue_yoy_q - revenue_yoy_{q-1}
  margin_chg      operating_margin_q - operating_margin_{q-4}     (margin = op income / revenue)
  cash_conv       TTM operating cash flow / TTM net income        (NaN when TTM net income <= 0)
  accruals        (TTM net income - TTM OCF) / assets             (lower is better)
  leverage        long-term debt / total assets                   (lower is better)
  cash_ratio      cash / total assets
  surprise        revenue_yoy_q - mean(revenue_yoy over the 4 prior quarters)   (internal model, not consensus)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SIGNALS = ["revenue_yoy", "revenue_accel", "margin_chg", "cash_conv", "accruals",
           "leverage", "cash_ratio", "surprise"]
HIGHER_IS_BETTER = {"revenue_yoy": 1, "revenue_accel": 1, "margin_chg": 1, "cash_conv": 1,
                    "accruals": -1, "leverage": -1, "cash_ratio": 1, "surprise": 1}


def _lag_by_date(s: pd.Series, index: pd.DatetimeIndex, low: int, high: int) -> pd.Series:
    """Value at the quarter end whose date is between ``low`` and ``high`` days before each index date."""
    out = pd.Series(np.nan, index=index)
    dates = s.dropna().index
    for d in index:
        lo, hi = d - pd.Timedelta(days=high), d - pd.Timedelta(days=low)
        cand = dates[(dates >= lo) & (dates <= hi)]
        if len(cand):
            out.loc[d] = s.loc[cand[-1]]
    return out


def compute_signals(table: pd.DataFrame) -> pd.DataFrame:
    """Signals for one company's quarterly table (index = quarter end)."""
    t = table.sort_index().copy()
    idx = t.index
    rev = t["revenue"]
    yoy_rev = _lag_by_date(rev, idx, 350, 380)
    rev_yoy = rev / yoy_rev - 1
    rev_yoy = rev_yoy.where(yoy_rev > 0)

    prev_yoy = _lag_by_date(rev_yoy, idx, 80, 100)
    accel = rev_yoy - prev_yoy

    margin = t["operating_income"] / rev
    margin_chg = margin - _lag_by_date(margin, idx, 350, 380)

    ni_ttm = t["net_income"].rolling(4, min_periods=4).sum()
    ocf_ttm = t["ocf"].rolling(4, min_periods=4).sum()
    cash_conv = (ocf_ttm / ni_ttm).where(ni_ttm > 0)
    assets = t["assets"]
    accruals = (ni_ttm - ocf_ttm) / assets
    leverage = t["long_term_debt"] / assets
    cash_ratio = t["cash"] / assets

    past = pd.concat([rev_yoy.shift(k) for k in range(1, 5)], axis=1).mean(axis=1, skipna=False)
    surprise = rev_yoy - past

    out = pd.DataFrame({"revenue_yoy": rev_yoy, "revenue_accel": accel, "margin_chg": margin_chg,
                        "cash_conv": cash_conv, "accruals": accruals, "leverage": leverage,
                        "cash_ratio": cash_ratio, "surprise": surprise}, index=idx)
    # Availability: latest filing among every input the signal can touch. surprise uses
    # rev_yoy back 4 quarters, each needing revenue 4 quarters earlier, so the window is 9 quarters.
    avail_cols = [c for c in t.columns if c.endswith("_available")]
    avail = t[avail_cols].apply(pd.to_datetime, errors="coerce").max(axis=1).tolist()
    out["available"] = pd.Series(
        [pd.NaT if all(pd.isna(x) for x in avail[max(0, i - 8): i + 1]) else
         max(x for x in avail[max(0, i - 8): i + 1] if not pd.isna(x))
         for i in range(len(avail))], index=idx)
    out["cik"] = t["cik"].iloc[0] if "cik" in t else np.nan
    return out


def as_of(table: pd.DataFrame, decision_date: pd.Timestamp) -> pd.DataFrame:
    """Rebuild the signal table using ONLY facts filed on or before ``decision_date``.

    This is the point-in-time view. Quarters whose inputs were not yet public are
    dropped (their values become NaN). Used by the look-ahead tests.
    """
    t = table.copy()
    avail_cols = [c for c in t.columns if c.endswith("_available")]
    for c in avail_cols:
        base = c[: -len("_available")]
        late = t[c] > decision_date
        t.loc[late, base] = np.nan
        t.loc[late, c] = pd.NaT
    return compute_signals(t)
