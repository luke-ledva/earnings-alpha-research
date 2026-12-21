# Earnings Alpha Research: Design (written before any results)

## Status

**Blocked on SEC EDGAR access.** Requests to `data.sec.gov` and `www.sec.gov` returned HTTP 403 from this machine
on 2026-12-20. The request that was about to diagnose the block (inspecting the 403 response body and trying other
request headers) was stopped by the sandbox's access policy, and I did not try alternatives to get around it. No
fundamental data has been downloaded and no results exist yet. Stock price data is reachable (Yahoo chart API), so
prices are not the blocker.

## Research question

Do changes in company fundamentals, as disclosed in SEC filings, predict subsequent stock returns over 5, 21 and 63
trading days, after accounting for the date each filing became public, transaction costs, and common risk factors?

## Primary hypotheses (fixed before data is examined)

- **H1 Revenue growth:** year-over-year quarterly revenue growth predicts next-period returns, positive sign.
- **H2 Growth acceleration:** the change in year-over-year growth versus the prior quarter predicts returns, positive sign.
- **H3 Operating margin change:** the year-over-year change in operating margin predicts returns, positive sign.
- **H4 Earnings quality:** operating cash flow divided by net income (cash conversion), or low accruals, predicts returns, positive sign.
- **H5 Financial strength:** lower leverage and higher liquidity predict returns, positive sign.
- **H6 Fundamental surprise:** actual revenue minus a simple model forecast, using only prior data, predicts returns, positive sign.

Only H1–H6 are primary. Any other comparison is exploratory and will be labelled as such.

## Data

| Input | Source | Notes |
|---|---|---|
| Filings and XBRL facts | SEC EDGAR `companyfacts` API | Needs an identifying User-Agent and rate limiting (≤10 requests/s). |
| Filing dates and accession numbers | SEC submissions | Used as the public-availability date. |
| Daily prices | Yahoo Finance chart API | Split- and dividend-adjusted close. Unofficial, not point-in-time. |
| Market and factors | Kenneth French library | Already used in the momentum project. |

## Point-in-time rules

- A fact is usable only from its **filing date** (the SEC `filed` date), plus a **one-trading-day delay**.
- Only original filings are used. Amended (10-K/A, 10-Q/A) values are excluded unless the original is unavailable, and
  then the case is logged.
- Quarterly cash flows are reported year-to-date. Standalone quarters are derived by differencing, only within the same
  fiscal year and only when the prior quarter exists in the data.
- Annual (10-K) and quarterly (10-Q) facts are kept separate and never mixed in one ratio.

## Universe and bias

About 50–100 U.S. large-cap companies across sectors, chosen from today's listings. This creates **survivorship bias**
and is not a historically investable universe. Results are presented as an evidence check on the signals, not as
tradable returns.

## Evaluation design

- **Periods:** training 2012–2016, validation 2017–2019, holdout 2020–2025. The holdout is not opened until the signal
  definitions are frozen.
- **Outcomes:** forward returns over 5, 21 and 63 trading days, starting after the information date.
- **Metrics:** rank information coefficient (IC) with Newey–West t-statistics, quintile spreads, dollar-neutral
  long/short returns net of costs, turnover, maximum drawdown, Sharpe ratio, and bootstrap confidence intervals.
- **Overlap:** 21- and 63-day labels overlap, so inference uses HAC standard errors with lags ≥ horizon.
- **Benchmarks:** market excess return, 12-1 price momentum, and sector-neutral versions of each signal.

## What would change this plan

If SEC access is granted, the pipeline starts with the data layer. If it cannot be granted, a manually downloaded copy
of the SEC companyfacts files for the chosen universe can be placed in `data/raw/sec/` and the same pipeline would run
on it, with the manifest recording where the files came from.

---

## Amendments after results (post-hoc, documented in AUDIT.md)

The text above is the original pre-specified design and is unchanged. The following amendments were made after results were
generated, during the final audit. They are listed so readers can see every change from the design.

1. **Universe.** The design said "about 50–100 U.S. large-cap companies, chosen from today's listings." The implemented
   sample is 99 companies selected by pre-2020 rules (`scripts/select_universe.py`): current ticker, one ticker per CIK,
   non-financial by tag screen, three annual filings in 2017–2019, assets ≥ $1B, drawn by size quintile (seed 2020).
2. **Post-draw exclusion.** SNEX was excluded after the draw for a verified ticker-history break (IACC → INTL → SNEX).
   This is a data-quality exclusion, not a selection on outcomes. It is logged.
3. **p-values.** Newey–West p-values use the Student-t with n−1 degrees of freedom, not the normal distribution. This
   is more conservative for about 30–41 monthly observations.
4. **Model C (ridge regression)** was not implemented. Model B (Fama–MacBeth) is the multivariate model.
5. **Sector-neutral signals** were not built. SIC codes are not in the local files.
6. **Transaction costs** are three scenarios (10 bp; 25 bp + 50 bp/yr borrow; 50 bp + 100 bp/yr borrow), not a
   spread-based model.
7. **Maximum drawdown and Sharpe** are reported for the long/short portfolio and each cost scenario.
8. **Multiple testing** is applied within families (listed in RESULTS.md section 0), not across the whole study.
9. **Robustness checks added:** winsorised returns and exclusion of VISN (name and ticker changed in January 2026).

Nothing in the design's hypotheses, signal definitions, point-in-time rules or periods was changed.
