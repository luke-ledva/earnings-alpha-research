"""Daily adjusted closes from the Yahoo Finance chart API (unofficial; cached).

``adjclose`` is Yahoo's split- and dividend-adjusted close. Downloads are cached
under data/raw/prices and hashed in data/MANIFEST.json.
"""
from __future__ import annotations

import csv
import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

URL = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={p1}&period2={p2}&interval=1d"
PERIOD1, PERIOD2 = 0, 1798000000


def fetch(symbol: str, raw_dir: Path) -> Path:
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    url = URL.format(sym=symbol.replace("^", "%5E"), p1=PERIOD1, p2=PERIOD2)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        res = json.loads(resp.read().decode())["chart"]["result"][0]
    adj = res["indicators"].get("adjclose", [{}])[0].get("adjclose")
    if adj is None:
        raise ValueError(f"no adjusted closes for {symbol}")
    path = raw_dir / f"{symbol.replace('^', '')}.csv"
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "adjclose"])
        for ts, c in zip(res["timestamp"], adj):
            if c is not None:
                w.writerow([datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat(), round(c, 6)])
    manifest_path = raw_dir.parent / "MANIFEST.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    manifest.setdefault("prices", {})[symbol] = {
        "url": url, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "downloaded_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    return path


def load(symbol: str, raw_dir: Path) -> pd.Series:
    df = pd.read_csv(Path(raw_dir) / f"{symbol.replace('^', '')}.csv", parse_dates=["date"])
    s = df.set_index("date")["adjclose"].astype(float).sort_index()
    s.name = symbol
    return s
