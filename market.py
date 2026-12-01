"""NVDA's market price since the analysis date, and the SEC filings that coincide with its moves.

The valuation stays dated 14 Oct 2026 (the as-of boundary). This module only records what the price did
afterwards, so the integrated run can re-test the same engines at the latest price and at the low.

Data files (committed, so the app needs no network):
  data/nvda_prices.csv    daily closes from 1 Oct 2026, Yahoo Finance via yfinance (not adjusted)
  data/nvda_prices.json   where and when they were fetched
  data/nvda_events.json   SEC 8-K filings in the window, typed from the filings themselves

Refresh:  python market.py --fetch      (needs network; the events file is maintained by hand)
"""

import csv
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
DATA = ROOT / "data"
PRICES = DATA / "nvda_prices.csv"
PRICES_META = DATA / "nvda_prices.json"
EVENTS = DATA / "nvda_events.json"
START = "2026-10-01"


def fetch_prices(start=START, end=None, download=None):
    """Download NVDA daily closes (unadjusted) and save them with their source."""
    if download is None:
        import yfinance as yf
        download = lambda s, e: yf.Ticker("NVDA").history(start=s, end=e, auto_adjust=False)
    end = end or (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    hist = download(start, end)
    rows = [(idx.date().isoformat(), round(float(close), 4)) for idx, close in hist["Close"].items()]
    if not rows:
        raise ValueError("No prices returned.")
    DATA.mkdir(exist_ok=True)
    with PRICES.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "close"])
        w.writerows(rows)
    meta = {"ticker": "NVDA", "source": "Yahoo Finance via yfinance, Ticker.history(auto_adjust=False)",
            "field": "Close", "first": rows[0][0], "last": rows[-1][0],
            "fetched_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    PRICES_META.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta


def load_prices():
    """[(date, close)] sorted by date, or None when no file has been fetched."""
    if not PRICES.exists():
        return None
    with PRICES.open(encoding="utf-8") as f:
        rows = [(r["date"], float(r["close"])) for r in csv.DictReader(f)]
    return sorted(rows) or None


def load_meta():
    return json.loads(PRICES_META.read_text(encoding="utf-8")) if PRICES_META.exists() else {}


def load_events():
    return json.loads(EVENTS.read_text(encoding="utf-8")) if EVENTS.exists() else []


def key_points(prices, analysis_date):
    """The analysis-date close, the lowest close after it, and the latest close."""
    after = [(d, p) for d, p in prices if d >= analysis_date]
    if not after:
        return None
    at = after[0]
    low = min(after[1:] or after, key=lambda r: r[1])
    return {"analysis": {"date": at[0], "close": at[1]}, "low": {"date": low[0], "close": low[1]},
            "latest": {"date": after[-1][0], "close": after[-1][1]}}


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    if "--fetch" in sys.argv:
        print(fetch_prices())
    prices = load_prices()
    print(f"{len(prices or [])} closes; key points: {key_points(prices or [], '2026-10-14')}")
