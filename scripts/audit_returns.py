"""Audit one-day price moves larger than THRESHOLD against SEC share counts.

For each large move, look for a change in dei:EntityCommonStockSharesOutstanding within +/- 45 days.
A stock split (or reverse split) that Yahoo did not adjust shows as a jump in shares outstanding of about
the same ratio as the price jump. Output is row-level and derived from prices, so it is kept out of git
(data/derived/audit_*.csv is gitignored); only aggregate counts are published.
"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
THRESHOLD = 0.40
u = pd.read_csv(ROOT / "data" / "derived" / "universe.csv")
u = u[u.in_sample]

def shares_series(cik):
    f = ROOT / "data" / "raw" / "sec" / "universe" / f"CIK{int(cik):010d}.json"
    j = json.load(open(f))
    ent = j.get("facts", {}).get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    s = pd.DataFrame(ent)
    if s.empty:
        return pd.Series([], index=pd.DatetimeIndex([]), dtype=float)
    s["end"] = pd.to_datetime(s["end"])
    s = s.sort_values("end").drop_duplicates("end", keep="last")
    return s.set_index("end")["val"].astype(float)

rows = []
for _, r in u.iterrows():
    p = ROOT / "data" / "raw" / "prices" / f"{r.ticker}.csv"
    px = pd.read_csv(p, parse_dates=["date"]).set_index("date")["adjclose"]
    ret = px.pct_change().dropna()
    big = ret[ret.abs() > THRESHOLD]
    if big.empty:
        continue
    sh = shares_series(r.cik)
    for d, v in big.items():
        ratio_px = 1 + v  # price after / price before
        near = sh[(sh.index >= d - pd.Timedelta(days=45)) & (sh.index <= d + pd.Timedelta(days=45))]
        sh_ratio = np.nan
        if len(near) >= 2:
            sh_ratio = float(near.iloc[-1] / near.iloc[0])
        rows.append({"ticker": r.ticker, "cik": int(r.cik), "date": d.date(), "daily_ret": round(v, 4),
                     "price_ratio": round(ratio_px, 4), "shares_ratio_within_45d": round(sh_ratio, 4) if sh_ratio == sh_ratio else np.nan,
                     "shares_observations_nearby": len(near), "pct_split_signature": None})

df = pd.DataFrame(rows)
# Split signature: the price ratio is roughly the inverse of the shares ratio (a 2:1 split: price x0.5, shares x2).
sig = (df.shares_ratio_within_45d.notna()) & ((df.price_ratio * df.shares_ratio_within_45d - 1).abs() < 0.15)
df["split_signature"] = sig
out = ROOT / "data" / "derived" / "audit_large_moves.csv"
df.to_csv(out, index=False)
print("large moves:", len(df), "| with a matching shares-outstanding change:", int(sig.sum()),
      "| with no shares data nearby:", int(df.shares_ratio_within_45d.isna().sum()))
print("saved", out)
