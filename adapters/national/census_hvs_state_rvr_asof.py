"""Census Housing Vacancy Survey (CPS/HVS) — annual rental vacancy rates by state, AS PUBLISHED in each year's report.

What:   Annual Statistics Table 3, "Rental Vacancy Rates, by State: 1986 to {V}", one file per annual report V
        (2005-2025), kept exactly as posted in that report: every state's (and DC's) annual rental vacancy rate (percent)
        for 1986 ... V. Nothing here mixes reports. Where a report carries a revised column for a year (the series
        breaks marked "\\r", "r1", "r2", "r3": 1989, 1993, 2002), the revised column replaces the original for that year.
Why:    E-123 (D-160): lagged state rental vacancy as a baseline cycle driver; each back-test start year may use only the
        report public on its information date, not today's series.
Input:  annual{yy}/ann{yy}t3.txt (V2005-V2007, fixed-width text), ann{yy}t3.xls / ann{yy}t_3.xls (V2008-V2014, Excel 97;
        read by adapters/national/xls_biff8.py), ann{yy}t_3.xlsx (V2015-V2025).
Output: {state FIPS: {year: rate}} per report (not written to data/processed; E-123 keeps its signal under
        validation/experiments/e123/).
Source: https://www.census.gov/housing/hvs/files/annual{yy}/ (U.S. Census Bureau, Current Population Survey / Housing
        Vacancy Survey, Annual Statistics; public domain, 17 U.S.C. 105; keyless). Index: https://www.census.gov/housing/hvs/data/prevann.html.
Dates:  The pages give no release date. A report counts as public from the LATER of (a) 1 June of V + 1, a documented
        conservative date (HVS publishes the fourth quarter and the annual tables in late January to March of V + 1;
        the file and footnoted release dates seen are January-April), and (b) the 1st of the month after the file's own saved date where the
        file has one (xls "Last Saved", xlsx dcterms:modified) and after the release date its footnote states ("Source:
        ... Housing Vacancy Survey, March 24, 2026."; reports 2017 on): a file re-saved later counts only from then, so a
        report changed after its first posting is never used before the change. The text files (V2005-V2007) carry no date.
"""

from __future__ import annotations

import datetime as dt
import re
import zipfile
from pathlib import Path

from adapters.national import xls_biff8

BASE = "https://www.census.gov/housing/hvs/files/"
VINTAGES = tuple(range(2005, 2026))
CONSERVATIVE_MONTH = 6
STATE_NAMES = {
    "01": "Alabama", "02": "Alaska", "04": "Arizona", "05": "Arkansas", "06": "California", "08": "Colorado",
    "09": "Connecticut", "10": "Delaware", "11": "District of Columbia", "12": "Florida", "13": "Georgia",
    "15": "Hawaii", "16": "Idaho", "17": "Illinois", "18": "Indiana", "19": "Iowa", "20": "Kansas",
    "21": "Kentucky", "22": "Louisiana", "23": "Maine", "24": "Maryland", "25": "Massachusetts",
    "26": "Michigan", "27": "Minnesota", "28": "Mississippi", "29": "Missouri", "30": "Montana",
    "31": "Nebraska", "32": "Nevada", "33": "New Hampshire", "34": "New Jersey", "35": "New Mexico",
    "36": "New York", "37": "North Carolina", "38": "North Dakota", "39": "Ohio", "40": "Oklahoma",
    "41": "Oregon", "42": "Pennsylvania", "44": "Rhode Island", "45": "South Carolina", "46": "South Dakota",
    "47": "Tennessee", "48": "Texas", "49": "Utah", "50": "Vermont", "51": "Virginia", "53": "Washington",
    "54": "West Virginia", "55": "Wisconsin", "56": "Wyoming",
}
_KEY = {re.sub(r"[^a-z]", "", n.lower()): f for f, n in STATE_NAMES.items()}
_YEAR = re.compile(r"^\s*((?:19|20)\d\d)\s*(\\r\d?|r\d?)?\s*\*?\s*$")  # "2025*": footnoted (October 2025 not collected)
_SOURCE = re.compile(r"Housing Vacancy Survey,\s*([A-Z][a-z]+ \d{1,2}, \d{4})")


def file_name(v: int) -> str:
    yy = f"{v % 100:02d}"
    if v <= 2007:
        return f"ann{yy}t3.txt"
    if v <= 2009:
        return f"ann{yy}t3.xls"
    if v <= 2014:
        return f"ann{yy}t_3.xls"
    return f"ann{yy}t_3.xlsx"


def url(v: int) -> str:
    if v not in VINTAGES:
        raise ValueError(f"no annual report {v} (have {VINTAGES[0]}-{VINTAGES[-1]})")
    return f"{BASE}annual{v % 100:02d}/{file_name(v)}"


def file_date(path: Path) -> dt.date | None:
    """The file's own saved date, where its format carries one."""
    p = Path(path)
    if p.suffix == ".xls":
        t = xls_biff8.last_saved(p)
        return t.date() if t else None
    if p.suffix == ".xlsx":
        with zipfile.ZipFile(p) as z:
            m = re.search(r"<dcterms:modified[^>]*>([0-9-]{10})", z.read("docProps/core.xml").decode("utf-8", "replace"))
        return dt.date.fromisoformat(m.group(1)) if m else None
    return None


def public_date(v: int, saved: dt.date | None, source: dt.date | None = None) -> dt.date:
    """The later of 1 June of V + 1 and the 1st of the month after the file's saved date and its stated source date."""
    d = dt.date(v + 1, CONSERVATIVE_MONTH, 1)
    for x in (saved, source):
        if x is not None:
            d = max(d, dt.date(x.year + (x.month == 12), x.month % 12 + 1, 1))
    return d


def _grid(path: Path) -> list[list]:
    """Rows of cell values (numbers or text) in column order."""
    p = Path(path)
    if p.suffix == ".txt":
        rows = []
        for line in p.read_text(encoding="latin-1").splitlines():
            m = re.match(r"^(\S.*?)\.+\s+(.*)$", line)
            if m:
                rows.append([m.group(1), *m.group(2).split()])
            elif line.strip():
                rows.append(line.split())
        return rows
    if p.suffix == ".xls":
        cells = next(iter(xls_biff8.read(p).values()))
        n_r, n_c = max(r for r, _ in cells) + 1, max(c for _, c in cells) + 1
        return [[cells.get((r, c)) for c in range(n_c)] for r in range(n_r)]
    import openpyxl
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    return [list(r) for r in wb[wb.sheetnames[0]].iter_rows(values_only=True)]


def _year(c) -> tuple[int, bool] | None:
    if isinstance(c, (int, float)) and not isinstance(c, bool) and float(c).is_integer() and 1980 <= c <= 2035:
        return int(c), False
    if isinstance(c, str):
        m = _YEAR.match(c)
        if m:
            return int(m.group(1)), bool(m.group(2))
    return None


def _num(c) -> float | None:
    if isinstance(c, (int, float)) and not isinstance(c, bool):
        return float(c)
    if isinstance(c, str):
        try:
            return float(c.strip())
        except ValueError:
            return None
    return None


def clean(raw_dir: Path, v: int) -> dict:
    """{"rates": {fips: {year: rate}}, "revised_years": [...], "last_year": V, "source_date": date | None} for annual report V."""
    rows = _grid(Path(raw_dir) / file_name(v))
    txt = file_name(v).endswith(".txt")
    head: list = []
    rates: dict[str, dict[int, float]] = {}
    revised: set[int] = set()
    source = None
    for r in rows:
        for c in r:
            if isinstance(c, str) and (m := _SOURCE.search(c)):
                source = dt.datetime.strptime(m.group(1), "%B %d, %Y").date()
        vals = [c for c in r if c not in (None, "")]
        if not vals:
            continue
        ys = [_year(c) for c in vals]
        if all(ys):
            # a header row: txt tokens are in order; spreadsheet years keep their column position
            head = ys if txt else [(_year(c) if c not in (None, "") else None) for c in r]
            continue
        if not head or not isinstance(r[0], str):
            continue
        f = _KEY.get(re.sub(r"[^a-z]", "", r[0].lower()))
        if f is None:
            continue
        pairs = zip(head, r[1:]) if txt else zip(head[1:], r[1:])
        for y, c in pairs:
            x = _num(c)
            if y is None or x is None:
                continue
            yr, rev = y
            if rev:
                revised.add(yr)
            d = rates.setdefault(f, {})
            if rev or yr not in d:  # the revised column replaces the original
                d[yr] = x
    if len(rates) != 51:
        raise ValueError(f"report {v}: {len(rates)} states and DC found, want 51")
    for f, d in rates.items():
        if max(d) != v or min(d) != 1986 or any(y not in d for y in range(1986, v + 1)):
            raise ValueError(f"report {v}: state {f} years {min(d)}-{max(d)}, {len(d)} values; want 1986-{v} complete")
        if any(not 0 < x < 40 for x in d.values()):
            raise ValueError(f"report {v}: state {f} has a rate outside 0-40%")
    return {"rates": rates, "revised_years": sorted(revised), "last_year": v, "source_date": source}
