"""American Community Survey 5-year — housing tables from the older sequence-based Summary File (real-time vintages).

What:   The same columns as `acs5_housing` (see census_acs.COLUMNS) for one earlier 5-year vintage (2009–2020
        releases use sequence files; 2021 on use the table-based files read by census_acs). Rows for states,
        counties and places (summary levels 040, 050, 160) of the states listed in fetch.states. Cell positions
        come from the vintage's own sequence/table lookup file, and every line label is checked against the
        expected meaning, so a renumbered table fails loudly instead of shifting columns.
Why:    Retrocasts run "as of" a past date (docs/TUNING-PROGRAM.md Stage C; D-063, D-072): the ACS release that was
        public at that date, not today's, sets the housing stock, rents and values. Places feed city-level runs.
Input:  ACS_5yr_Seq_Table_Number_Lookup.txt; per state g{v}5{st}.csv (geography) and {v}5{st}{seq}000.zip.
Output: table `acs5_housing` (same schema as census_acs, plus summary_level 160 rows), written only into a
        retrocast's as-of data folder (pipeline.retrocast), never into data/processed.
Source: https://www2.census.gov/programs-surveys/acs/summary_file/ (public domain).
Note:   Newest-homes columns: B25034/B25107 line 2 is "built YYYY or later", YYYY from the release's lookup file
        (2005 in the 2011 release, 2010 in 2012–2014, 2014 in 2015–2020),
        not "2020 or later"; the column keeps its name so the model reads it unchanged (the as-of manifest records the year). The other year-built bands
        (B25034 lines 3–10) mean different years in each vintage, so only the lines in LABELS are kept; the rest
        are left empty rather than mislabelled.
"""

from __future__ import annotations

import csv
import re
import io
import zipfile
from pathlib import Path

import polars as pl

from adapters.national.census_acs import COLUMNS

TABLE = "acs5_housing"
BASE = "https://www2.census.gov/programs-surveys/acs/summary_file/"
LOOKUP = "ACS_5yr_Seq_Table_Number_Lookup.txt"
# Releases whose lookup file sits elsewhere (saved under LOOKUP all the same): the 2007–2011 release (E-071, Houston
# 2013 retrocast) keeps it under documentation/5_year/user_tools/ with other header names (HEADER_ALIASES).
LOOKUP_PATHS = {2011: "documentation/5_year/user_tools/Sequence_Number_and_Table_Number_Lookup.txt"}
HEADER_ALIASES = {"seq": "Sequence Number", "Line Number Decimal M Lines": "Line Number", "position": "Start Position", "Long Table Title": "Table Title"}
# Lines whose number differs between releases, found by their label: B25034's oldest band is line 11 from the
# 2012 release on and line 10 in the 2011 release (one band fewer: "Built 2005 or later" is its newest).
FIND_BY_LABEL = {("b25034", "011")}
KEEP_LEVELS = {"040", "050", "160"}
STATE_DIRS = {
    "01": ("Alabama", "al"), "02": ("Alaska", "ak"), "04": ("Arizona", "az"), "05": ("Arkansas", "ar"), "06": ("California", "ca"),
    "08": ("Colorado", "co"), "09": ("Connecticut", "ct"), "10": ("Delaware", "de"), "11": ("DistrictOfColumbia", "dc"),
    "12": ("Florida", "fl"), "13": ("Georgia", "ga"), "15": ("Hawaii", "hi"), "16": ("Idaho", "id"), "17": ("Illinois", "il"),
    "18": ("Indiana", "in"), "19": ("Iowa", "ia"), "20": ("Kansas", "ks"), "21": ("Kentucky", "ky"), "22": ("Louisiana", "la"),
    "23": ("Maine", "me"), "24": ("Maryland", "md"), "25": ("Massachusetts", "ma"), "26": ("Michigan", "mi"), "27": ("Minnesota", "mn"),
    "28": ("Mississippi", "ms"), "29": ("Missouri", "mo"), "30": ("Montana", "mt"), "31": ("Nebraska", "ne"), "32": ("Nevada", "nv"),
    "33": ("NewHampshire", "nh"), "34": ("NewJersey", "nj"), "35": ("NewMexico", "nm"), "36": ("NewYork", "ny"),
    "37": ("NorthCarolina", "nc"), "38": ("NorthDakota", "nd"), "39": ("Ohio", "oh"), "40": ("Oklahoma", "ok"), "41": ("Oregon", "or"),
    "42": ("Pennsylvania", "pa"), "44": ("RhodeIsland", "ri"), "45": ("SouthCarolina", "sc"), "46": ("SouthDakota", "sd"),
    "47": ("Tennessee", "tn"), "48": ("Texas", "tx"), "49": ("Utah", "ut"), "50": ("Vermont", "vt"), "51": ("Virginia", "va"),
    "53": ("Washington", "wa"), "54": ("WestVirginia", "wv"), "55": ("Wisconsin", "wi"), "56": ("Wyoming", "wy"),
}
# Expected line labels (prefix, case-insensitive) for every column we keep; "{newest}" = the release's newest
# year-built band ("built YYYY or later", YYYY read from the lookup file: 2005 in the 2011 release, 2010 in
# 2012–2014, 2014 in 2015–2020). Columns in census_acs.COLUMNS that are deliberately not read are listed in SKIP.
LABELS = {
    ("b25001", "001"): "total", ("b25024", "001"): "total", ("b25024", "002"): "1, detached", ("b25024", "003"): "1, attached",
    ("b25024", "004"): "2", ("b25024", "005"): "3 or 4", ("b25024", "006"): "5 to 9", ("b25024", "007"): "10 to 19",
    ("b25024", "008"): "20 to 49", ("b25024", "009"): "50 or more", ("b25024", "010"): "mobile home", ("b25024", "011"): "boat",
    ("b25032", "001"): "total", ("b25032", "003"): "1, detached", ("b25032", "014"): "1, detached",
    ("b25034", "001"): "total", ("b25034", "002"): "{newest}", ("b25034", "011"): "built 1939 or earlier",
    ("b25002", "001"): "total", ("b25002", "002"): "occupied", ("b25002", "003"): "vacant",
    ("b25004", "002"): "for rent", ("b25004", "003"): "rented", ("b25004", "004"): "for sale only", ("b25004", "005"): "sold",
    ("b25004", "006"): "for seasonal", ("b25004", "008"): "other vacant",
    ("b25003", "001"): "total", ("b25003", "002"): "owner occupied", ("b25003", "003"): "renter occupied",
    ("b19013", "001"): "median household income", ("b25103", "001"): "total", ("b25107", "002"): "{newest}",
    ("b19080", "003"): "third quintile", ("b19080", "004"): "fourth quintile", ("b25077", "001"): "median value",
    ("b25064", "001"): "median gross rent",
}
# Year-built bands 3–10 cover different years in each release (2015: 2010–2013, …; 2024: 2010–2019, …).
SKIP = {("b25034", f"{n:03d}") for n in range(3, 11)}
NEWEST = re.compile(r"built (\d{4}) or later", re.IGNORECASE)


def _states(source: dict) -> list[str]:
    return [str(s).zfill(2) for s in source["fetch"]["states"]]


def newest_year(text: str) -> int:
    """First year of the release's newest year-built band (B25034 line 2), from its lookup file."""
    for r in csv.reader(io.StringIO(text)):
        if len(r) > 7 and r[1].upper() == "B25034" and r[3].strip() == "2":
            m = NEWEST.search(r[7])
            if m:
                return int(m.group(1))
    raise ValueError("B25034 line 2 ('Built YYYY or later') not found in the lookup file")


def _lookup_cells(text: str, vintage: int) -> dict[str, dict[str, int]]:
    """table -> {line: 0-based column in the sequence's estimate file}; sequence number in key '_seq'."""
    unlabelled = [(t, ln) for t, cols in COLUMNS.items() for ln in cols if (t, ln) not in LABELS and (t, ln) not in SKIP]
    if unlabelled:
        raise ValueError(f"census_acs.COLUMNS lines with no expected label (add to LABELS or SKIP): {unlabelled}")
    rows = list(csv.reader(io.StringIO(text)))
    head = {HEADER_ALIASES.get(h.strip(), h.strip()): i for i, h in enumerate(rows[0])}
    tid, seq, line, start, title = (head["Table ID"], head["Sequence Number"], head["Line Number"], head["Start Position"], head["Table Title"])
    want = {t.upper() for t in COLUMNS}
    out: dict[str, dict] = {}
    for r in rows[1:]:
        if len(r) <= title or r[tid].upper() not in want:
            continue
        t = r[tid].lower()
        if r[start].strip() not in ("", "."):
            out[t] = {"_seq": int(r[seq]), "_start": int(r[start]), "_labels": {}}
        elif r[line].strip() not in ("", ".") and "." not in r[line] and t in out:
            out[t]["_labels"][f"{int(r[line]):03d}"] = r[title].strip()
    newest = f"built {newest_year(text)} or later"
    cells: dict[str, dict[str, int]] = {}
    for t, cols in COLUMNS.items():
        if t not in out:
            raise ValueError(f"ACS {vintage}: table {t.upper()} not in the lookup file")
        info = out[t]
        actual: dict[str, str] = {}
        for ln in [x for x in cols if (t, x) in LABELS]:
            want_label = LABELS[(t, ln)].replace("{newest}", newest)
            ok = lambda x: info["_labels"].get(x, "").lower().replace('"', "").startswith(want_label)
            found = [x for x in sorted(info["_labels"]) if ok(x)] if (t, ln) in FIND_BY_LABEL and not ok(ln) else []
            if len(found) == 1:
                actual[ln] = found[0]
                continue
            got = info["_labels"].get(ln, "")
            if not ok(ln):
                raise ValueError(f"ACS {vintage}: {t.upper()} line {ln} is {got!r}, expected {want_label!r}")
            actual[ln] = ln
        cells[t] = {"_seq": info["_seq"], **{ln: info["_start"] - 1 + int(actual[ln]) - 1 for ln in cols if (t, ln) in LABELS}}
    return cells


def _seq_name(vintage: int, st: str, seq: int) -> str:
    return f"{vintage}5{STATE_DIRS[st][1]}{seq:04d}000.zip"


def _state_url(vintage: int, st: str) -> str:
    return f"{BASE}{vintage}/data/5_year_seq_by_state/{STATE_DIRS[st][0]}/All_Geographies_Not_Tracts_Block_Groups/"


def requests(source: dict) -> list[tuple[str, str, None]]:
    """Lookup first; the sequence numbers come from it, so the state files are listed by `files_after_lookup`."""
    v = source["fetch"]["vintage"]
    return [(f"{BASE}{v}/{LOOKUP_PATHS.get(v, 'documentation/user_tools/' + LOOKUP)}", LOOKUP, None)]


def files_after_lookup(raw_dir: Path, source: dict) -> list[tuple[str, str]]:
    v = source["fetch"]["vintage"]
    seqs = sorted({c["_seq"] for c in _lookup_cells((raw_dir / LOOKUP).read_text(encoding="latin-1"), v).values()})
    out = []
    for st in _states(source):
        ab = STATE_DIRS[st][1]
        out.append((f"{_state_url(v, st)}g{v}5{ab}.csv", f"g{v}5{ab}.csv"))
        out += [(f"{_state_url(v, st)}{_seq_name(v, st, s)}", _seq_name(v, st, s)) for s in seqs]
    return out


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    v = source["fetch"]["vintage"]
    cells = _lookup_cells((raw_dir / LOOKUP).read_text(encoding="latin-1"), v)
    records: list[dict] = []
    for st in _states(source):
        ab = STATE_DIRS[st][1]
        geo: dict[str, tuple[str, str]] = {}  # logrecno -> (summary level, GEOID)
        with (raw_dir / f"g{v}5{ab}.csv").open(encoding="latin-1") as f:
            for r in csv.reader(f):
                if r[2] in KEEP_LEVELS and r[3] == "00":  # whole geographies, not components
                    geo[r[4]] = (r[2], r[48])
        rows = {k: {"geo_id": g, "summary_level": lvl} for k, (lvl, g) in geo.items()}
        for t, c in cells.items():
            with zipfile.ZipFile(raw_dir / _seq_name(v, st, c["_seq"])) as z:
                text = z.read(f"e{v}5{ab}{c['_seq']:04d}000.txt").decode("latin-1")
            for r in csv.reader(io.StringIO(text)):
                row = rows.get(r[5])
                if row is None:
                    continue
                for ln, name in COLUMNS[t].items():
                    if ln not in c:
                        continue
                    x = r[c[ln]].strip()
                    try:
                        val = float(x)
                    except ValueError:
                        val = None
                    row[name] = val if val is not None and val >= 0 else None
        records += rows.values()
    names = [n for cols in COLUMNS.values() for n in cols.values()]
    df = pl.DataFrame(records, schema={"geo_id": pl.Utf8, "summary_level": pl.Utf8, **{n: pl.Float64 for n in names}})
    return (df.with_columns(geoid=pl.col("geo_id").str.split("US").list.get(1), vintage=pl.lit(v, dtype=pl.Int32))
            .with_columns(state_fips=pl.col("geoid").str.slice(0, 2)).sort("geoid"))
