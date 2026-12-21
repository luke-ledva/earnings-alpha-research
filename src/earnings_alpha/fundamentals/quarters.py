"""Standalone quarterly values, built only from periods the filings support.

Flow items (revenue, operating income, net income, operating cash flow) are
reported year-to-date (YTD) in 10-Qs and as full fiscal years in 10-Ks. A
standalone quarter is the difference between consecutive YTD values with the
same start date:  Q1 = 3M,  Q2 = 6M - 3M,  Q3 = 9M - 6M,  Q4 = FY - 9M.

Availability: a derived quarter is public only once BOTH underlying filings
have been filed, i.e. ``max(filed)`` of the inputs. A quarter whose inputs are
missing is returned as NaN and counted in the diagnostics, never imputed.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.sec import CONCEPTS, FLOW_KEYS, INSTANT_KEYS

# Duration windows (days) for YTD buckets.
BUCKETS = {3: (80, 100), 6: (170, 200), 9: (260, 290), 12: (350, 380)}


def _bucket(days: float):
    for months, (lo, hi) in BUCKETS.items():
        if lo <= days <= hi:
            return months
    return None


def _pick_concept(facts: pd.DataFrame, cik: int, names) -> pd.DataFrame:
    """Use the highest-priority concept that exists for this company."""
    for name in names:
        sub = facts[(facts.cik == cik) & (facts.concept == name)]
        if len(sub):
            return sub
    return facts.iloc[0:0]


def flow_quarters(facts: pd.DataFrame, cik: int, key: str) -> pd.DataFrame:
    """Standalone quarters for one flow item, coalesced across XBRL tags.

    Companies change tags over time (e.g. Revenues -> RevenueFromContract...).
    For each quarter end, the highest-priority tag that yields a value is used.
    """
    parts = []
    for name in CONCEPTS[key]:
        q = _flow_quarters_one(facts, cik, name)
        if len(q):
            q["priority"] = CONCEPTS[key].index(name)
            parts.append(q)
    if not parts:
        return pd.DataFrame(columns=["end", "value", "available", "source"])
    q = pd.concat(parts, ignore_index=True).sort_values(["end", "priority"])
    return q.drop_duplicates("end", keep="first")[["end", "value", "available", "source"]].reset_index(drop=True)


def _flow_quarters_one(facts: pd.DataFrame, cik: int, name: str) -> pd.DataFrame:
    sub = facts[(facts.cik == cik) & (facts.concept == name)].copy()
    sub = sub[sub.start.notna() & sub.end.notna()]
    sub["days"] = (sub.end - sub.start).dt.days
    sub["months"] = sub.days.map(_bucket)
    sub = sub[sub.months.notna()]
    out = []
    for start, grp in sub.groupby("start"):
        ytd = {int(r.months): (r.end, r.val, r.filed) for r in grp.itertuples()}
        # One value per bucket: the earliest-filed (grp is already first-reported).
        ends = sorted({v[0] for v in ytd.values()})
        for end in ends:
            cand = {m: v for m, v in ytd.items() if v[0] == end}
            if not cand:
                continue
            m_now = max(cand)  # longest duration ending at 'end'
            _, v_now, f_now = cand[m_now]
            if m_now == 3:
                out.append((end, v_now, f_now, "reported_3m"))
                continue
            prev_months = [m for m in ytd if m < m_now]
            if not prev_months:
                continue
            # Previous YTD ends before 'end' and has the same start.
            prev_m = max(prev_months)
            prev_end, prev_val, prev_filed = ytd[prev_m]
            if prev_end >= end or prev_val is None or pd.isna(prev_val) or pd.isna(v_now):
                continue
            out.append((end, v_now - prev_val, max(f_now, prev_filed), f"ytd_diff_{m_now}m_minus_{prev_m}m"))
    q = pd.DataFrame(out, columns=["end", "value", "available", "source"])
    if q.empty:
        return q
    return q.sort_values("available").drop_duplicates("end", keep="first").sort_values("end").reset_index(drop=True)


def instant_values(facts: pd.DataFrame, cik: int, key: str) -> pd.DataFrame:
    """Balance-sheet values at period end, coalesced across tags by priority.
    Columns: end, value, available."""
    parts = []
    for prio, name in enumerate(CONCEPTS[key]):
        sub = facts[(facts.cik == cik) & (facts.concept == name) & facts.start.isna() & facts.end.notna()]
        if len(sub):
            part = sub[["end", "val", "filed"]].rename(columns={"val": "value", "filed": "available"})
            part = part.sort_values("available").drop_duplicates("end", keep="first")
            part["priority"] = prio
            parts.append(part)
    if not parts:
        return pd.DataFrame(columns=["end", "value", "available"])
    out = pd.concat(parts, ignore_index=True).sort_values(["end", "priority"])
    return out.drop_duplicates("end", keep="first")[["end", "value", "available"]].sort_values("end").reset_index(drop=True)


def company_quarters(facts: pd.DataFrame, cik: int) -> pd.DataFrame:
    """Wide table: one row per fiscal quarter end, with values and availability dates.

    Balance-sheet items are matched to the quarter end; flow items to their
    standalone quarter. Missing inputs stay NaN.
    """
    frames = {}
    for key in FLOW_KEYS:
        q = flow_quarters(facts, cik, key)
        frames[key] = q.set_index("end")[["value", "available"]].rename(
            columns={"value": key, "available": f"{key}_available"})
    for key in INSTANT_KEYS:
        iv = instant_values(facts, cik, key)
        if iv.empty:
            frames[key] = pd.DataFrame(columns=[key, f"{key}_available"]).set_index(pd.DatetimeIndex([], name="end"))
            continue
        frames[key] = iv.set_index("end")[["value", "available"]].rename(
            columns={"value": key, "available": f"{key}_available"})
    table = pd.concat(frames.values(), axis=1).sort_index()
    table.index.name = "end"
    table["cik"] = cik
    return table
