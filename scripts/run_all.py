#!/usr/bin/env python
"""Run the full point-in-time pipeline on the sampled universe.

Inputs : data/raw/sec/universe/CIK*.json (sampled companies only), data/derived/universe.csv,
         data/raw/prices/*.csv (Yahoo adjusted closes, fetched by scripts/fetch_universe_prices.py).
Outputs: results/*.csv, results/summary.json, reports/RESULTS.md, reports/figures/*.png.

Periods (fixed in DESIGN.md): train 2012-2016, validation 2017-2019, holdout 2020-2025.
The holdout is the only confirmatory sample. Train and validation are reported descriptively.
"""
from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from earnings_alpha.backtesting.cross_section import (COST_SCENARIOS, fama_macbeth, long_short_net,  # noqa: E402
                                                      monthly_cross_section, monthly_ic, nw_lags, quintile_spread,
                                                      winsorize_by_month)
from earnings_alpha.backtesting.evaluate import (HORIZONS, block_bootstrap_spearman, build_dataset,  # noqa: E402
                                                 entry_index, momentum_12_1)
from earnings_alpha.data import prices  # noqa: E402
from earnings_alpha.data.sec import load_directory  # noqa: E402
from earnings_alpha.fundamentals.quarters import company_quarters  # noqa: E402
from earnings_alpha.signals.signals import HIGHER_IS_BETTER, SIGNALS, compute_signals  # noqa: E402
from earnings_alpha.statistics.inference import bh_qvalues, newey_west  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("run_all")
RAW_SEC, RAW_PX = ROOT / "data" / "raw" / "sec" / "universe", ROOT / "data" / "raw" / "prices"
DERIVED, RES, REP, FIG = ROOT / "data" / "derived", ROOT / "results", ROOT / "reports", ROOT / "reports" / "figures"
PERIODS = {"train": ("2012-01-01", "2016-12-31"), "validation": ("2017-01-01", "2019-12-31"),
           "holdout": ("2020-01-01", "2025-12-31")}
MOM = "momentum_12_1"


def main():
    t0 = time.time()
    for d in (RES, FIG):
        d.mkdir(parents=True, exist_ok=True)
    uni = pd.read_csv(DERIVED / "universe.csv")
    uni = uni[uni.in_sample]
    tick = dict(zip(uni.cik, uni.ticker))
    names = {c: f"{tick[c]} ({t})" for c, t in zip(uni.cik, uni.title)}

    facts = load_directory(RAW_SEC)
    facts = facts[facts.cik.isin(uni.cik)]  # only the sampled, post-exclusion companies
    ciks = sorted(facts.cik.unique())
    missing = sorted(set(uni.cik) - set(ciks))
    if missing:
        raise SystemExit(f"missing SEC files for CIKs {missing}")
    log.info("companies: %d", len(ciks))

    spy = prices.load("SPY", RAW_PX)
    px = {c: prices.load(tick[c], RAW_PX) for c in ciks}
    cal = spy.index

    sigs = {}
    for c in ciks:
        s = compute_signals(company_quarters(facts, c))
        s[MOM] = [momentum_12_1(px[c], cal, entry_index(cal, a)) for a in s["available"]]
        sigs[c] = s

    ds = build_dataset(sigs, px, spy)
    ds["period"] = "none"
    for name, (lo, hi) in PERIODS.items():
        ds.loc[(ds.quarter_end >= lo) & (ds.quarter_end <= hi), "period"] = name
    ds["company"] = ds.cik.map(names)
    ds.to_csv(RES / "dataset.csv", index=False)

    cs = monthly_cross_section(ds)
    hold = cs[cs.period == "holdout"]
    trainval = cs[cs.period.isin(["train", "validation"])]

    # ---- 1. missing data ----
    feats = SIGNALS + [MOM]
    miss = pd.DataFrame({"variable": feats, "share_missing": [ds[f].isna().mean() for f in feats],
                         "rows_available": [int(ds[f].notna().sum()) for f in feats]})
    miss.to_csv(RES / "missing_data.csv", index=False)

    # ---- 2. confirmatory holdout: monthly IC, Newey-West, BH over the 24 signal x horizon tests ----
    rows = []
    for sig in SIGNALS:
        for h in HORIZONS:
            ic = monthly_ic(hold, sig, f"mkt_adj_{h}d")
            r = newey_west(ic.values, nw_lags(h))
            rows.append({"signal": sig, "horizon_days": h, "months": r["n"], "mean_ic": r["mean"],
                         "nw_t": r["t"], "p": r["p"], "expected_sign": HIGHER_IS_BETTER[sig]})
    ic_hold = pd.DataFrame(rows)
    ic_hold["q_bh"] = bh_qvalues(ic_hold.p.values)
    ic_hold.to_csv(RES / "holdout_ic.csv", index=False)

    # ---- 3. same, after removing 12-1 momentum from each signal (is it more than momentum?) ----
    rows = []
    for sig in SIGNALS:
        for h in HORIZONS:
            ic = monthly_ic(hold, sig, f"mkt_adj_{h}d", residual_on=MOM)
            r = newey_west(ic.values, nw_lags(h))
            rows.append({"signal": sig, "horizon_days": h, "months": r["n"], "mean_ic": r["mean"],
                         "nw_t": r["t"], "p": r["p"]})
    ic_mom = pd.DataFrame(rows)
    ic_mom["q_bh"] = bh_qvalues(ic_mom.p.values)
    ic_mom.to_csv(RES / "holdout_ic_momentum_controlled.csv", index=False)

    # ---- 4. Model B: Fama-MacBeth with all signals together (holdout), BH over 24 coefficient tests ----
    rows = []
    for h in HORIZONS:
        fm = fama_macbeth(hold, SIGNALS, f"mkt_adj_{h}d")
        for sig in SIGNALS:
            r = newey_west(fm[sig].values, nw_lags(h))
            rows.append({"signal": sig, "horizon_days": h, "months": r["n"], "mean_slope": r["mean"],
                         "nw_t": r["t"], "p": r["p"]})
    fm_hold = pd.DataFrame(rows)
    fm_hold["q_bh"] = bh_qvalues(fm_hold.p.values)
    fm_hold.to_csv(RES / "holdout_fama_macbeth.csv", index=False)

    # ---- 5. quintile spreads and cost-adjusted long/short (holdout, 21 and 63 days) ----
    rows, qmeans, ls_rows = [], [], []
    for sig in SIGNALS:
        for h in (21, 63):
            sp, qt = quintile_spread(hold, sig, f"mkt_adj_{h}d", HIGHER_IS_BETTER[sig])
            r = newey_west(sp.values, nw_lags(h))
            rows.append({"signal": sig, "horizon_days": h, "months": r["n"], "mean_spread": r["mean"],
                         "nw_t": r["t"], "p": r["p"]})
            if h == 63:
                qmeans.append(qt.rename(sig))
        ls = long_short_net(hold, sig, "ret_21d", HIGHER_IS_BETTER[sig])
        if len(ls):
            ls_rows.append({"signal": sig, "months": len(ls), "gross_mean_month": ls.gross.mean(),
                            "net_mean_month": ls.net.mean(), "mean_turnover": ls.turnover.mean(),
                            "net_nw_t": newey_west(ls.net.values, 1)["t"],
                            "gross_ann_sharpe": ls.gross.mean() / ls.gross.std() * np.sqrt(12) if ls.gross.std() else np.nan,
                            "net_ann_sharpe": ls.net.mean() / ls.net.std() * np.sqrt(12) if ls.net.std() else np.nan,
                            "net_max_drawdown": float(((1 + ls.net).cumprod() / (1 + ls.net).cumprod().cummax() - 1).min())})
    quint = pd.DataFrame(rows)
    quint["q_bh"] = bh_qvalues(quint.p.values)
    quint.to_csv(RES / "holdout_quintile_spreads.csv", index=False)
    pd.DataFrame(qmeans).to_csv(RES / "holdout_quintile_means_63d.csv")
    ls_df = pd.DataFrame(ls_rows)
    ls_df.to_csv(RES / "holdout_long_short_net.csv", index=False)

    # ---- 5b. robustness: quintile spreads on returns winsorised within each month (1% / 99%) ----
    rob = []
    for sig in SIGNALS:
        for h in (21, 63):
            hw = winsorize_by_month(hold, f"mkt_adj_{h}d")
            sp, _ = quintile_spread(hw, sig, f"mkt_adj_{h}d", HIGHER_IS_BETTER[sig])
            r = newey_west(sp.values, nw_lags(h))
            rob.append({"signal": sig, "horizon_days": h, "months": r["n"], "mean_spread": r["mean"],
                        "nw_t": r["t"], "p": r["p"]})
    rob_df = pd.DataFrame(rob)
    rob_df["q_bh"] = bh_qvalues(rob_df.p.values)
    rob_df.to_csv(RES / "holdout_quintile_spreads_winsorised.csv", index=False)

    # ---- 5c. cost scenarios for the long/short portfolio (21-day holding, all signals) ----
    scen = []
    for name, (bps, borrow) in COST_SCENARIOS.items():
        for sig in SIGNALS:
            ls = long_short_net(hold, sig, "ret_21d", HIGHER_IS_BETTER[sig], cost_bps=bps, borrow_annual=borrow)
            if not len(ls):
                continue
            scen.append({"scenario": name, "cost_bp_one_way": bps, "borrow_annual": borrow, "signal": sig,
                         "months": len(ls), "gross_mean_month": ls.gross.mean(), "net_mean_month": ls.net.mean(),
                         "mean_turnover": ls.turnover.mean(), "net_nw_t": newey_west(ls.net.values, 1)["t"],
                         "net_ann_sharpe": ls.net.mean() / ls.net.std() * np.sqrt(12) if ls.net.std() else np.nan,
                         "net_max_drawdown": float(((1 + ls.net).cumprod() / (1 + ls.net).cumprod().cummax() - 1).min())})
    scen_df = pd.DataFrame(scen)
    scen_df.to_csv(RES / "holdout_long_short_cost_scenarios.csv", index=False)

    # ---- 5d. sensitivity: holdout quintile family without VISN (ticker and name changed Jan 2026) ----
    hold_nv = hold[hold.ticker != "VISN"] if "ticker" in hold else hold[~hold.company.fillna("").str.startswith("VISN")]
    sens = []
    for sig in SIGNALS:
        for h in (21, 63):
            sp, _ = quintile_spread(hold_nv, sig, f"mkt_adj_{h}d", HIGHER_IS_BETTER[sig])
            r = newey_west(sp.values, nw_lags(h))
            sens.append({"signal": sig, "horizon_days": h, "months": r["n"], "mean_spread": r["mean"],
                         "nw_t": r["t"], "p": r["p"]})
    sens_df = pd.DataFrame(sens)
    sens_df["q_bh"] = bh_qvalues(sens_df.p.values)
    sens_df.to_csv(RES / "holdout_quintile_spreads_excluding_VISN.csv", index=False)

    # ---- 6. descriptive: train and validation IC (no multiplicity correction; not used for decisions) ----
    desc = []
    for sig in SIGNALS:
        for per, sub in [("train", cs[cs.period == "train"]), ("validation", cs[cs.period == "validation"])]:
            ic = monthly_ic(sub, sig, "mkt_adj_63d")
            r = newey_west(ic.values, nw_lags(63))
            desc.append({"signal": sig, "period": per, "months": r["n"], "mean_ic": r["mean"], "nw_t": r["t"]})
    pd.DataFrame(desc).to_csv(RES / "train_validation_ic_63d.csv", index=False)

    # ---- 7. overlap with momentum, cross-section counts, pooled stats (descriptive) ----
    overlap = []
    for sig in SIGNALS:
        sub = cs.dropna(subset=[sig, MOM])
        rho = float(sub[[sig, MOM]].corr(method="spearman").iloc[0, 1]) if len(sub) > 3 else np.nan
        overlap.append({"signal": sig, "spearman_vs_momentum": rho, "n": len(sub)})
    overlap_df = pd.DataFrame(overlap)
    overlap_df.to_csv(RES / "momentum_overlap.csv", index=False)
    per_month = cs.groupby("month").size()
    cross = {"companies": len(ciks), "rows": len(ds), "months_with_entries": int(per_month.size),
             "median_names_per_month": float(per_month.median()), "max_names_per_month": int(per_month.max()),
             "holdout_months": int(hold.month.nunique()), "holdout_median_names": float(hold.groupby("month").size().median())}

    summary = {**cross, "rows_with_63d_outcome": int(ds.mkt_adj_63d.notna().sum()),
               "runtime_seconds": round(time.time() - t0, 1)}
    (RES / "summary.json").write_text(json.dumps(summary, indent=2, default=float) + "\n")

    make_figures(ic_hold, quint, pd.DataFrame(qmeans), ls_df)
    write_report(summary, miss, ic_hold, ic_mom, fm_hold, quint, rob_df, ls_df, scen_df, sens_df, pd.DataFrame(desc), overlap_df)
    log.info("done in %.1fs", time.time() - t0)


def make_figures(ic_hold, quint, qmeans, ls_df):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"figure.dpi": 110, "savefig.dpi": 150, "savefig.bbox": "tight", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                         "grid.color": "#e6e5e0", "axes.titlelocation": "left", "axes.titleweight": "bold"})
    h = ic_hold[ic_hold.horizon_days == 63].reset_index(drop=True)
    se = h.mean_ic / h.nw_t
    fig, ax = plt.subplots(figsize=(9, 4))
    y = np.arange(len(h))
    ax.errorbar(h.mean_ic, y, xerr=1.96 * se, fmt="o", color="#2a78d6", capsize=3)
    ax.axvline(0, color="black", lw=0.6)
    ax.set_yticks(y, h.signal)
    ax.invert_yaxis()
    ax.set_xlabel("Mean monthly rank IC vs 63-day market-adjusted return (holdout 2020–2025), 95% Newey-West CI")
    ax.set_title("Holdout information coefficients, 63-day horizon")
    fig.savefig(FIG / "fig1_holdout_ic_63d.png")
    plt.close(fig)

    if len(qmeans):
        fig, axes = plt.subplots(2, 4, figsize=(12, 5.5), sharey=True)
        for ax, sig in zip(axes.ravel(), qmeans.index):
            vals = qmeans.loc[sig].values * 100
            ax.bar(range(1, 6), vals, color="#2a78d6")
            ax.axhline(0, color="black", lw=0.6)
            ax.set_title(sig, fontsize=10)
            ax.set_xticks(range(1, 6))
        for ax in axes[:, 0]:
            ax.set_ylabel("Mean 63-day mkt-adj return, %")
        for ax in axes[-1, :]:
            ax.set_xlabel("Quintile (1 = lowest value)")
        fig.suptitle("Holdout 2020–2025: mean 63-day market-adjusted return by signal quintile", x=0.02, ha="left",
                     fontweight="bold")
        fig.savefig(FIG / "fig2_holdout_quintiles_63d.png")
        plt.close(fig)


def fmt(v, digits=3):
    if isinstance(v, (float, np.floating)) and np.isnan(v):
        return "–"
    if isinstance(v, pd.Period):
        return str(v)
    if isinstance(v, (float, np.floating)):
        return f"{v:.{digits}f}"
    return str(v)


def table(df, cols):
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(fmt(r[c]) for c in cols) + " |")
    return "\n".join(lines)


def write_report(summary, miss, ic_hold, ic_mom, fm_hold, quint, rob_df, ls_df, scen_df, sens_df, desc, overlap_df):
    sig_bh = int((ic_hold.q_bh < 0.10).sum())
    lines = [
        "# Results (auto-generated by `scripts/run_all.py`; do not edit by hand)", "",
        f"Universe: {summary['companies']} U.S. companies, sampled by a pre-2020 rule (see README). "
        f"Company-quarter rows: {summary['rows']}; with a 63-day outcome: {summary['rows_with_63d_outcome']}. "
        f"Monthly entry cross-sections: median {summary['median_names_per_month']:.0f} names "
        f"(max {summary['max_names_per_month']}); holdout median {summary['holdout_median_names']:.0f} names.", "",
        "## Read this first", "",
        "- **Survivors-only sample.** Companies are included only if they have a ticker today. About 8,100 CIKs with "
        "pre-2020 filings have no current ticker: some are non-traded issuers and trusts (about 160 by name pattern), "
        "and the rest (about 7,980) are delisted, acquired, bankrupt or unmatched. Their returns are absent. These "
        "results are **not representative of the historical U.S. equity universe**.",
        "- **Ticker mapping is a snapshot.** `company_tickers.json` maps CIK to today's ticker. One exclusion was "
        "verified by web search: SNEX (IACC, then INTL, then SNEX from 2020). One name, VISN, changed name and ticker "
        "in January 2026; its price continuity is unverified, and results are shown without it (section 1h).",
        "- **Prices are unofficial** (Yahoo chart API, adjusted closes). Raw prices and per-company return series are "
        "not published. Delisting returns are not included.",
        "- **Financial companies** are excluded by a tag screen that is known to be incomplete.",
        "- **No industry or sector neutralisation.** SIC codes are not in the local files.",
        "- **Holdout is not pristine.** The three-company study examined 2020–2025 earlier. The signal definitions were "
        "not changed in response, but the holdout was not untouched.",
        "- **Exploratory, not validated.** Nothing below is independently validated. Corrections are applied within the "
        "families listed in section 0.", "",
        "## 0. Multiple-testing families", "",
        "Benjamini–Hochberg is applied within each family, at the q < 0.10 level. Families are not pooled.", "",
        "| family | tests | section |", "|---|---|---|",
        "| monthly rank IC, holdout | 8 signals × 3 horizons = 24 | 1a |",
        "| monthly rank IC after removing momentum | 24 | 1b |",
        "| Fama–MacBeth, all signals | 8 × 3 = 24 | 1c |",
        "| quintile spreads, 21 and 63 days | 8 × 2 = 16 | 1d |",
        "| quintile spreads, winsorised | 16 | 1f |",
        "| quintile spreads excluding VISN | 16 | 1h |",
        "| long/short cost scenarios | not corrected (portfolio-level, descriptive) | 1g |", "",
        f"Primary family: {len(ic_hold)} tests (8 signals × 3 horizons). Benjamini-Hochberg q < 0.10 for "
        f"{sig_bh} of them. Newey-West standard errors, lags = overlap of the horizon in months.", "",
        "### 1a. Monthly rank IC (signal vs market-adjusted return)", "",
        table(ic_hold, ["signal", "horizon_days", "months", "mean_ic", "nw_t", "p", "q_bh", "expected_sign"]), "",
        "### 1b. Same, after removing 12-1 momentum from each signal", "",
        table(ic_mom, ["signal", "horizon_days", "months", "mean_ic", "nw_t", "p", "q_bh"]), "",
        "### 1c. Model B: Fama-MacBeth, all signals together", "",
        table(fm_hold, ["signal", "horizon_days", "months", "mean_slope", "nw_t", "p", "q_bh"]), "",
        "### 1d. Quintile spreads (top minus bottom, signed to the expected direction)", "",
        table(quint, ["signal", "horizon_days", "months", "mean_spread", "nw_t", "p", "q_bh"]), "",
        "### 1e. Dollar-neutral monthly long/short, 21-day holding, net of an assumed 10 bp one-way cost", "",
        table(ls_df, ["signal", "months", "gross_mean_month", "net_mean_month", "mean_turnover", "net_nw_t",
                      "gross_ann_sharpe", "net_ann_sharpe", "net_max_drawdown"]) if len(ls_df) else "_not computed_", "",
        "### 1f. Robustness: quintile spreads with returns winsorised within each month", "",
        table(rob_df, ["signal", "horizon_days", "months", "mean_spread", "nw_t", "p", "q_bh"]), "",
        "### 1g. Long/short cost scenarios (21-day holding; net of trading cost and short borrow fee)", "",
        table(scen_df, ["scenario", "signal", "months", "gross_mean_month", "net_mean_month", "mean_turnover",
                        "net_nw_t", "net_ann_sharpe", "net_max_drawdown"]) if len(scen_df) else "_not computed_", "",
        "### 1h. Sensitivity: quintile spreads excluding VISN", "",
        table(sens_df, ["signal", "horizon_days", "months", "mean_spread", "nw_t", "p", "q_bh"]), "",
        "## 2. Train and validation (descriptive only; not used for decisions)", "",
        table(desc, ["signal", "period", "months", "mean_ic", "nw_t"]), "",
        "## 3. Missing data", "", table(miss, ["variable", "share_missing", "rows_available"]), "",
        "## 4. Overlap with 12-1 momentum (Spearman, all periods)", "",
        table(overlap_df, ["signal", "spearman_vs_momentum", "n"]), "",
        f"_Runtime: {summary['runtime_seconds']} s._",
    ]
    (REP / "RESULTS.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())
