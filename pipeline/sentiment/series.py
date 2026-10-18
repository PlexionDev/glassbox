"""Readers for the archived sentiment vintages (D-193): raw files -> tidy series. No network; reads data/sentiment only.

What:   indeed()  state, metro and national Job Postings Index (daily, Feb 1 2020 = 100) from Indeed Hiring Lab's CSVs.
        sce()     SCE core monthly median one-year-ahead expected home price change, national and by Census region
                  (sheet "Home price expectations Demo", first block), and the annual SCE Housing Survey's national
                  three-year probability of buying and median one-year expected home price change.
        wiki()    monthly page views per pre-registered article (topic:<group>:<title>, state:<FIPS>, metro:<CBSA>).
        pulse()   Household Pulse housing tables 1a (owners with a mortgage) and 1b (renters): adults 18+ in
                  households caught up (Yes) / not caught up (No) on last month's payment, per state and period, with
                  the period's collection dates (HPS year pages) and the question wording ("caught_up" from Phase 2,
                  August 2020; "paid_last_month" in weeks 1-12).
Why:    One reader per source, shared by the market pulse panel (pipeline/sentiment/panel.py) and the track A signals
        (pipeline/sentiment/signals.py), so both read the same archived bytes.
Inputs: data/sentiment/<source>/<vintage>/raw/ (pipeline/sentiment/acquire.py). Outputs: Python lists of dicts.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
from pathlib import Path

from pipeline.sentiment.acquire import ARTICLES, latest

# Census regions (state FIPS -> SCE region label).
REGION = {**{f: "Northeast" for f in ["09", "23", "25", "33", "44", "50", "34", "36", "42"]},
          **{f: "Midwest" for f in ["17", "18", "26", "39", "55", "19", "20", "27", "29", "31", "38", "46"]},
          **{f: "South" for f in ["10", "11", "12", "13", "24", "37", "45", "51", "54", "01", "21", "28", "47", "05", "22", "40", "48"]},
          **{f: "West" for f in ["04", "08", "16", "30", "32", "35", "49", "56", "02", "06", "15", "41", "53"]}}


def usps_to_fips() -> dict[str, str]:
    a = json.loads(ARTICLES.read_text())
    return {v["usps"]: f for f, v in a["states"].items()}


def _num(x) -> float | None:
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- Indeed


def indeed(vdir: Path | None = None) -> dict:
    vdir = vdir or latest("indeed_hiring_lab")
    raw = vdir / "raw"
    fips = usps_to_fips()
    states: dict[str, list[tuple[str, float]]] = {}
    with (raw / "state_job_postings_us.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            st = fips.get(r["state"].upper())
            v = _num(r["indeed_job_postings_index"])
            if st and v is not None:
                states.setdefault(st, []).append((r["date"], v))
    metros: dict[str, dict] = {}
    with (raw / "metro_job_postings_us.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            v = _num(r["indeed_job_postings_index"])
            if v is None:
                continue
            m = metros.setdefault(r["cbsa_code"], {"title": r["metro"], "series": []})
            m["series"].append((r["date"], v))
    national = []
    with (raw / "aggregate_job_postings_US.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            v = _num(r.get("indeed_job_postings_index_SA"))
            if v is not None and r.get("variable", "total_postings").lower().startswith("total"):
                national.append((r["date"], v))
    for d in [states, {k: m["series"] for k, m in metros.items()}]:
        for s in d.values():
            s.sort()
    national.sort()
    return {"states": states, "metros": metros, "national": national, "vintage": vdir.name}


# --------------------------------------------------------------------------- SCE


def _rows(path: Path, sheet: str) -> list[tuple]:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return [tuple(r) for r in wb[sheet].iter_rows(values_only=True)]
    finally:
        wb.close()


def _yyyymm(x) -> str | None:
    s = str(x).split(".")[0] if x is not None else ""
    return f"{s[:4]}-{s[4:6]}" if re.fullmatch(r"\d{6}", s) else None


def sce(vdir: Path | None = None) -> dict:
    vdir = vdir or latest("nyfed_sce")
    raw = vdir / "raw"
    core = raw / "frbny-sce-data.xlsx"
    nat = {m: _num(r[1]) for r in _rows(core, "Home price expectations") if (m := _yyyymm(r[0]))}
    rows = _rows(core, "Home price expectations Demo")
    head = next(r for r in rows if r and any(isinstance(c, str) and c.startswith("Region ") for c in r))
    # first block only (one-year-ahead median expected change); the block ends at the second date column
    cols = {}
    for i, c in enumerate(head):
        if isinstance(c, str) and c.startswith("Region ") and c[7:] not in cols:
            cols[c[7:]] = i
    data_start = rows.index(head) + 1
    region = {k: {} for k in cols}
    for r in rows[data_start:]:
        m = _yyyymm(r[0])
        if not m:
            continue
        for k, i in cols.items():
            v = _num(r[i])
            if v is not None:
                region[k][m] = v
    hs = raw / "frbny_sce_housing_chartdata.xlsx"
    buy = {m[:4]: _num(r[2]) for r in _rows(hs, "Probability of Buying") if (m := _yyyymm(r[0]))}
    hpe = {m[:4]: _num(r[2]) for r in _rows(hs, "Home Price Expectations") if (m := _yyyymm(r[0]))}
    return {"national_monthly": nat, "region_monthly": region, "housing_annual": {"median_prob_buying_3y": buy, "median_home_price_change_1y": hpe},
            "vintage": vdir.name}


# --------------------------------------------------------------------------- Wikipedia


def wiki(vdir: Path | None = None) -> dict:
    vdir = vdir or latest("wikimedia_pageviews")
    man = json.loads((vdir / "manifest.json").read_text())
    out: dict[str, dict[str, int]] = {}
    groups: dict[str, list[str]] = {}
    for f in man["files"]:
        items = json.loads((vdir / "raw" / f["path"]).read_text()).get("items", [])
        key = f["group"] if not f["group"].startswith("topic:") else f"{f['group']}:{f['path'].split('__', 1)[1][:-5]}"
        groups.setdefault(f["group"], []).append(key)
        out[key] = {it["timestamp"][:4] + "-" + it["timestamp"][4:6]: int(it["views"]) for it in items}
    return {"series": out, "groups": groups, "missing": [m["group"] for m in man["missing"]], "vintage": vdir.name}


# --------------------------------------------------------------------------- Household Pulse

MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August", "September",
                                      "October", "November", "December"], 1)}


def pulse_dates(raw: Path) -> dict[str, tuple[str, str]]:
    """'week52' / 'cycle09' -> (collection start, end) ISO dates, from the HPS year pages."""
    from pipeline.sentiment.access import visible_text
    out = {}
    for p in sorted(raw.glob("tables.*.html")):
        v = visible_text(p.read_text(encoding="utf-8", errors="replace"))
        parts = re.split(r"(Week|Cycle) (\d+) Household Pulse Survey:", v)
        for kind, n, chunk in zip(parts[1::3], parts[2::3], parts[3::3]):
            i = chunk.find("taken during ")
            if i < 0:
                continue
            seg = chunk[i + 13:i + 13 + 60]  # "July 9 - July 14, 2020" or "August 19, 2020 – August 31, 2020"
            ds = [d for d in re.findall(r"([A-Z][a-z]+) (\d{1,2})(?:, (\d{4}))?", seg) if d[0] in MONTHS][:2]
            years = re.findall(r"\d{4}", seg)
            if len(ds) < 2 or not years:
                continue
            year = int(ds[1][2] or years[0])
            (ma, da, ya), (mb, db, yb) = ds
            end = dt.date(int(yb or year), MONTHS[mb], int(db))
            start = dt.date(int(ya) if ya else end.year - (MONTHS[ma] > MONTHS[mb]), MONTHS[ma], int(da))
            out.setdefault(f"{kind.lower()}{int(n):02d}", (start.isoformat(), end.isoformat()))
    return out


def _pulse_sheet(rows: list[tuple]) -> dict | None:
    """Yes / No counts of the payment-status group in the Total row, and the question wording."""
    hi = next((i for i, r in enumerate(rows) if r and r[0] == "Select characteristics"), None)
    if hi is None:
        return None
    head, sub = rows[hi], rows[hi + 1]
    grp = [i for i, c in enumerate(head) if isinstance(c, str) and ("payment status" in c or "caught up" in c)]
    if not grp:
        return None
    wording = "caught_up" if "caught up" in str(head[grp[0]]) else "paid_last_month"
    yes = next(i for i in grp if str(sub[i]).strip() == "Yes")
    no = next(i for i in grp if str(sub[i]).strip() == "No")
    tot = next((r for r in rows[hi + 2:] if r and str(r[0]).strip() == "Total"), None)
    if tot is None:
        return None
    y, n = _num(tot[yes]), _num(tot[no])
    return {"yes": y or 0.0, "no": n or 0.0, "wording": wording}


def pulse(vdir: Path | None = None) -> dict:
    import openpyxl
    vdir = vdir or latest("census_household_pulse")
    raw = vdir / "raw"
    dates = pulse_dates(raw)
    fips = usps_to_fips()
    rows = []
    for f in sorted(raw.glob("*_housing1[ab]_*.xlsx")):
        m = re.match(r"(\d{4})_(wk\d+|cycle\d+)_housing1([ab])_", f.name)
        year, period, ab = m.group(1), m.group(2), m.group(3)
        key = f"week{int(period[2:]):02d}" if period.startswith("wk") else f"cycle{int(period[5:]):02d}"
        wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
        for sh in wb.sheetnames:
            st = fips.get(sh) if sh != "US" else "US"
            if not st:
                continue  # metro sheets are not used
            got = _pulse_sheet([tuple(r) for r in wb[sh].iter_rows(max_row=12, values_only=True)])
            if got:
                rows.append({"period": f"{year}/{period}", "key": key, "dates": dates.get(key), "state": st,
                             "tenure": "owner_mortgage" if ab == "a" else "renter", **got})
        wb.close()
    return {"rows": rows, "vintage": vdir.name, "periods_without_dates": sorted({r["key"] for r in rows if not r["dates"]})}
