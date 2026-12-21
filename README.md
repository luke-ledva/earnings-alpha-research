# Earnings Alpha Research Engine

**Key conclusions, stated plainly**
- **No fundamental signal demonstrated robust predictive power.** No signal passes the multiple-testing correction in its
  main test family on the 2020–2025 holdout. Accruals at 63 days points the expected way and is borderline (q = 0.106). It
  is not significant after controlling for momentum and does not survive the long/short cost scenarios. Revenue
  acceleration at 63 days points the wrong way (q = 0.135).
- **Survivorship bias remains.** The sample includes only companies with a ticker today. It is **not representative of the
  historical U.S. equity universe**. Delisted and acquired companies, and their returns, are absent (section 10).
- **Historical price validation is incomplete.** One ticker-history break was verified and excluded (SNEX). Most one-day
  price moves above 40% cannot be checked with local files. Genuine events are kept, and the winsorised and
  excluding-VISN checks are reported.

Read first: [`AUDIT.md`](AUDIT.md) (every issue found and changed), [`reports/RESULTS.md`](reports/RESULTS.md) (all tables),
[`DESIGN.md`](DESIGN.md) (pre-specified design, with amendments), [`INTERVIEW_GUIDE.md`](INTERVIEW_GUIDE.md).

## 1. Research question
Do fundamental signals from 10-K and 10-Q filings (growth, margins, cash conversion, accruals, leverage, liquidity and
earnings surprise) predict stock returns over 5, 21 and 63 trading days, once the information is public?

## 2. Hypotheses
Set in [`DESIGN.md`](DESIGN.md) before the holdout was examined. Each signal has an expected sign.

## 3. Universe (99 companies)
Selected with rules that use only information filed before 2020. Every exclusion is logged in
[`data/derived/exclusions.csv`](data/derived/exclusions.csv).

1. Must have a current ticker in `company_tickers.json` (**this makes the sample survivors-only**; see section 10).
2. Exactly one ticker per CIK. Multi-ticker CIKs (share classes, preferreds) are ambiguous and excluded.
3. Not a financial company by a tag screen (deposits, loans, premiums, insurance reserves before 2020). The screen is incomplete.
4. At least 3 annual filings with revenue in 2017–2019.
5. Duplicate company titles across CIKs: keep the larger CIK.
6. Latest pre-2020 total assets of at least $1B.

About 953 companies remain. 100 were drawn at random, 20 from each quintile of pre-2020 assets (seed 2020). One was
then excluded for a verified ticker-history break (SNEX, see AUDIT.md). The sample is 99 names.

Ticker names were checked against Yahoo's current names. All names match at similarity ≥ 0.63 (abbreviation style).
That does not detect historical ticker reuse.

## 4. Data
- **Fundamentals:** SEC EDGAR `companyfacts` JSON (21,063 files, downloaded manually). Only original 10-K and 10-Q forms.
  Amendments are excluded. The 99 needed files are copied to `data/raw/sec/universe/` (gitignored). The full 18 GB folder is never loaded.
- **Tickers:** SEC `company_tickers.json` (a current snapshot, not historical).
- **Prices:** Yahoo Finance adjusted closes (unofficial API). Market benchmark: SPY. **Not published** (see section 9).
- **Momentum control:** 12-1 price momentum from the same prices.

## 5. Point-in-time rules
- A value is used only from the filing date that first disclosed it.
- A quarter's signal is available only after every input it uses has been filed. The surprise signal reaches back
  8 quarters, so the availability window is 9 quarters.
- Entry is at the close two trading days after availability.
- Restatements are not used before their own filing date. Tests check this.

## 6. Signals (unchanged from the design)
| signal | definition | expected sign |
|---|---|---|
| `revenue_yoy` | revenue growth vs same quarter last year | + |
| `revenue_accel` | change in year-over-year growth | + |
| `margin_chg` | change in operating margin vs last year | + |
| `cash_conv` | trailing operating cash flow / net income (only if net income > 0) | + |
| `accruals` | (net income − operating cash flow) / assets | − |
| `leverage` | long-term debt / assets | − |
| `cash_ratio` | cash / assets | + |
| `surprise` | revenue growth minus the average of the prior four quarters' growth | + |

## 7. Methods
- **Cross-sections:** one row per company per entry month (its most recent quarter that became public that month).
- **Monthly rank IC:** Spearman correlation of each signal with the 5/21/63-day market-adjusted return, each month (≥ 15 names).
  The average IC is tested with Newey–West errors (lags = horizon in months) and the Student-t (n−1 df).
- **Momentum control:** the same IC after removing 12-1 momentum from each signal cross-sectionally.
- **Model B:** Fama–MacBeth monthly regressions of returns on all eight signals (z-scored within month, returns winsorised 1/99%).
- **Quintile spreads:** top minus bottom quintile each month, signed to the expected direction. Robustness: winsorised within month; excluding VISN.
- **Long/short:** monthly dollar-neutral top-vs-bottom quintile, 21-day holding, with three cost scenarios (section 8).
- **Multiple testing:** Benjamini–Hochberg **within each family** (IC; momentum-controlled IC; Fama–MacBeth; quintile spreads; winsorised quintile spreads; quintile spreads excluding VISN). Families are not pooled.
- **Holdout:** 2020–2025 is the only confirmatory sample. Train (2012–2016) and validation (2017–2019) are descriptive only.

## 8. Results (holdout 2020–2025, 99 companies, 30–41 months with enough names)

| family | tests | q < 0.10 | the closest results |
|---|---|---|---|
| monthly rank IC | 24 | 0 | accruals 63d: mean IC −0.074, p = 0.017, q = 0.41 |
| IC after removing momentum | 24 | 0 | margin change 21/63d (expected +): q = 0.148; accruals 63d: q = 0.29 |
| Fama–MacBeth, all signals | 24 | 0 | none close |
| quintile spreads | 16 | 0 | accruals 63d (expected +): q = 0.106; revenue acceleration 63d (wrong sign): q = 0.135 |
| quintile spreads, winsorised | 16 | 1 | accruals 63d q = 0.083 (expected); revenue acceleration 63d q = 0.101 (wrong sign) |
| quintile spreads excluding VISN | 16 | 0 | accruals 63d q = 0.206 |

**Long/short, 21-day holding, three cost scenarios (mean monthly net return, net Sharpe, max drawdown):**

| scenario | accruals (expected +) | revenue growth (expected +) |
|---|---|---|
| 10 bp one-way, no borrow fee | +2.1%, Sharpe 0.99, −15% | −2.2%, Sharpe −1.31, −61% |
| 25 bp one-way, 50 bp/yr borrow | +1.6%, Sharpe 0.75, −17% | −2.8%, Sharpe −1.62, −69% |
| 50 bp one-way, 100 bp/yr borrow | +0.8%, Sharpe 0.36, −24% | −3.7%, Sharpe −2.12, −79% |

Mean monthly turnover is 78% (accruals) and 85% (revenue growth). Real costs could be larger. Financing and recall
constraints are not modelled, so these figures are optimistic. Sign conventions: the table shows the expected direction.

## 9. Publication and data rules
- **Not published:** raw Yahoo prices, per-company forward-return series (`results/dataset.csv`), and the per-day
  large-move audit (`data/derived/audit_large_moves.csv`). These are gitignored.
- **Published:** code, aggregate statistics, figures, `AUDIT.md`, and reproduction instructions.
- Yahoo's terms should be checked before anyone redistributes prices.

## 10. Survivorship bias (read before interpreting anything)
- **The sample has only companies that have a ticker today.** 8,145 of the 12,206 CIKs with pre-2020 assets have no current
  ticker. About 160 of them look like non-traded issuers or trusts by name (heuristic). The other roughly 7,980 are
  delisted, acquired, bankrupt or unmatched filers. Local files cannot separate those last groups.
- Their returns are absent, including any losses from delisting. Results are **not representative of the historical
  U.S. equity universe**, and probably overstate typical outcomes for the universe as a whole.
- Ticker mapping is a snapshot: a price history may belong to a predecessor entity if a ticker was reused. One such
  break was verified and excluded (SNEX). One name, VISN, changed name and ticker in January 2026; results are also
  shown without it.

## 11. Other limitations
- **Holdout was not untouched.** The earlier three-company study examined 2020–2025. Signal definitions were not changed in response, but the holdout is not pristine.
- **Large one-day moves are only partly verified.** Genuine events are kept (for example JAZZ, 10 June 2009, +210%). Most other moves above 40% cannot be checked with local files.
- **Winsorised and rank-based checks are included** because means are dominated by extreme moves (for example GameStop, early 2021).
- **Small holdout.** 30–41 monthly observations give low power. A null result is weak evidence of no effect.
- **Filing date is not the information date.** Earnings are usually announced before the 10-Q is filed.
- **Missing data is substantial** for cash conversion (43%), leverage (39%) and accruals (30%). See `results/missing_data.csv`.
- **No industry or sector neutralisation.** SIC codes are not in the local files.
- **Not an investment recommendation.** No capacity, borrowing constraints, or execution are modelled.

## 12. Reproduce
Requires Python 3.10 or 3.12.

```bash
make setup     # create .venv and install pinned dependencies
make test      # run the test suite
make universe  # rebuild candidates, sample, and prices (needs the inputs in section 13)
make results   # rebuild results/ and reports/ from the sampled data
```

## 13. Inputs you need to reproduce
- The SEC companyfacts folder (21,063 files, about 18 GB), placed in `data/raw/sec/companyfacts (1)/`. Public SEC data.
- `company_tickers.json` from the SEC, placed in `data/raw/sec/`. Public SEC data; a current snapshot.
- Yahoo Finance prices, downloaded by `scripts/fetch_universe_prices.py` into `data/raw/prices/`. These are not included in the repo.
  Check Yahoo's terms before redistributing.
