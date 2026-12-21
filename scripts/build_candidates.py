"""Build a pre-holdout candidate table from the full SEC companyfacts folder.

Only information filed before HOLDOUT_START is used, so selection cannot see holdout outcomes.
Output: data/derived/candidates.csv (small, committed). The raw folder is read one file at a time.
"""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "raw" / "sec" / "companyfacts (1)"
TICKERS = ROOT / "data" / "raw" / "sec" / "company_tickers.json"
OUT = ROOT / "data" / "derived" / "candidates.csv"
CUTOFF = "2020-01-01"  # holdout starts 2020; nothing filed on or after this date is used
FINANCIAL_TAGS = ["Deposits", "InterestAndDividendIncomeOperating", "LoansAndLeasesReceivableNetReportedAmount",
                  "PremiumsEarnedNet", "InsuranceLossReserves"]
REIT_TAGS = ["RealEstateInvestmentPropertyNet"]

tick = pd.DataFrame(json.load(open(TICKERS)).values())
tick["cik"] = tick["cik_str"].astype(int)
rows = []
for f in sorted(SRC.glob("CIK*.json")):
    j = json.load(open(f))
    cik = int(j.get("cik") or f.stem[3:])
    usg = j.get("facts", {}).get("us-gaap", {})
    assets = [e for e in usg.get("Assets", {}).get("units", {}).get("USD", [])
              if e.get("form") in ("10-K", "10-Q") and e["filed"] < CUTOFF]
    tenk_recent = [e for e in usg.get("Revenues", {}).get("units", {}).get("USD", []) + 
                   usg.get("RevenueFromContractWithCustomerExcludingAssessedTax", {}).get("units", {}).get("USD", [])
                   if e.get("form") == "10-K" and "2017-01-01" <= e["filed"] < CUTOFF]
    if not assets:
        continue
    last = max(assets, key=lambda e: (e["end"], e["filed"]))
    fin = any(t in usg and any(e["filed"] < CUTOFF for e in usg[t].get("units", {}).get("USD", [])) for t in FINANCIAL_TAGS)
    rows.append({"cik": cik, "entity": j.get("entityName"), "assets_latest_pre2020": float(last["val"]),
                 "assets_end": last["end"], "assets_filed": last["filed"],
                 "n_10k_2017_2019": len(tenk_recent), "financial_tags": fin})
df = pd.DataFrame(rows)
df = df.merge(tick[["cik", "ticker", "title"]], on="cik", how="left")
df.to_csv(OUT, index=False)
print("candidates with pre-2020 assets:", len(df), "| with current ticker:", df.ticker.notna().sum(),
      "| financial-tag flag:", int(df.financial_tags.sum()))
