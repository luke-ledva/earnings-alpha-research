# Audit summary: Earnings Alpha Research Engine (99-company sample)

Scope: a final quality audit before any publication. The audit did not tune signals or models to improve results.
Every change below was made to correct a defect, to add a conservative scenario, or to disclose a limitation.

## Bottom line
No hypothesis passes the multiple-testing correction in its main family at q < 0.10. The accruals result (expected
sign, 63 days) was reported as significant earlier. After the audit it is borderline: q = 0.106 in the main quintile
family, q = 0.083 with winsorised returns, and not significant when VISN is excluded. It does not survive the
long/short cost scenarios, and it is not significant after controlling for momentum. Treat it as a lead.

## Issues found and what was done

| # | area | issue | action | effect on results |
|---|---|---|---|---|
| 1 | returns | SNEX price history before 2020 is not this company's. Web search: IACC (1994), INTL (2011), SNEX (July 2020). Its 1999–2002 "moves" (up to +127% in a day) are a ticker-history break. | Excluded SNEX from the sample, logged in `data/derived/exclusions.csv`. | Removed one company; sample now 99. |
| 2 | returns | VISN changed name (CommScope → Vistance Networks) and ticker in January 2026. Price continuity before 2026 is unverified. | Kept, flagged, and reported a sensitivity excluding VISN. | No hypothesis passes without VISN. |
| 3 | returns | JAZZ +210% on 10 June 2009 (Phase III data news) was checked by web search. The move is genuine. | Kept. | None. |
| 4 | returns | BNED's 1-for-100 reverse split (effective 11 June 2024) is not among the flagged moves, so Yahoo's adjustment appears to be applied. May 2024 spikes are unverified. | Kept; disclosed. | None confirmed. |
| 5 | returns | 117 one-day moves above 40%. SEC share counts (available for recent filings only) matched a split signature for none of the 6 moves where data existed. 111 moves have no share data nearby. | Automated check in `scripts/audit_returns.py`. Remaining moves are unverified. | Reported as a limitation. Winsorised check added. |
| 6 | statistics | Newey-West p-values used the normal distribution. With about 40 monthly observations this is too optimistic. | Changed to the Student-t with n−1 df. | accruals 63d quintile q went from 0.049 to 0.106. Documented in the reconciliation below. |
| 7 | portfolio | Short-leg borrow fees were not modelled. Only one cost level was reported. | Added borrow fees and three cost scenarios: 10 bp, 25 bp + 50 bp/yr, 50 bp + 100 bp/yr. | accruals net Sharpe falls from 0.99 to 0.75 to 0.36. |
| 8 | portfolio | Earlier code applied the long/short sign twice (fixed in the previous round; regression test added). | Tested. | None now. |
| 9 | data | `results/dataset.csv` (per-company forward returns derived from Yahoo prices) was tracked in git. The same is true for the three-company `results/case_studies.csv`, both in commits on the public `main` branch. | Untracked on the publication branch and gitignored. The public `main` history still contains them; see the decision below. | Blocks publication until resolved. |
| 10 | data | `data/derived/audit_large_moves.csv` contains per-day return values. | Gitignored. Only aggregate counts are published. | None. |
| 11 | docs | README and RESULTS.md stated "2 of 16 quintile tests pass" and "accruals q = 0.049". | Rewritten from the final run. | Corrected. |
| 12 | docs | Survivorship scope was described loosely. | Now quantified: 8,145 CIKs without a current ticker, of which about 160 look like non-traded issuers by name pattern (heuristic) and about 7,980 are delisted, acquired or unmatched. These cannot be split further with local files. | Disclosed. |

Issues 1 and 6 are the only ones that changed reported statistics. The rest are disclosures or scenarios.

## Reconciliation of the primary results (holdout 2020–2025)

| family | tests | q < 0.10 (final) | note |
|---|---|---|---|
| monthly rank IC | 24 | 0 | strongest: accruals 63d, mean IC −0.074, t-based p = 0.017, q = 0.41 |
| monthly rank IC after removing momentum | 24 | 0 | closest: margin change 21/63d, q = 0.148; accruals 63d, q = 0.29 |
| Fama–MacBeth, all signals | 24 | 0 | no coefficient is significant |
| quintile spreads | 16 | 0 | accruals 63d q = 0.106 (expected sign); revenue acceleration 63d q = 0.135 (wrong sign) |
| quintile spreads, winsorised | 16 | 1 | accruals 63d q = 0.083 (expected sign); revenue acceleration 63d q = 0.101 (wrong sign) |
| quintile spreads, excluding VISN | 16 | 0 | accruals 63d q = 0.206 |
| long/short cost scenarios | not corrected | — | descriptive; see portfolio section |

The earlier version of the report reported 2 of 16 quintile tests passing. The change comes from issue 1 (SNEX removed)
and issue 6 (t-based p-values). Both are documented here.

## Multiple-testing families
Benjamini–Hochberg is applied separately within each family above. Families are not pooled. This means each family
controls the false discovery rate within itself, not across the whole study. Across all families the number of
tests is about 120, so the chance of at least one spurious pass is higher than the family-level figures suggest.

## Serial dependence and overlapping returns
- Entries are monthly. Each company contributes at most one row per month (its most recent quarter that became public).
- Newey–West standard errors use lags of ceil(horizon / 21) months: 1 for 5 and 21 days, 3 for 63 days.
- p-values use the Student-t with n−1 degrees of freedom, because there are only about 30–41 monthly observations.
- Quarters filed together for the same company are not counted twice.

## Portfolio construction (audit)
- **Weights:** equal weight within each leg. Dollar-neutral: one dollar long and one dollar short per month.
- **Rebalancing:** monthly. Each month forms a new cohort from that month's entries, held for 21 trading days.
  Cohort returns are treated as monthly strategy returns. Overlapping holdings across cohorts are therefore not modelled
  as separate positions. This is an approximation.
- **Entry dates:** each name enters at its own date (two trading days after its availability). Cohort returns use each
  name's own 21-day window.
- **Turnover:** share of long and short names replaced versus the previous cohort. Mean monthly turnover is 78% for accruals and 85% for revenue growth.
- **Costs:** 2 legs × 2 trades (entry and exit) × one-way cost × turnover. Three scenarios are reported (section 1g).
- **Financing:** short-leg borrow fee applied as an annual rate over 21 days. No rebate on short proceeds, no margin
  interest on long positions, no recall or availability constraints. These omissions probably make the results optimistic.
- **Maximum drawdown:** computed on the monthly net return series of each signal.

## Publication safety
- Raw Yahoo prices (`data/raw/prices/`) are gitignored. They are not published.
- Per-company forward returns (`results/dataset.csv`) are gitignored. They are not published.
- Per-day return audit (`data/derived/audit_large_moves.csv`) is gitignored. Only counts are published.
- Published aggregate results: monthly IC, quintile means and spreads, Fama–MacBeth coefficients, long/short summaries,
  and figures. These are aggregates, not per-company return series.
- SEC companyfacts and `company_tickers.json` are SEC public data, but the 18 GB folder is not published.
- **Resolved (publication):** the public `main` branch previously contained `results/dataset.csv` and `results/case_studies.csv`
  from the three-company study (forward returns for AAPL, MSFT and NVDA derived from Yahoo). Removing them in a new commit
  does not remove them from history. Removing them from history requires rewriting `main` and force-pushing, which is
  outside this audit. Details are in the final message.

## Reproducibility
- Tests: 27 pass with `-W error` (see `make test`).
- The pipeline regenerates all results from `data/raw/sec/universe/` (SEC files), `data/derived/universe.csv`, and
  prices fetched by `scripts/fetch_universe_prices.py`. Runtime about 40 seconds after the price data is present.
- Inputs that are not in the repo: the full SEC companyfacts folder (for `make universe`), `company_tickers.json`, and
  Yahoo price downloads. Yahoo's terms should be checked before anyone redistributes them.

## Remaining limitations
1. The sample is survivors-only. It is not representative of the historical U.S. equity universe. Delisting returns are missing.
2. Ticker history is not verified for 98 of 99 names. Name matching does not detect past ticker reuse.
3. About 80% of large one-day moves (above 40%) cannot be checked with local files.
4. The holdout (2020–2025) was examined earlier for three companies. It is not an untouched validation sample.
5. Holdout IC rests on 30–41 monthly observations. Power is low, so null results are weak evidence.
6. Financial companies are excluded by an incomplete tag screen. Sector and industry are not controlled.
7. Costs are scenarios, not an execution model. Turnover is high enough that real costs could be much larger.
8. Model C (ridge regression) was not implemented.
9. Filing date is used as the information date. Earnings announcement dates are usually earlier.

## Git history publication (final step)
- The three earlier commits on public `main` contained per-company return series (`results/dataset.csv`,
  `results/case_studies.csv`), a per-company case-study table in an earlier `reports/RESULTS.md`, and a per-company
  scatter figure (`reports/figures/fig1_signal_scatter.png`). These were derived from Yahoo prices.
- Because the same paths were later reused, removing these files commit by commit would have required editing the
  current report history. The audited tree was therefore published as **one root commit** instead. Earlier commits are
  not carried forward.
- A complete mirror backup of the old repository was kept locally before any rewrite.
- The published tree was checked for restricted files: no `data/raw/`, no per-company return series, no per-day audit output.
