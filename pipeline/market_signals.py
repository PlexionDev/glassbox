"""Market conditions now: two public leading signals beside the economy choice ("If the market turns" panel; D-359).

What:   fetch    downloads, through pipeline.http (the terms and robots guard of pipeline/source_access.py, the AI-agent
                 rule and Crawl-delay, bandwidth protection and the release archive; no email in any header):
                   - the Federal Reserve Board's Senior Loan Officer Opinion Survey data file (FRB_SLOOS_xml.zip,
                     federalreserve.gov), and
                   - the Census Bureau's New Residential Sales "houses for sale" table (fsale_cust.xlsx, census.gov),
                 into data/raw/<source id>/ (git-ignored). A refused or failed file stops the run; nothing
                 is substituted.
        extract  reads the raw files and writes two small tidy extracts, committed under data/sample/market_signals/:
                   - sloos_market_extract.csv: quarter, signal, series, value. Two signals, each one spliced line:
                     residential mortgages = H0.SUBLPDHMS_N.Q (all mortgage loans, to 2007 Q1), then SUBLPDHMSP_N.Q
                     (prime, 2007 Q2 to 2014 Q4), then SUBLPDHMSE_N.Q (GSE-eligible, from 2015 Q1); construction and
                     land development = SUBLPDRCS_N.Q (all commercial real estate, to 2013 Q3), then SUBLPDRCSC_N.Q
                     (construction and land development, from 2013 Q4). Values are the Board's net percentages as
                     published; the quarter is the Board's own period label. From 1990 on.
                   - nrs_months_supply_extract.csv: month, months' supply of new houses for sale at the current sales
                     rate, seasonally adjusted, United States, as published (Monthly sheet). From 1990 on.
        build    reads the committed extracts (never the raw files) and writes app/public/bundles/market.json: each
                 signal's latest value and period, its history, the periods where a spliced series changes survey question
                 (breaks), one plain sentence on what it has moved with in the past (no tested lead is claimed),
                 the caution, and each source's licence, terms and file checksum. Deterministic: the same extracts give
                 the same bytes, so `make data` (offline) rebuilds the committed bundle exactly.
Why:    Context beside the economy choice, so a staffer can see current lending and supply conditions while choosing
        typical, expansion or downturn. Glassbox compares policies under a chosen economy and does not forecast the
        cycle (D-169). Nothing here maps a signal to an economy, enters any estimate, or changes any run.
Checks: tools/brief_check.py market_bundle_problems (R14) re-reads the extracts and compares every number in the bundle;
        tests/python/test_market_signals.py and tests/app/market.test.ts.
Usage:  uv run --frozen python -m pipeline.market_signals fetch | extract | build | live   (live = fetch, extract, build)
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import re
import sys
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw"
SAMPLE = ROOT / "data/sample/market_signals"
BUNDLE = ROOT / "app/public/bundles/market.json"
SLOOS_EXTRACT = SAMPLE / "sloos_market_extract.csv"
NRS_EXTRACT = SAMPLE / "nrs_months_supply_extract.csv"
FIRST_YEAR = 1990

SLOOS_ID, NRS_ID = "fed_sloos_market", "census_nrs_for_sale"
SLOOS_URL = "https://www.federalreserve.gov/releases/sloos/data/FRB_SLOOS_xml.zip"
NRS_URL = "https://www.census.gov/construction/nrs/xls/fsale_cust.xlsx"
FILES = {SLOOS_ID: (SLOOS_URL, "FRB_SLOOS_xml.zip"), NRS_ID: (NRS_URL, "fsale_cust.xlsx")}

# Each signal's spliced series, oldest first; a later series starts at its first published quarter.
SPLICES = {
    "mortgage": ["H0.SUBLPDHMS_N.Q", "SUBLPDHMSP_N.Q", "SUBLPDHMSE_N.Q"],
    "construction": ["SUBLPDRCS_N.Q", "SUBLPDRCSC_N.Q"],
}

# Plain words shown on screen. No figure appears in these texts except years (R14: tools/brief_check.py).
TEXT = {
    "label": "Market conditions now",
    "about": ("Two public national signals on lending and on new homes for sale, shown as published with their dates. "
              "They are context, not a forecast: Glassbox has not tested whether either one moves ahead of housing turns. "
              "Glassbox does not forecast the housing cycle and does not read these signals to pick an economy: you choose "
              "the economy above."),
    "caution": ("These signals moved with the last major turn: banks tightened lending standards and the months' supply of new "
                "homes for sale rose around 2006 to 2007. But they have also misled: a national credit gauge looked loose for "
                "years before the 2006 turn, and a county relation between construction-lending tightening and permits, fitted "
                "on 2006 to 2019, did worse than no relation at all in 2020 to 2024, when lenders tightened while permits rose. "
                "No lead time and no record of false alarms has been tested for any of them. They are context, not a forecast."),
    "not_shown_rule": "A source is left out when its terms are not clearly open for downstream use, including commercial use.",
}
SIGNALS = [
    {"id": "sloos_mortgage", "group": "a", "source": SLOOS_ID, "signal": "mortgage",
     "title": "Banks tightening standards for residential mortgages",
     "unit": "net percent of banks", "unit_long": "net percent of banks tightening (share tightening minus share easing)",
     "period": "quarter",
     "meaning": ("When more banks tighten mortgage standards than ease them, fewer buyers qualify. Tightening came with weaker "
                 "home sales and building around 2006 to 2007; whether it moves ahead of a turn, and how often it moved "
                 "without one, has not been tested here."),
     "series_note": ("Three survey questions in turn: all mortgage loans to early 2007, prime mortgages to 2014, then "
                     "GSE-eligible mortgages. The question changed in 2007 and 2015, so the chart draws each question as its "
                     "own segment, with a break at each change; levels across a break are not strictly comparable.")},
    {"id": "sloos_construction", "group": "a", "source": SLOOS_ID, "signal": "construction",
     "title": "Banks tightening standards for construction and land development loans",
     "unit": "net percent of banks", "unit_long": "net percent of banks tightening (share tightening minus share easing)",
     "period": "quarter",
     "meaning": ("When more banks tighten standards for construction and land loans than ease them, builders find it harder "
                 "to finance new projects. Tightening came with the fall in building from 2007 to 2009, but a county relation "
                 "fitted to it on 2006 to 2019 did worse than no relation at all in 2020 to 2024; no lead time has been tested."),
     "series_note": ("Two survey questions in turn: all commercial real estate loans to 2013, then construction and land "
                     "development loans. The question changed in 2013, so the chart draws each question as its own segment, "
                     "with a break at the change; levels across the break are not strictly comparable.")},
    {"id": "nrs_months_supply", "group": "b", "source": NRS_ID,
     "title": "Months' supply of new homes for sale",
     "unit": "months", "unit_long": "months it would take to sell the new homes for sale at the current sales pace (seasonally adjusted)",
     "period": "month",
     "meaning": ("A rising months' supply means new homes are selling more slowly than they are being offered. High readings "
                 "came with builders cutting back on new homes from 2006 to 2009; whether they move ahead of cutbacks, and "
                 "how often they rose without one, has not been tested here."),
     "series_note": "United States, seasonally adjusted. The latest months are first estimates and are revised in later releases."},
]
SOURCES = {
    SLOOS_ID: {
        "publisher": "Board of Governors of the Federal Reserve System",
        "name": "Senior Loan Officer Opinion Survey on Bank Lending Practices",
        "url": SLOOS_URL, "page": "https://www.federalreserve.gov/data/sloos.htm",
        "licence": "Public domain (Board website policy: information may be copied and distributed without permission; cite the Board as the source)",
        "terms_url": "https://www.federalreserve.gov/disclaimer.htm",
        "attribution": "Source: Board of Governors of the Federal Reserve System, Senior Loan Officer Opinion Survey on Bank Lending Practices.",
    },
    NRS_ID: {
        "publisher": "U.S. Census Bureau and U.S. Department of Housing and Urban Development",
        "name": "New Residential Sales (Survey of Construction): new houses for sale and months' supply",
        "url": NRS_URL, "page": "https://www.census.gov/construction/nrs/data/series.html",
        "licence": "Public domain (U.S. Government work, 17 U.S.C. 105)",
        "terms_url": "https://www.census.gov/about/policies/open-gov/open-data.html",
        "attribution": "Source: U.S. Census Bureau and U.S. Department of Housing and Urban Development, Survey of Construction.",
    },
}
# Sources considered and left out because their terms are not clearly open (none so far; FRED is not used: D-359).
NOT_SHOWN: list[dict] = []


# ------------------------------------------------------------------------------------------------ fetch

def fetch() -> dict:
    """Download both raw files through the source guard; returns {source id: download record}."""
    from pipeline import bandwidth, http
    out = {}
    for sid, (url, name) in FILES.items():
        with bandwidth.source(sid):
            rec = http.download(url, RAW / sid / name, timeout_s=300)
        rec["accessed"] = dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()  # access dates are US Eastern
        out[sid] = rec
        print(f"{sid}: {name} {rec['bytes']:,} bytes sha256 {rec['sha256'][:12]}", flush=True)
    (RAW / "market_signals_fetch.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    return out


# ------------------------------------------------------------------------------------------------ extract

def quarter_label(date: str) -> str:
    d = dt.date.fromisoformat(date)
    return f"{d.year} Q{(d.month - 1) // 3 + 1}"


def sloos_rows(xml: str) -> list[dict]:
    """The two spliced signals from SLOOS_data.xml, from FIRST_YEAR on; suppressed values (-9999, NA, ND) dropped."""
    out = []
    for signal, names in SPLICES.items():
        series = {}
        for name in names:
            m = re.search(rf'<kf:Series [^>]*SERIES_NAME="{re.escape(name)}"[^>]*>(.*?)</kf:Series>', xml, re.S)
            if not m:
                raise ValueError(f"SLOOS series {name} not found")
            obs = [(d, float(v)) for v, d in re.findall(r'OBS_VALUE="([^"]+)" TIME_PERIOD="([^"]+)"', m.group(1))
                   if v not in ("", "NA", "ND", "-9999")]
            series[name] = sorted(obs)
        for i, name in enumerate(names):
            nxt = series[names[i + 1]][0][0] if i + 1 < len(names) else None
            for d, v in series[name]:
                if (nxt is None or d < nxt) and int(d[:4]) >= FIRST_YEAR:
                    out.append({"quarter": quarter_label(d), "date": d, "signal": signal, "series": name, "value": v})
    return sorted(out, key=lambda r: (r["signal"], r["date"]))


def nrs_rows(xlsx: Path) -> list[dict]:
    """Months' supply, seasonally adjusted, United States, from the Monthly sheet, from FIRST_YEAR on."""
    import warnings

    import openpyxl
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb["Monthly"]
    rows = list(ws.iter_rows(values_only=True))
    head = next(i for i, r in enumerate(rows) if r and r[0] == "Month")
    top, sub = rows[head], rows[head + 1]
    sa = next(i for i, v in enumerate(top) if v == "Seasonally Adjusted")
    col = next(i for i in range(sa, len(sub)) if sub[i] == "Months' Supply")
    out = []
    for r in rows[head + 2:]:
        if not isinstance(r[0], dt.datetime):
            continue
        v = r[col]
        if isinstance(v, (int, float)) and r[0].year >= FIRST_YEAR:
            out.append({"month": r[0].strftime("%Y-%m"), "value": float(v)})
    return out


def write_csv(path: Path, rows: list[dict], cols: list[str]) -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: (fmt(r[k]) if isinstance(r[k], float) else r[k]) for k in cols})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(buf.getvalue())


def fmt(v: float) -> str:
    return f"{v:.1f}"


def extract() -> None:
    """Raw files -> the committed extracts, plus a small record of the raw files they came from."""
    with zipfile.ZipFile(RAW / SLOOS_ID / FILES[SLOOS_ID][1]) as z:
        xml = z.read(next(n for n in z.namelist() if n.endswith("_data.xml"))).decode("utf-8", errors="ignore")
    write_csv(SLOOS_EXTRACT, sloos_rows(xml), ["quarter", "date", "signal", "series", "value"])
    write_csv(NRS_EXTRACT, nrs_rows(RAW / NRS_ID / FILES[NRS_ID][1]), ["month", "value"])
    fetched = json.loads((RAW / "market_signals_fetch.json").read_text()) if (RAW / "market_signals_fetch.json").is_file() else {}
    raw = {sid: {"url": FILES[sid][0], "file": FILES[sid][1], "sha256": sha256(RAW / sid / FILES[sid][1]),
                 "bytes": (RAW / sid / FILES[sid][1]).stat().st_size, "accessed": fetched.get(sid, {}).get("accessed")}
           for sid in FILES}
    (SAMPLE / "raw_files.json").write_text(json.dumps(raw, indent=1, sort_keys=True) + "\n")


# ------------------------------------------------------------------------------------------------ build

def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read_csv(p: Path) -> list[dict]:
    with p.open(newline="") as f:
        return list(csv.DictReader(f))


def history_for(sig: dict, sloos: list[dict], nrs: list[dict]) -> list[list]:
    """[[period, value], ...] oldest first, values as the extract writes them."""
    if sig["source"] == SLOOS_ID:
        return [[r["quarter"], float(r["value"])] for r in sloos if r["signal"] == sig["signal"]]
    return [[r["month"], float(r["value"])] for r in nrs]


def breaks_for(sig: dict, sloos: list[dict]) -> list[dict]:
    """Where a spliced signal changes survey question: the first period of each later series (empty for unspliced)."""
    if sig["source"] != SLOOS_ID:
        return []
    rows = [r for r in sloos if r["signal"] == sig["signal"]]
    return [{"period": b["quarter"], "series": b["series"]} for a, b in zip(rows, rows[1:]) if a["series"] != b["series"]]


def bundle_doc() -> dict:
    """The bundle as a value, from the committed extracts only."""
    sloos, nrs = read_csv(SLOOS_EXTRACT), read_csv(NRS_EXTRACT)
    raw = json.loads((SAMPLE / "raw_files.json").read_text())
    signals = []
    for s in SIGNALS:
        h = history_for(s, sloos, nrs)
        if not h:
            raise ValueError(f"{s['id']}: no rows in the extract")
        series = [r["series"] for r in sloos if r["signal"] == s.get("signal")] if s["source"] == SLOOS_ID else []
        signals.append({**{k: v for k, v in s.items() if k != "signal"},
                        "latest": {"period": h[-1][0], "value": h[-1][1]},
                        "first": h[0][0],
                        "series_codes": list(dict.fromkeys(series)),
                        "breaks": breaks_for(s, sloos),
                        "history": h})
    doc = {
        "_bundle": {
            "built_by": "pipeline/market_signals.py build (D-359)",
            "extracts": {"sloos": {"path": SLOOS_EXTRACT.relative_to(ROOT).as_posix(), "sha256": sha256(SLOOS_EXTRACT)},
                         "nrs": {"path": NRS_EXTRACT.relative_to(ROOT).as_posix(), "sha256": sha256(NRS_EXTRACT)}},
            "used_in_estimates": False,
        },
        **TEXT,
        "signals": signals,
        "sources": {sid: {**meta, "raw_file": raw[sid]} for sid, meta in SOURCES.items()},
        "not_shown": NOT_SHOWN,
    }
    return doc


def bundle_text(doc: dict) -> str:
    return json.dumps(doc, indent=1, ensure_ascii=False) + "\n"


def build() -> dict:
    doc = bundle_doc()
    BUNDLE.parent.mkdir(parents=True, exist_ok=True)
    BUNDLE.write_text(bundle_text(doc))
    return doc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["fetch", "extract", "build", "live"])
    a = ap.parse_args()
    if a.step in ("fetch", "live"):
        from pipeline.source_access import AccessRefused
        try:
            fetch()
        except (AccessRefused, RuntimeError, OSError) as e:
            print(f"market signals: NOT FETCHED: {e}; the committed extracts are kept", flush=True)
            return 1
    if a.step in ("extract", "live"):
        extract()
    if a.step in ("build", "live", "extract"):
        doc = build()
        print("market signals: " + "; ".join(f"{s['id']} {s['latest']['value']} ({s['latest']['period']})" for s in doc["signals"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
