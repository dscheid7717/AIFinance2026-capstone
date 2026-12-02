"""NVDA's market price since the analysis date, and the SEC filings that coincide with its moves.

The valuation stays dated 14 Oct 2026 (the as-of boundary). This module only records what the price did
afterwards, so the integrated run can re-test the same engines at the latest price and at the low.

Data files (committed, so the app needs no network):
  data/nvda_prices.csv    daily closes from 1 Oct 2026, Yahoo Finance via yfinance (not adjusted)
  data/nvda_prices.json   where and when they were fetched
  data/nvda_events.json   SEC 8-K filings in the window, typed from the filings themselves
  data/damodaran_ERPbymonth.xlsx   Damodaran's monthly implied ERP for the S&P 500 (an independent source)
  data/market_erp.json    the rows read from it, with the file's SHA-256

Refresh:  python market.py --fetch      (needs network; the events file is maintained by hand)
          python market.py --erp        (re-reads the saved workbook; no network)
"""

import csv
import datetime
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
DATA = ROOT / "data"
PRICES = DATA / "nvda_prices.csv"
PRICES_META = DATA / "nvda_prices.json"
EVENTS = DATA / "nvda_events.json"
ERP_BOOK = DATA / "damodaran_ERPbymonth.xlsx"
MARKET_ERP = DATA / "market_erp.json"
ERP_BOOK_URL = "https://pages.stern.nyu.edu/~adamodar/pc/implprem/ERPbymonth.xlsx"
ERP_ANCHOR_MONTH = "2026-10-01"          # the last month-start before the 14 Oct 2026 analysis date
ERP_LATER_MONTHS = ("2026-11-01", "2026-12-01")   # after the as-of date: comparison only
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


def read_erp_workbook(path=ERP_BOOK):
    """Rows of the 'Historical ERP' sheet as dicts, read with the standard library (an .xlsx is zipped XML).

    The workbook uses Excel's 1904 date system (checked in xl/workbook.xml), so serial dates count from
    1 Jan 1904. Percent columns are decimals in the file and are returned in percent.
    """
    import xml.etree.ElementTree as ET
    import zipfile
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        if 'date1904="1"' not in z.read("xl/workbook.xml").decode("utf-8"):
            raise ValueError("Expected the 1904 date system in the Damodaran workbook.")
        shared = [''.join(t.text or "" for t in si.iter("{%s}t" % ns["m"]))
                  for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns)]
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    table = []
    for row in sheet.iter("{%s}row" % ns["m"]):
        cells = {}
        for c in row.findall("m:c", ns):
            v = c.find("m:v", ns)
            if v is not None:
                col = "".join(ch for ch in c.get("r") if ch.isalpha())
                cells[col] = shared[int(v.text)] if c.get("t") == "s" else v.text
        table.append(cells)
    header, out = table[0], []
    for cells in table[1:]:
        if "A" not in cells:
            continue
        try:      # most dates are 1904-system serials; a few were typed as text, e.g. "1-Sep-24"
            date = (datetime.date(1904, 1, 1) + datetime.timedelta(days=int(float(cells["A"])))).isoformat()
        except ValueError:
            date = datetime.datetime.strptime(cells["A"].strip(), "%d-%b-%y").date().isoformat()
        rec = {"date": date}
        for col, name in header.items():
            if col != "A" and col in cells:
                try:
                    rec[name] = float(cells[col])
                except ValueError:
                    rec[name] = cells[col]
        out.append(rec)
    return out


METHOD_COLUMNS = ["ERP (T12m)", "ERP (T12 m with sustainable payout)", "ERP (T12m) with adj riskfree rate",
                  "ERP (Smoothed)", "ERP (Normalized)", "ERP (Net Cash Yield)"]


def build_market_erp(path=ERP_BOOK):
    """The anchor month (headline 'ERP (T12m)' and the range across his methods) plus later months."""
    rows = {r["date"]: r for r in read_erp_workbook(path)}
    pct = lambda r, k: round(r[k] * 100, 4) if isinstance(r.get(k), float) else None
    a = rows[ERP_ANCHOR_MONTH]
    methods = {k: pct(a, k) for k in METHOD_COLUMNS if pct(a, k) is not None}
    return {
        "source": "Aswath Damodaran, implied equity risk premium for the S&P 500, monthly ('ERPbymonth.xlsx')",
        "url": ERP_BOOK_URL, "file": "data/damodaran_ERPbymonth.xlsx",
        "file_sha256": hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest(),
        "downloaded": "2026-12-02",
        "headline_column": "ERP (T12m)",
        "headline_check": {"2026-01-01": pct(rows["2026-01-01"], "ERP (T12m)"),
                           "2026-03-01": pct(rows["2026-03-01"], "ERP (T12m)"),
                           "note": "match his published 1 Jan (4.23%) and 1 Mar (4.37%) 2026 figures"},
        "anchor": {"date": ERP_ANCHOR_MONTH, "erp_pct": pct(a, "ERP (T12m)"), "tbond_pct": pct(a, "T.Bond Rate"),
                   "sp500": a.get("S&P 500"), "methods_pct": methods,
                   "range_pct": [min(methods.values()), max(methods.values())]},
        "later": [{"date": d, "erp_pct": pct(rows[d], "ERP (T12m)"), "tbond_pct": pct(rows[d], "T.Bond Rate")}
                  for d in ERP_LATER_MONTHS if d in rows],
        "later_note": "after the 14 Oct 2026 as-of date: comparison only, never used in the valuation",
        "basis_note": "Damodaran's ERP is over the 10-year T-bond on his date (5.29% on 1 Oct 2026); this project's ERP "
                      "is over its own 10-year yields (5.19% on 14 Oct for the corporate side, 4.98% on 29 Oct for the "
                      "reserve). The bases differ by date and source and are not adjusted.",
        "verified_by_student": None,
    }


def load_market_erp():
    return json.loads(MARKET_ERP.read_text(encoding="utf-8")) if MARKET_ERP.exists() else None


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
    if "--erp" in sys.argv:
        old = load_market_erp() or {}
        new = build_market_erp()
        new["verified_by_student"] = old.get("verified_by_student")   # keep Drew's sign-off
        MARKET_ERP.write_text(json.dumps(new, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(new["anchor"], indent=2))
    prices = load_prices()
    print(f"{len(prices or [])} closes; key points: {key_points(prices or [], '2026-10-14')}")
