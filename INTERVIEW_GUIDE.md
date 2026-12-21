# Interview Guide: Earnings Alpha Research Engine

## One-paragraph summary
I built a point-in-time pipeline that turns SEC quarterly filings into eight fundamental signals and tested them on 99
U.S. companies over a 2020–2025 holdout. The result is a documented negative: no signal passes the multiple-testing
correction in its main family. Accruals at 63 days points the expected way and is borderline (q = 0.106). It weakens
after controlling for momentum and does not survive realistic borrow costs. The most important caveat is that the
sample is survivors-only (it includes only companies with a ticker today), so it cannot represent the historical universe.

## Hypothesis
Information in 10-K and 10-Q filings is not fully priced when it becomes public. Signals such as revenue growth, cash
conversion and accruals should predict 5–63 day returns after the filing date.

## Accounting concepts
- **Quarters from year-to-date totals:** a 10-Q reports year-to-date totals. Q2 = 6-month minus 3-month total, and so on.
- **Trailing twelve months (TTM):** the sum of the last four quarters. It smooths seasonality.
- **Accruals:** (net income − operating cash flow) / assets. High accruals mean earnings are less backed by cash, and
  the accruals literature (Sloan, 1996) expects them to predict lower future returns.
- **Cash conversion:** trailing operating cash flow / net income. Undefined when net income is negative.

## Methodology
1. **Universe.** Pre-2020 rules: current ticker, one ticker per company, non-financial by a tag screen, three annual
   filings in 2017–2019, assets ≥ $1B. 100 names drawn at random by size quintile (seed 2020); one excluded for a
   verified ticker-history break, leaving 99.
2. **Point-in-time data.** Original 10-K and 10-Q forms only. Each value is used from its first filing date.
   A signal is available only after all its inputs are filed (9-quarter window).
3. **Entry and returns.** Enter two trading days after availability. Measure against SPY.
4. **Cross-sections.** One row per company per month, so quarters filed together are not counted as separate names.
5. **Tests.** Monthly rank IC with Newey–West errors and Student-t p-values. Fama–MacBeth regressions. Quintile spreads.
   Long/short with three cost scenarios. Benjamini–Hochberg within each family of tests.
6. **Holdout.** 2020–2025 is the only confirmatory sample. It was examined earlier for three companies, so it is not pristine.

## Findings (holdout)
- **Main families:** no signal reaches q < 0.10 in the monthly IC, Fama–MacBeth, or momentum-controlled families.
- **Quintile family:** accruals at 63 days, expected direction, q = 0.106. Winsorised: q = 0.083. Excluding VISN: q = 0.206.
- **Revenue acceleration at 63 days, wrong direction,** q = 0.135.
- **After momentum control,** accruals at 63 days has q = 0.29.
- **Long/short, accruals:** +2.1% a month net at 10 bp (Sharpe 0.99). At 25 bp plus 50 bp/yr borrow, Sharpe 0.75.
  At 50 bp plus 100 bp/yr borrow, Sharpe 0.36. Revenue growth loses money in the expected direction under every scenario.
- **Train and validation** showed revenue growth IC of 0.19 in validation (t = 4.2). It did not hold in the holdout,
  a warning about choosing signals on in-sample results.

## Criticisms I expect and my answers
1. **"Survivorship bias."** Yes, and it is the most serious problem. Only companies with a ticker today are included.
   About 8,100 companies with pre-2020 filings are missing, including delisted and acquired names. Survivors probably did
   better than the true universe, so the sample is not representative.
2. **"Ticker reuse can corrupt price history."** Possibly. The ticker file is a snapshot. Name checks against Yahoo
   pass for all 100 names, but that does not detect past ticker reuse.
3. **"Multiple testing."** I corrected within each family, which is the right unit. Two quintile results pass, and one
   of them points the wrong way. A pre-registered test family would make this cleaner.
4. **"Mean returns are driven by outliers."** Yes. GameStop's 2020–21 rally is a 63-day move of about +1,450%. Rank IC
   is robust to this. Winsorised quintile spreads are also reported. Accruals' result depends on the correction used.
5. **"Costs?"** Three scenarios are reported. Turnover is about 80% a month, so real costs could be larger. Financing
   and recall constraints are not modelled, so the figures are optimistic.
6. **"Why bootstrap or Newey-West by month?"** Quarters that become public together share news and returns.
   Treating them as independent overstates precision. Newey-West also handles overlapping 21- and 63-day returns.
7. **"The holdout is not pristine."** Correct. The earlier three-company results were seen. I did not change the
   signal definitions in response, but I cannot claim the holdout is untouched for these firms.
8. **"Why no industry neutrality?"** SIC codes are not in the local files, so industry cannot be verified or neutralised.
   That is a real gap, since accruals and growth effects are known to vary by industry.

## What I would do with institutional data
- CRSP and Compustat with delisted returns and point-in-time index membership.
- Historical ticker and CUSIP mapping, to remove the reuse risk.
- Earnings announcement dates (8-K Item 2.02), to replace filing dates.
- SIC or GICS classifications, to build sector-neutral signals and test whether they are industry bets.
- A pre-registered list of tests and a spread-based transaction-cost model.

## Ten interview questions
1. **What is your hypothesis?** Fundamentals in filings are not fully priced when they become public.
2. **What does point-in-time mean here?** Each input is used only from the date it was first published.
3. **Why use the first filing and not the latest value?** A later value may be a restatement the market did not see yet.
4. **Why exclude 10-K/A and 10-Q/A?** Amendments can change values after the original release date.
5. **How do you turn year-to-date numbers into quarters?** By differencing cumulative totals.
6. **How did you pick the sample without looking at the holdout?** Pre-2020 rules, then random draws within size quintiles.
   The rules use only pre-2020 data. The three-company study had looked at the holdout earlier, so the holdout is not pristine.
7. **What is the biggest threat to validity?** Survivorship bias: the sample has only companies that still exist.
8. **What did the holdout show?** No signal passes the main tests after correction. Accruals is borderline in its
   expected direction, and revenue acceleration is significant in the wrong direction.
9. **Why do you correct for multiple testing, and how?** Benjamini-Hochberg within each family of tests, so that
   false discoveries are controlled without being as strict as Bonferroni.
10. **What would you do next?** Get delisted returns and historical tickers, add industry classifications for
    sector-neutral tests, and pre-register the test family before rerunning.
