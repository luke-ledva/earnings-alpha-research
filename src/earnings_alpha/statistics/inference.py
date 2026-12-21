"""Inference helpers: Newey-West t-statistics for time series, Benjamini-Hochberg FDR adjustment."""
from __future__ import annotations

import numpy as np
from scipy import stats as sps


def newey_west(x, lags: int) -> dict:
    """Mean of a series with a Newey-West (Bartlett kernel) standard error.

    Use lags >= the overlap of the return horizon (in months, rounded up) so overlapping
    forward returns do not understate the standard error.
    """
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 3:
        return {"mean": np.nan, "se": np.nan, "t": np.nan, "p": np.nan, "n": n}
    m = x.mean()
    e = x - m
    gamma0 = float(e @ e) / n
    var = gamma0
    for lag in range(1, min(lags, n - 1) + 1):
        w = 1 - lag / (lags + 1)
        gamma = float(e[lag:] @ e[:-lag]) / n
        var += 2 * w * gamma
    se = np.sqrt(max(var, 0.0) / n)
    t = m / se if se > 0 else np.nan
    # Student-t with n-1 degrees of freedom (more conservative than normal for ~40 monthly observations)
    p = 2 * (1 - sps.t.cdf(abs(t), df=n - 1)) if np.isfinite(t) else np.nan
    return {"mean": float(m), "se": float(se), "t": float(t), "p": float(p), "n": n}


def bh_qvalues(p) -> np.ndarray:
    """Benjamini-Hochberg adjusted p-values (q-values), controlling the false discovery rate."""
    p = np.asarray(p, dtype=float)
    out = np.full_like(p, np.nan)
    ok = ~np.isnan(p)
    pv = p[ok]
    m = len(pv)
    if m == 0:
        return out
    order = np.argsort(pv)
    ranked = pv[order] * m / np.arange(1, m + 1)
    q = np.minimum.accumulate(ranked[::-1])[::-1]
    q = np.minimum(q, 1.0)
    adj = np.empty(m)
    adj[order] = q
    out[ok] = adj
    return out
