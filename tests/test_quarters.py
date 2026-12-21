import numpy as np
import pandas as pd
import pytest

from earnings_alpha.fundamentals.quarters import flow_quarters


def facts(rows):
    df = pd.DataFrame(rows, columns=["cik", "concept", "start", "end", "val", "filed"])
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c])
    return df


def test_ytd_differencing_gives_standalone_quarters():
    # FY2024 starting 2024-01-01: YTD 3M, 6M, 9M, 12M reported in successive filings
    rows = [
        (1, "Revenues", "2024-01-01", "2024-03-31", 100, "2024-05-01"),
        (1, "Revenues", "2024-01-01", "2024-06-30", 250, "2024-08-01"),
        (1, "Revenues", "2024-01-01", "2024-09-30", 420, "2024-11-01"),
        (1, "Revenues", "2024-01-01", "2024-12-31", 600, "2025-02-15"),
    ]
    q = flow_quarters(facts(rows), 1, "revenue").set_index("end")
    assert q.loc["2024-03-31", "value"] == 100
    assert q.loc["2024-06-30", "value"] == 150            # 250 - 100
    assert q.loc["2024-09-30", "value"] == 170            # 420 - 250
    assert q.loc["2024-12-31", "value"] == 180            # 600 - 420 (Q4)


def test_derived_quarter_available_only_when_both_inputs_filed():
    rows = [
        (1, "Revenues", "2024-01-01", "2024-06-30", 250, "2024-08-01"),
        (1, "Revenues", "2024-01-01", "2024-03-31", 100, "2024-05-01"),
    ]
    q = flow_quarters(facts(rows), 1, "revenue").set_index("end")
    assert q.loc["2024-06-30", "available"] == pd.Timestamp("2024-08-01")


def test_missing_prior_ytd_yields_no_quarter_not_an_imputed_one():
    rows = [(1, "Revenues", "2024-01-01", "2024-06-30", 250, "2024-08-01")]
    q = flow_quarters(facts(rows), 1, "revenue")
    assert q.empty or pd.Timestamp("2024-06-30") not in set(q.end)


def test_quarter_sum_equals_fiscal_year():
    rows = [
        (1, "Revenues", "2023-01-01", "2023-03-31", 10, "2023-05-01"),
        (1, "Revenues", "2023-01-01", "2023-06-30", 25, "2023-08-01"),
        (1, "Revenues", "2023-01-01", "2023-09-30", 45, "2023-11-01"),
        (1, "Revenues", "2023-01-01", "2023-12-31", 70, "2024-02-01"),
    ]
    q = flow_quarters(facts(rows), 1, "revenue")
    assert q.value.sum() == pytest.approx(70)
