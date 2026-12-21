"""Download adjusted closes for the sampled universe plus SPY. Failures are logged, not hidden."""
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from earnings_alpha.data import prices  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW_PX = ROOT / "data" / "raw" / "prices"
u = pd.read_csv(ROOT / "data" / "derived" / "universe.csv")
symbols = ["SPY"] + sorted(u.loc[u.in_sample, "ticker"].tolist())
fails = []
for s in symbols:
    if (RAW_PX / f"{s}.csv").exists():
        continue
    try:
        prices.fetch(s, RAW_PX)
    except Exception as e:  # keep going; record the failure
        fails.append({"ticker": s, "error": str(e)[:120]})
pd.DataFrame(fails, columns=["ticker", "error"]).to_csv(ROOT / "data" / "derived" / "price_failures.csv", index=False)
print("requested", len(symbols), "| failed", len(fails))
for f in fails:
    print(f)
