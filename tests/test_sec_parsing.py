import json

import pytest

from earnings_alpha.data.sec import first_reported, parse_companyfacts

PAYLOAD = {
    "cik": 1, "entityName": "TEST CO",
    "facts": {"us-gaap": {"Revenues": {"units": {"USD": [
        {"start": "2024-01-01", "end": "2024-03-31", "val": 100, "form": "10-Q", "filed": "2024-05-01", "accn": "A1", "fy": 2024, "fp": "Q1"},
        {"start": "2024-01-01", "end": "2024-03-31", "val": 110, "form": "10-Q/A", "filed": "2024-09-01", "accn": "A2", "fy": 2024, "fp": "Q1"},
        {"start": "2024-01-01", "end": "2024-03-31", "val": 105, "form": "10-K", "filed": "2025-02-15", "accn": "A3", "fy": 2024, "fp": "FY"},
        {"start": "2024-01-01", "end": "2024-03-31", "val": 999, "form": "8-K", "filed": "2024-04-20", "accn": "A4", "fy": 2024, "fp": "Q1"},
    ]}}}},
}


def test_amendments_and_8k_are_excluded(tmp_path):
    p = tmp_path / "CIK0000000001.json"
    p.write_text(json.dumps(PAYLOAD))
    df = parse_companyfacts(p)
    assert set(df.form) == {"10-Q", "10-K"}
    assert 999 not in set(df.val) and 110 not in set(df.val)


def test_first_reported_value_survives_later_restatement(tmp_path):
    p = tmp_path / "CIK0000000001.json"
    p.write_text(json.dumps(PAYLOAD))
    df = first_reported(parse_companyfacts(p))
    row = df[df.concept == "Revenues"].iloc[0]
    assert row.val == 100 and str(row.filed.date()) == "2024-05-01"


def test_no_original_facts_raises(tmp_path):
    bad = {"cik": 2, "facts": {"us-gaap": {"X": {"units": {"USD": [
        {"start": None, "end": "2024-03-31", "val": 1, "form": "8-K", "filed": "2024-04-01"}]}}}}}
    p = tmp_path / "CIK0000000002.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        parse_companyfacts(p)
