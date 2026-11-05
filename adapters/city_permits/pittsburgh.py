"""City of Pittsburgh — PLI building permit summaries (monthly archive), permit-level truth (W2, D-107).

Status: DROPPED FROM USE (D-299, Paul 2026-10-25). WPRDC is kept out: its site data-use agreement needs click-through
        acceptance and adds an indemnity clause. pipeline/city_permits.py refuses to load this adapter, the source is
        disabled in pipeline/sources.yaml, and Census BPS remains the Pittsburgh source. The parsing code stays only
        for its tests (tests/python/test_city_permits.py); no published result or score ever depended on it.

What:   The monthly spreadsheets of building permits issued by Pittsburgh's Department of Permits, Licenses and
        Inspections (WPRDC archive, 2013–April 2023; the .xlsx files only — the 2012 and some 2015–2016 files are .xls,
        which needs a reader the project does not ship). From each permit row only the issue date, the type of work,
        the type of structure and an ADU / conversion flag taken from the work description are kept. Owner and
        contractor names, addresses, parcel numbers and the description itself are dropped in `clean` and never
        written to the processed table (the raw files stay in the git-ignored outputs/city_permits/raw/).
Why:    Pittsburgh is Pennsylvania's largest city with an openly licensed permit source (Philadelphia's licence is
        pending terms); it gives new buildings by structure type, conversions and ADUs where Census BPS gives counts.
Source: WPRDC dataset city-of-pittsburgh-building-permit-summary. Licence: Creative Commons CCZero (CC0 1.0), from
        the dataset metadata. File list: pittsburgh_files.json (read from the dataset metadata 2026-10-17).
        Downloads use the resource download paths, which WPRDC's robots.txt allows (it disallows /api/ and
        /datastore/dump/), with its 10-second crawl delay.
Limits: only the structured layouts (June 2019 – April 2023) are parsed: the 2013 – May 2019 files are print
        report layouts without a type of structure or work column and are skipped (reported by `clean`). No unit count: one- and two-family structures count 1 and 2 homes; 3–4 and larger buildings and
        conversions into them carry permits but no units (units_added 0); the ADU and conversion flags rest on the
        description; the current PLI Permits dataset (2019 on, CC-BY) is only downloadable through paths robots.txt
        disallows, so it is not used.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import polars as pl

from adapters.city_permits import canonical, polite_sleep

CITY = {"id": "pittsburgh", "name": "Pittsburgh city", "state": "42", "place_fips": "4261000", "county_fips": "42003",
        "source_id": "city_permits_pittsburgh",
        "file_years": (2019, 2023)}  # the archive files listed in pittsburgh_files.json
FILES = Path(__file__).with_name("pittsburgh_files.json")
CRAWL_DELAY_S = 10
ADU_RE = re.compile(r"ACCESSORY DWELLING|\bADU\b")
NEW_RE = re.compile(r"\bNEW\b")
CONV_RE = re.compile(r"CHANGE (IN|OF) USE|CONVERT|CONVERSION")


def _norm(h) -> str:
    return re.sub(r"[^A-Z]", "", str(h or "").upper())


def fetch(raw_dir: Path, y0: int, y1: int) -> list[Path]:
    from pipeline.http import download
    out = []
    for f in json.loads(FILES.read_text())["files"]:
        p = raw_dir / f["url"].rsplit("/", 1)[1]
        if not p.exists():
            download(f["url"], p)
            polite_sleep(CRAWL_DELAY_S)
        out.append(p)
    return out


def _columns(header: tuple) -> dict | None:
    n = [_norm(h) for h in header]
    def find(pred):
        return next((i for i, h in enumerate(n) if pred(h)), None)
    cols = {"date": find(lambda h: "ISSUE" in h and "DATE" in h),
            "work": find(lambda h: h.startswith("TYPEOFWORK") or h in ("WORKTYPE",)),
            "structure": find(lambda h: "STRUCTURE" in h or h in ("OCCUPANCY", "USEGROUP")),
            "desc": find(lambda h: h in ("WORKDESCRIPTION", "WORKDESCRIPTIONS", "DESCRIPTION", "DESCRIPTIONOFWORK"))}
    return cols if cols["work"] is not None and cols["structure"] is not None else None


def _file_month(name: str) -> dt.date | None:
    """The month a file covers, from its name (used only for files without an issue-date column, mid-2019)."""
    m = re.search(r"(\d{1,2})\.(?:1\.)?(20\d\d)", name)
    return dt.date(int(m.group(2)), int(m.group(1)), 1) if m else None


def _date(v) -> dt.date | None:
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v or "").strip()
    for fmt in ("%Y/%m/%d", "%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return dt.datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    return None


def classify(work: str, structure: str, desc: str) -> dict | None:
    w, s, d = work.upper(), structure.upper(), desc.upper()
    if "RESIDENTIAL" not in s and not ADU_RE.search(d):
        return None
    struct = ("1" if "SINGLE" in s else "2" if "TWO" in s or "DUPLEX" in s else "3-4" if "THREE" in s or "FOUR" in s
              else "5+" if "MULTI" in s or "APART" in s else "unknown")
    if ADU_RE.search(d):
        wc = "new_building" if NEW_RE.search(w) else "addition" if "ADDITION" in w and "ALTERATION" not in w else "conversion"
        return {"work_class": wc, "structure": "adu", "adu_type": {"new_building": "detached", "addition": "attached"}.get(wc, "conversion"),
                "units_added": 1}
    if NEW_RE.search(w):
        return {"work_class": "new_building", "structure": struct, "adu_type": "none", "units_added": {"1": 1, "2": 2}.get(struct, 0)}
    if CONV_RE.search(d) and struct in ("2", "3-4", "5+"):
        return {"work_class": "conversion", "structure": struct, "adu_type": "none", "units_added": 1 if struct == "2" else 0}
    return None


def clean(raw_dir: Path, y0: int, y1: int) -> pl.DataFrame:
    import openpyxl
    rows, skipped = [], []
    for p in sorted(raw_dir.glob("*.xlsx")):
        ws = openpyxl.load_workbook(p, read_only=True, data_only=True).worksheets[0]
        it = ws.iter_rows(values_only=True)
        cols = None
        for _ in range(10):  # the header is in the first rows
            h = next(it, None)
            if h is None:
                break
            cols = _columns(h)
            if cols:
                break
        if not cols:
            skipped.append(p.name)
            continue
        month = _file_month(p.name) if cols["date"] is None else None
        if cols["date"] is None and month is None:
            skipped.append(p.name)
            continue
        for r in it:
            d = month or (_date(r[cols["date"]]) if len(r) > cols["date"] else None)
            if d is None or not (y0 <= d.year <= y1):
                continue
            c = classify(str(r[cols["work"]] or ""), str(r[cols["structure"]] or ""),
                         str(r[cols["desc"]] or "") if cols["desc"] is not None else "")
            if c:
                rows.append({**c, "issue_date": d, "permit_type": str(r[cols["work"]] or "").strip(), "status": "issued"})
    if skipped:
        print(f"pittsburgh: no recognisable header in {len(skipped)} files: {skipped[:5]}")
    return canonical(rows, CITY)
