"""Select ~100 companies using only information filed before 2020 (holdout starts 2020).

Rules, applied in order (each exclusion is logged to data/derived/exclusions.csv):
  1. Must have a current ticker in company_tickers.json (CIKs without one are not traded today;
     see survivorship caveat in README).
  2. Exactly one ticker per CIK. Multi-ticker CIKs (share classes, preferreds, warrants) are ambiguous and excluded.
  3. Not flagged as financial (deposits, loans, premiums or insurance-reserve tags filed before 2020).
  4. At least 3 annual (10-K) filings with revenue in 2017-2019.
  5. Duplicate company titles across CIKs: keep the larger, flag the other.
  6. Latest pre-2020 total assets >= $1B (data quality floor).
Sample: 100 names, 20 per quintile of pre-2020 assets among the eligible set, drawn with seed 2020.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
c = pd.read_csv(DERIVED / "candidates.csv")
t = pd.DataFrame(json.load(open(ROOT / "data" / "raw" / "sec" / "company_tickers.json")).values())
per_cik = t.groupby("cik_str").size()
c["multi_ticker"] = c.cik.isin(per_cik[per_cik > 1].index)

log = []
def drop(mask, reason, remaining):
    for _, r in remaining[mask].iterrows():
        log.append({"cik": r.cik, "ticker": r.ticker, "entity": r.entity, "reason": reason})
    return remaining[~mask]

rem = c.copy()
rem = drop(rem.ticker.isna(), "no current ticker (not traded today; survivorship)", rem)
rem = drop(rem.multi_ticker, "multiple tickers for one CIK (ambiguous)", rem)
rem = drop(rem.financial_tags.astype(bool), "financial-company tags (accounting not comparable)", rem)
rem = drop(rem.n_10k_2017_2019 < 3, "fewer than 3 annual filings 2017-2019", rem)
dup = rem.title.duplicated(keep=False)
keep_dup = rem[dup].sort_values("assets_latest_pre2020", ascending=False).drop_duplicates("title")
rem = drop(dup & ~rem.index.isin(keep_dup.index), "duplicate title across CIKs (smaller CIK dropped)", rem)
rem = drop(rem.assets_latest_pre2020 < 1e9, "pre-2020 assets below $1B floor", rem)

rem = rem.copy()
rem["quintile"] = pd.qcut(rem.assets_latest_pre2020.rank(method="first"), 5, labels=False) + 1
rng = np.random.default_rng(2020)
picked = []
for q, g in rem.groupby("quintile"):
    picked.append(g.sample(n=min(20, len(g)), random_state=int(rng.integers(1 << 31))))
sample = pd.concat(picked).sort_values("assets_latest_pre2020", ascending=False)
sample["in_sample"] = True
# Post-draw exclusions for demonstrated mapping breaks (verified by web search, see AUDIT.md).
# SNEX: company traded as IACC, then INTL (2011), then SNEX (July 2020). Pre-2020 SNEX prices are not this company's.
MAPPING_BREAKS = {"SNEX": "ticker history break: IACC -> INTL (2011) -> SNEX (2020); pre-2020 prices not this company's"}
sample.loc[sample.ticker.isin(MAPPING_BREAKS), "in_sample"] = False
sample = sample[sample.in_sample]
out = rem.assign(in_sample=rem.index.isin(sample.index))  # sample rows after post-draw exclusions
out.to_csv(DERIVED / "universe.csv", index=False)
for t, why in MAPPING_BREAKS.items():
    for _, r in rem[rem.ticker == t].iterrows():
        log.append({"cik": r.cik, "ticker": t, "entity": r.entity, "reason": why})
pd.DataFrame(log).to_csv(DERIVED / "exclusions.csv", index=False)
print("eligible after rules:", len(rem), "| sample:", len(sample))
print(pd.DataFrame(log).reason.value_counts().to_string())
print(sample[["ticker", "title", "assets_latest_pre2020", "quintile"]].to_string(index=False))
