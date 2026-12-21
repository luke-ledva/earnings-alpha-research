"""Load SEC XBRL 'companyfacts' JSON files into a tidy table of facts.

Point-in-time rules applied here:
* only original 10-K and 10-Q filings are kept (amendments, 8-K releases and
  other forms are excluded; see DESIGN.md);
* each fact carries its SEC ``filed`` date, which is the date it became public;
* for each (concept, period), only the FIRST filed value is kept, so later
  restatements never overwrite what was known at the time.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)
ORIGINAL_FORMS = ("10-K", "10-Q")

# Concepts in priority order: the first one that exists for a period is used.
CONCEPTS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"],
    "operating_income": ["OperatingIncomeLoss"],
    "net_income": ["NetIncomeLoss"],
    "ocf": ["NetCashProvidedByUsedInOperatingActivities"],
    "assets": ["Assets"],
    "liabilities": ["Liabilities"],
    "long_term_debt": ["LongTermDebtNoncurrent", "LongTermDebt"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
}
FLOW_KEYS = ("revenue", "operating_income", "net_income", "ocf")
INSTANT_KEYS = ("assets", "liabilities", "long_term_debt", "cash")


def parse_companyfacts(path: Path) -> pd.DataFrame:
    """Return one row per reported fact (original filings only)."""
    payload = json.loads(Path(path).read_text())
    cik = int(payload["cik"])
    rows = []
    for taxonomy in ("us-gaap", "dei"):
        for concept, body in payload.get("facts", {}).get(taxonomy, {}).items():
            for unit, items in body.get("units", {}).items():
                for it in items:
                    if it.get("form") not in ORIGINAL_FORMS:
                        continue
                    rows.append({"cik": cik, "taxonomy": taxonomy, "concept": concept, "unit": unit,
                                 "start": it.get("start"), "end": it.get("end"), "val": it.get("val"),
                                 "form": it.get("form"), "fy": it.get("fy"), "fp": it.get("fp"),
                                 "filed": it.get("filed"), "accn": it.get("accn")})
    df = pd.DataFrame(rows)
    if df.empty:
        raise ValueError(f"no original-filing facts in {path}")
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c])
    df["val"] = pd.to_numeric(df["val"], errors="coerce")
    df["entity"] = payload.get("entityName")
    return df


def first_reported(df: pd.DataFrame) -> pd.DataFrame:
    """Keep the earliest-filed value for each (concept, start, end)."""
    key = ["cik", "concept", "start", "end"]
    df = df.sort_values("filed", kind="stable")
    return df.drop_duplicates(subset=key, keep="first").reset_index(drop=True)


def load_directory(raw_dir: Path) -> pd.DataFrame:
    files = sorted(Path(raw_dir).glob("CIK*.json"))
    if not files:
        raise FileNotFoundError(f"no CIK*.json files in {raw_dir}")
    frames = []
    for f in files:
        log.info("loading %s", f.name)
        frames.append(parse_companyfacts(f))
    return first_reported(pd.concat(frames, ignore_index=True))
