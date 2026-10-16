"""HUD manufactured-home wind and roof-load zones, by county (24 CFR 3280.305).

What:   For every county: the HUD Wind Zone (1, 2 or 3), the HUD Roof Load Zone
        (South, Middle or North), and whether it lies in Florida's
        High-Velocity Hurricane Zone (Broward, Miami-Dade).
Why:    The wind and snow tiers of the construction-cost and insurance models
        start from these federal design zones (a floor that other hazard data
        can raise). The zones are set by regulation, so each assignment can be
        read back to a paragraph of the CFR.
Input:  The text of 24 CFR 3280.305 from the eCFR API (one request). The county
        lists in paragraphs (c)(2)(ii)-(iii) (wind) and (c)(3)(i)(A)-(B) (roof)
        are read out of that text; no county list is typed into this module.
        The rendered-HTML and the versioner-XML forms of the section both parse
        (tags are reduced to paragraph and table-cell breaks first).
Output: table `hud_zones_county`, one row per Census county (and Puerto Rico
        municipio): geoid, state_abbr, county_name, hud_wind_zone, hud_roof_zone,
        hvhz, hud_zone_note.
Source: 24 CFR 3280.305(c), a federal regulation (public domain, 17 U.S.C. 105),
        via https://www.ecfr.gov/api/ (eCFR).
Join:   The regulation names counties, Louisiana parishes and Virginia cities
        in plain text. They are joined to the Census Gazetteer (cached by
        census_gazetteer_counties) on state + normalised name. Spelling
        differences are in NAME_FIXES. Any listed name that matches no Census
        area makes clean() stop with the list, so a change in the regulation's
        text is never skipped silently.
Limits: Wind zones use the 1988 ASCE 7 basis. Alaska's Zone III is defined by
        a 90 mph isotach line, not a county list, so Alaska wind zone is left
        null (see hud_zone_note); the model marks Alaska a special wind region,
        local determination (D-055).
"""

from __future__ import annotations

import html
import re
import unicodedata
import zipfile
from pathlib import Path

import polars as pl

TABLE = "hud_zones_county"
SECTION_FILE = "ecfr_24cfr3280_305.html"
GAZETTEER_ZIP = "{v}_Gaz_counties_national.zip"
GAZETTEER_DIR = "census_gazetteer_counties"
ECFR = "https://www.ecfr.gov/api/renderer/v1/content/enhanced/{date}/title-24?part=3280&section=3280.305"

# Florida High-Velocity Hurricane Zone: Broward and Miami-Dade counties, countywide; Monroe is not included
# (human-checked by Paul, 2026-10-15; FBC 8th ed. effective Dec 31, 2023).
# Florida Building Code, Building, 8th ed. (2023), Section 202 (definition of "High-Velocity Hurricane Zone");
# wind loads for the zone are in Section 1620 (assigns one wind speed per risk category to each of the two counties).
HVHZ_GEOIDS = {"12011", "12086"}

# Spellings in the regulation that differ from Census names beyond case, spaces and punctuation
# (so "La Fourche" = Lafourche and "LaFayette" = Lafayette need no entry).
NAME_FIXES = {
    "dade": "Miami-Dade",  # renamed 1997
    "princess anne": "Virginia Beach",  # Princess Anne County merged into Virginia Beach city in 1963
    "vermillion": "Vermilion",  # Vermilion Parish, LA
    "terrabonne": "Terrebonne",  # Terrebonne Parish, LA
    "chisapo": "Chisago",  # Chisago County, MN (roof table)
    "cheyboygan": "Cheboygan",  # Cheboygan County, MI (roof table)
}

STATE_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
    "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA",
    "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA", "Kansas": "KS",
    "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA",
    "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO", "Montana": "MT",
    "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM",
    "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK",
    "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY", "Puerto Rico": "PR",
}


def files(source: dict) -> list[tuple[str, str]]:
    return [(ECFR.format(date=source["fetch"]["date"]), SECTION_FILE)]


def _text(markup: str) -> str:
    """Section markup (eCFR HTML or XML) -> text: paragraphs/rows on lines, table cells tab-separated."""
    s = markup.replace("\n", " ")
    s = re.sub(r"(?i)</(p|tr|div|h\d|head|extract)>", "\n", s)
    s = re.sub(r"(?i)</(td|th)>", "\t", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    return "\n".join(re.sub(r" +", " ", ln).strip(" ") for ln in s.split("\n"))


def _window(text: str, start: str, end: str) -> str:
    """Text from the first match of regex `start` to the next match of regex `end`."""
    a = re.search(start, text)
    b = re.compile(end).search(text, a.end())
    return text[a.start() : b.start()]


def _items(body: str) -> tuple[list[str], str]:
    """'Parishes of A, B, and C.' -> (['A', 'B', 'C'], 'parish'); kind is 'city' for 'Cities of'."""
    kind = ""
    m = re.match(r"(Parishes|Cities) of ", body)
    if m:
        kind = "city" if m.group(1) == "Cities" else "parish"
        body = body[m.end():]
    parts = re.split(r",\s*(?:and\s+)?|\s+and\s+", body.strip().rstrip("."))
    return [p.strip() for p in parts if p.strip()], kind


def parse_zones(markup: str) -> dict:
    """Read the zone lists out of the section text.

    Returns {"wind2": [(state, name, kind)], "wind3": [...], "wind3_states": [state], "wind2_all_fl": bool,
             "alaska_coastal": bool, "roof": {"North": [(state, name|None)], "Middle": [...]}}.
    A name of None means every county in the state.
    """
    t = _text(markup)

    def state_lines(block: str) -> list[tuple[str, str]]:
        out = []
        for ln in block.split("\n"):
            m = re.match(r"([A-Z][A-Za-z ]+?):\s+(.+)$", ln)
            if m and m.group(1) in STATE_ABBR:
                out.append((m.group(1), m.group(2)))
        return out

    wind2_block = _window(t, r"within Wind Zone II of the Basic Wind Zone Map", r"\(iii\)\s*Wind Zone III")
    wind3_block = _window(t, r"\(iii\)\s*Wind Zone III", r"\(iv\)\s*Consideration")
    zones: dict = {"wind2": [], "wind3": [], "wind3_states": [], "wind2_all_fl": False, "roof": {"North": [], "Middle": []}}
    for state, body in state_lines(wind2_block):
        if body.startswith("All counties"):
            zones["wind2_all_fl"] = state == "Florida"  # "All counties except those ... within Wind Zone III"
            continue
        names, kind = _items(body)
        zones["wind2"] += [(state, n, kind) for n in names]
    for state, body in state_lines(wind3_block):
        names, kind = _items(body)
        zones["wind3"] += [(state, n, kind) for n in names]
    # (A) States and Territories: whole states/territories and Alaska's isotach-defined coast.
    states_para = next(ln for ln in wind3_block.split("\n") if "States and Territories" in ln)
    zones["wind3_states"] = [s for s in STATE_ABBR if re.search(rf"entire State of {s}\b", states_para) or (s == "Puerto Rico" and s in states_para)]
    zones["alaska_coastal"] = bool(re.search(r"coastal regions of Alaska", states_para))

    north = _window(t, r"North Roof Load Zone\.", r"Middle Roof Load Zone\.")
    for ln in north.split("\n"):
        m = re.match(r"([A-Z][A-Za-z ]+?)\s*[—-]\s*(.+)$", ln)
        if m and m.group(1) in STATE_ABBR:
            names = [None] if m.group(2).lower().startswith("all counties") else _items(m.group(2))[0]
            zones["roof"]["North"] += [(m.group(1), n) for n in names]
    middle = _window(t, r"Middle Roof Load Zone\.", r"South Roof Load Zone\.")
    state = None
    for ln in middle.split("\n"):
        cells = [c.strip() for c in ln.split("\t")]
        if len(cells) < 2:
            continue
        if cells[0] in STATE_ABBR:
            state = cells[0]
        elif cells[0]:
            continue
        for c in cells[1:]:
            if c and state:
                zones["roof"]["Middle"].append((state, None if c.lower().startswith("all counties") else c))
    return zones


def _key(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(county|parish|borough|census area|municipality|city and borough|city)\b", " ", s)
    s = s.replace("saint ", "st ").replace("st.", "st ")
    return re.sub(r"[^a-z0-9]", "", s)  # spaces dropped: "La Fourche" = "Lafourche"


def _gazetteer(raw_dir: Path, source: dict) -> pl.DataFrame:
    name = GAZETTEER_ZIP.format(v=source["fetch"].get("gazetteer_vintage", 2024))
    zip_path = raw_dir.parent / GAZETTEER_DIR / name
    if not zip_path.exists():
        zip_path = raw_dir / name
    with zipfile.ZipFile(zip_path) as z:
        text = z.read(next(n for n in z.namelist() if n.endswith(".txt"))).decode("utf-8-sig")
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    df = pl.read_csv("\n".join(lines).encode(), separator="\t", infer_schema=False)
    df = df.rename({c: c.strip() for c in df.columns})
    return df.select(pl.col("GEOID").alias("geoid"), pl.col("USPS").alias("state_abbr"), pl.col("NAME").alias("county_name"))


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    zones = parse_zones((raw_dir / SECTION_FILE).read_text(encoding="utf-8"))
    gaz = _gazetteer(raw_dir, source)
    by_name: dict[tuple[str, str], list[tuple[str, bool]]] = {}
    for g in gaz.iter_rows(named=True):
        by_name.setdefault((g["state_abbr"], _key(g["county_name"])), []).append((g["geoid"], g["county_name"].endswith(" city")))
    state_geoids: dict[str, list[str]] = {}
    for g in gaz.iter_rows(named=True):
        state_geoids.setdefault(g["state_abbr"], []).append(g["geoid"])

    missing: list[str] = []

    def find(state: str, name: str, kind: str = "") -> list[str]:
        key = _key(NAME_FIXES.get(name.lower(), name))
        hits = by_name.get((STATE_ABBR[state], key), [])
        # Virginia/Maryland/Missouri independent cities share names with counties: "Cities of ..." means the city.
        pick = [g for g, is_city in hits if is_city] if kind == "city" else [g for g, is_city in hits if not is_city] or [g for g, _ in hits]
        if not pick:
            missing.append(f"{state}: {name}")
        return pick

    wind: dict[str, int] = {}
    if zones["wind2_all_fl"]:
        wind.update({g: 2 for g in state_geoids["FL"]})
    for state, name, kind in zones["wind2"]:
        wind.update({g: 2 for g in find(state, name, kind)})
    for state, name, kind in zones["wind3"]:
        wind.update({g: 3 for g in find(state, name, kind)})
    for state in zones["wind3_states"]:
        wind.update({g: 3 for g in state_geoids[STATE_ABBR[state]]})

    roof: dict[str, str] = {}
    for zone in ("Middle", "North"):
        for state, name in zones["roof"][zone]:
            for g in (state_geoids[STATE_ABBR[state]] if name is None else find(state, name)):
                roof[g] = zone
    if missing:
        raise ValueError("24 CFR 3280.305 names not found among Census counties: " + "; ".join(sorted(set(missing))))

    ak_note = "Alaska Wind Zone III covers coastal regions by the 90 mph isotach (24 CFR 3280.305(c)(2)(iii)(A)); not county-listed; treated as a special wind region, local determination (D-055)."
    return (
        gaz.with_columns(
            hud_wind_zone=pl.col("geoid").replace_strict(wind, default=1, return_dtype=pl.Int8),
            hud_roof_zone=pl.col("geoid").replace_strict(roof, default="South", return_dtype=pl.String),
            hvhz=pl.col("geoid").is_in(sorted(HVHZ_GEOIDS)),
        )
        .with_columns(
            hud_wind_zone=pl.when((pl.col("state_abbr") == "AK") & pl.lit(zones["alaska_coastal"])).then(None).otherwise(pl.col("hud_wind_zone")),
        )
        .with_columns(hud_zone_note=pl.when(pl.col("state_abbr") == "AK").then(pl.lit(ak_note)))
        .sort("geoid")
    )
