"""PNNL-33270 — IECC 2021 climate zone for every county.

What:   Each county's IECC 2021 climate zone (0-8 number plus moisture regime
        A/B/C) and Building America zone name, as published by DOE's Pacific
        Northwest National Laboratory.
Why:    Climate zone sets the energy-code envelope requirements (insulation,
        glazing) that drive per-square-foot construction cost in the cost model.
Input:  The report PDF (the county table is in an appendix, two tables per
        page). Parsed in pure Python with pypdf from text positions: State |
        County | Building America zone | IECC zone | moisture. When the PDF is
        absent, a pre-extracted `climate_zone_rows.json` (list of dicts with
        state, county, ba_zone, iecc_zone, moisture) in the raw dir is read.
Output: table `climate_zone_county`, one row per Census county of the 50 states
        and DC (geoid, state_abbr, county_name, iecc_zone, moisture, ba_zone,
        row_repaired, zone_source). Puerto Rico is not in the report. Where a cell shows a
        change ("7→6", "NONE→A") the 2021 value, after the arrow, is kept.
        Zones 7-8 have no moisture letter (moisture is null). The report has
        typos (a repeated county, a misspelt name, county names in the moisture
        column for 11 rows, 7 counties absent, filled from the IECC 2021
        county table and marked by zone_source): see `limitations` in sources.yaml;
        `row_repaired` marks rows placed by pairing one unplaced report row with
        the one unplaced Census county in its state, or inherited (Fairfax city).
Source: Antonopoulos et al., "Guide to Determining Climate Zones by County:
        Building America and IECC 2021 Updates", PNNL-33270, Sept 2022,
        https://www.osti.gov/servlets/purl/1893981 (work funded by the U.S.
        Department of Energy; the report carries only the standard DOE
        disclaimer, no copyright notice).
Join:   The report has no FIPS codes. Counties are joined to the Census
        Gazetteer (cached by census_gazetteer_counties) on state + normalised
        name. Where the report uses a pre-2015 Alaska area that Census has
        since split or renamed, ALASKA_AREAS maps it to the current areas.
        Connecticut: the report gives the former counties; every CT planning
        region takes the state-wide zone 5A (all eight counties are 5A).
"""

from __future__ import annotations

import json
import re
import unicodedata
import zipfile
from pathlib import Path

import polars as pl

TABLE = "climate_zone_county"
PDF = "pnnl33270_county_climate_zones.pdf"
ROWS_JSON = "climate_zone_rows.json"
GAZETTEER_ZIP = "{v}_Gaz_counties_national.zip"
GAZETTEER_DIR = "census_gazetteer_counties"

# Column offsets (points) from the table's "State" header, per half page.
_COUNTY, _BA, _ZONE, _MOIST = 25, 90, 145, 195
_BODY_TOP = 690  # y above this is the header/title; below ~60 is the footer
_BODY_BOTTOM = 60

# Renames since the report's county list was fixed (Shannon County, SD became Oglala Lakota in 2015).
NAME_ALIASES = {("SD", "shannon"): "oglalalakota"}
# The report omits Fairfax city, VA (51600), an independent city enclosed by Fairfax County (51059).
INHERIT = {"51600": "51059"}
# Counties absent from the report (no predecessor county: rows missing from the appendix). Zones from the
# 2021 IECC itself, Table R301.1 (residential; same assignments as C301.1), read 2026-10-15 at
# https://codes.iccsafe.org/content/IECC2021P2/chapter-3-re-general-requirements. Flagged zone_source.
IECC_TABLE_FILLS = {
    "05075": (3, "A"),  # AR Lawrence
    "05077": (3, "A"),  # AR Lee
    "08125": (5, "B"),  # CO Yuma
    "16001": (5, "B"),  # ID Ada
    "17135": (4, "A"),  # IL Montgomery
    "28101": (3, "A"),  # MS Newton
    "36123": (5, "A"),  # NY Yates
}
# Alaska areas in the report that Census has since split or renamed (2015-2020).
ALASKA_AREAS = {
    "wadehampton": ["Kusilvak"],
    "valdez-cordova": ["Chugach", "Copper River"],
    "princeofwales-outerketchikan": ["Prince of Wales-Hyder", "Ketchikan Gateway"],
    "skagway-hoonah-angoon": ["Skagway", "Hoonah-Angoon"],
    "wrangell-petersburg": ["Wrangell", "Petersburg"],
}

def files(source: dict) -> list[tuple[str, str]]:
    return [(source["fetch"]["url"], PDF)]


def _tidy(text: str) -> str:
    text = re.sub(r"\s+", " ", text.replace("\xa0", " ").replace("\uf0e0", "\u2192")).strip()  # U+F0E0: arrow glyph in some cells
    return re.sub(r"\s*[-\u2010]\s*", "-", text)  # ASCII hyphen; re-joins names wrapped at a hyphen


def _read_pdf_rows(pdf_path: Path) -> list[dict]:
    from pypdf import PdfReader

    rows: list[dict] = []
    current = ""  # state of the table being read: the report prints a state-name heading, then the rows
    for page in PdfReader(str(pdf_path)).pages:
        frags: list[tuple[float, float, str]] = []

        def visit(text, cm, tm, font_dict, font_size):
            if text.strip():
                frags.append((tm[4], tm[5], text))

        page.extract_text(visitor_text=visit)
        headers = sorted(x for x, y, t in frags if t.strip() == "State" and y > _BODY_TOP - 5)
        if not headers:
            continue
        for base in headers:
            lo = base - 10
            hi = next((h - 10 for h in headers if h > base), 10_000)
            half = [(x - base, y, t) for x, y, t in frags if lo <= x < hi and _BODY_BOTTOM < y < _BODY_TOP]
            anchors = sorted(((y, t.strip()) for x, y, t in half if x < 10 and re.fullmatch(r"[A-Z]{2}", t.strip())), reverse=True)
            if not anchors:
                continue
            # State-name headings (e.g. "NEW JERSEY") sit in the State column: drop their whole line.
            # A heading's next row gives the state for every row until the next heading, which also
            # absorbs the report's typo of labelling nine Iowa rows "IN".
            heading_y = [y for x, y, t in half if x < 10 and len(t.strip()) > 2 and t.strip().replace(" ", "").isupper()]
            half = [f for f in half if not any(abs(f[1] - hy) < 3 for hy in heading_y)]
            cells: list[dict[str, list]] = [{"c": [], "b": [], "z": [], "m": []} for _ in anchors]
            for x, y, t in half:
                if x < _COUNTY - 15:
                    continue
                i = min(range(len(anchors)), key=lambda k: abs(anchors[k][0] - y))
                col = "c" if x < _BA else "b" if x < _ZONE else "z" if x < _MOIST else "m"
                cells[i][col].append((-round(y), x, t))
            prev_y = _BODY_TOP
            for (ay, label), cell in zip(anchors, cells):
                if any(ay < hy < prev_y for hy in heading_y) or not current:
                    current = label
                prev_y = ay
                join = {k: _tidy(" ".join(t for _, _, t in sorted(v))) for k, v in cell.items()}
                rows.append({"state": current, "county": join["c"], "ba_zone": join["b"], "iecc_zone": join["z"], "moisture": join["m"]})
    return rows


def _final(value: str) -> str:
    """Report cells like '7→6' or 'NONE→A' show old→2021: keep the 2021 value."""
    return value.split("→")[-1].strip()


def _norm(name: str) -> str:
    """Comparison key: ASCII, lower case, suffix words (County, Parish, ...) and punctuation dropped."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\(ca\)|\(city\)|\(independent city\)", " ", s)
    s = re.sub(r"\b(county|parish|borough|census area|municipality|city and borough|city)\b", " ", s)
    s = s.replace("saint ", "st ").replace("st.", "st ").replace("\u2010", "-")
    return re.sub(r"[^a-z0-9-]", "", s)  # spaces dropped too: "LaSalle" vs "La Salle"


def _gazetteer(raw_dir: Path, source: dict) -> pl.DataFrame:
    zip_path = raw_dir.parent / GAZETTEER_DIR / GAZETTEER_ZIP.format(v=source["fetch"].get("gazetteer_vintage", 2024))
    if not zip_path.exists():
        zip_path = raw_dir / GAZETTEER_ZIP.format(v=source["fetch"].get("gazetteer_vintage", 2024))
    with zipfile.ZipFile(zip_path) as z:
        member = next(n for n in z.namelist() if n.endswith(".txt"))
        text = z.read(member).decode("utf-8-sig")
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    df = pl.read_csv("\n".join(lines).encode(), separator="\t", infer_schema=False)
    df = df.rename({c: c.strip() for c in df.columns})
    return df.select(pl.col("GEOID").alias("geoid"), pl.col("USPS").alias("state_abbr"), pl.col("NAME").alias("county_name"))


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    pdf = raw_dir / PDF
    rows = _read_pdf_rows(pdf) if pdf.exists() else json.loads((raw_dir / ROWS_JSON).read_text())
    gaz = _gazetteer(raw_dir, source)
    index: dict[tuple[str, str], list[str]] = {}
    for g in gaz.iter_rows(named=True):
        # Virginia (and MD, MO) independent cities share names with counties: "Richmond city" vs "Richmond County".
        city = "|city" if g["county_name"].endswith(" city") else ""
        index.setdefault((g["state_abbr"], _norm(g["county_name"]) + city), []).append(g["geoid"])
    ct = gaz.filter(pl.col("state_abbr") == "CT")["geoid"].to_list()

    out: dict[str, dict] = {}
    repaired: set[str] = set()
    leftover: dict[str, list[dict]] = {}  # report rows whose name matched no Census county, by state
    for r in rows:
        st, county = r["state"], _norm(r["county"])
        county = NAME_ALIASES.get((st, county), county)
        if "(city)" in r["county"].lower() and (st, county + "|city") in index:
            county += "|city"  # else Carson City: Census lists it without the "city" tag
        iecc = _final(str(r["iecc_zone"]))
        if not iecc.isdigit():
            continue
        moist = _final(r["moisture"])
        rec = {"iecc_zone": int(iecc), "moisture": moist if moist in ("A", "B", "C") else None, "ba_zone": _final(r["ba_zone"])}
        names = [_norm(n) for n in ALASKA_AREAS[county]] if st == "AK" and county in ALASKA_AREAS else [county]
        geoids = [g for n in names for g in index.get((st, n), [])]
        if st == "CT":
            geoids = ct  # all CT county-equivalents are 5A
        if not geoids or (len(geoids) == 1 and geoids[0] in out and st != "CT"):
            leftover.setdefault(st, []).append(rec)  # unknown name, or a repeat of a county already read
            continue
        for g in geoids:
            out[g] = rec
    # The report has a few typos (a repeated county or a misspelt name where one county is otherwise
    # missing). Where one unplaced row and one unplaced Census county remain in a state, pair them.
    for st, recs in leftover.items():
        free = [g["geoid"] for g in gaz.filter(pl.col("state_abbr") == st).iter_rows(named=True) if g["geoid"] not in out]
        if len(recs) == 1 and len(free) == 1:
            out[free[0]] = recs[0]
            repaired.add(free[0])
    for city, county in INHERIT.items():
        if city not in out and county in out:
            out[city] = out[county]
            repaired.add(city)
    filled = set()
    for g, (zone, moist) in IECC_TABLE_FILLS.items():
        if g not in out:
            out[g] = {"iecc_zone": zone, "moisture": moist, "ba_zone": None}
            filled.add(g)
    df = gaz.join(
        pl.DataFrame([{"geoid": g, **v} for g, v in out.items()], schema={"geoid": pl.String, "iecc_zone": pl.Int8, "moisture": pl.String, "ba_zone": pl.String}),
        on="geoid", how="left",
    )
    return (
        df.filter(pl.col("state_abbr") != "PR")  # the report covers the 50 states and DC
        .with_columns(row_repaired=pl.col("geoid").is_in(list(repaired)),
                      zone_source=pl.when(pl.col("geoid").is_in(list(filled))).then(pl.lit("IECC 2021 Table R301.1"))
                      .when(pl.col("iecc_zone").is_not_null()).then(pl.lit("PNNL-33270")))
        .sort("geoid")
    )
