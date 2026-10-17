"""American Community Survey 5-year, earlier releases — county householders and population by age (headship), as published.

What:   For one 5-year release in the sequence-file era (2009-2020 releases), every county's householders by age of
        householder (B25007, owner + renter: 15-24, 25-34, 35-44, 45-54, 55-59, 60-64, 65-74, 75-84, 85+) and its
        population in the same bands (B01001, male + female). Cell positions come from the release's own lookup file
        and every line label read is checked, so a renumbered table fails loudly.
Why:    E-067 (as-of household growth): households = population x headship by householder age, with the headship that
        was public on each back-test origin's information date (pipeline/retrocast.py acs_vintage), not ACS 2020-2024.
Input:  lookup file ({v}/documentation/5_year/user_tools/Sequence_Number_and_Table_Number_Lookup.txt for the 2009-2012
        releases, {v}/documentation/user_tools/ACS_5yr_Seq_Table_Number_Lookup.txt after); per state the fixed-width
        geography file g{v}5{st}.txt (the 2009 release has no CSV one) and the sequence zips holding B01001 and B25007
        (paths as in census_acs_seq).
Output: table `acs5_headship_asof` (never written to data/processed; E-067 writes it under outputs/): vintage, geoid,
        band, householders, population.
Source: https://www2.census.gov/programs-surveys/acs/summary_file/ (public domain, 17 U.S.C. 105).
"""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path

import polars as pl

from adapters.national.census_acs_seq import BASE, STATE_DIRS, _seq_name, _state_url

# Folder names that differ from census_acs_seq.STATE_DIRS in a release (checked against each release's listing).
FOLDER_EXCEPTIONS = {(2009, "11"): "DistrictofColumbia"}

TABLE = "acs5_headship_asof"
BANDS = ("15_24", "25_34", "35_44", "45_54", "55_59", "60_64", "65_74", "75_84", "85_plus")
# B25007: owner lines 3-11 and renter lines 13-21, one per band; label prefix checked.
HH_LABELS = ("15 to 24", "25 to 34", "35 to 44", "45 to 54", "55 to 59", "60 to 64", "65 to 74", "75 to 84", "85 years")
# B01001 lines (male; female = line + 24) and their label prefixes, grouped into the householder bands.
POP_LINES = {
    "15_24": [(6, "15 to 17"), (7, "18 and 19"), (8, "20 years"), (9, "21 years"), (10, "22 to 24")],
    "25_34": [(11, "25 to 29"), (12, "30 to 34")], "35_44": [(13, "35 to 39"), (14, "40 to 44")],
    "45_54": [(15, "45 to 49"), (16, "50 to 54")], "55_59": [(17, "55 to 59")], "60_64": [(18, "60 and 61"), (19, "62 to 64")],
    "65_74": [(20, "65 and 66"), (21, "67 to 69"), (22, "70 to 74")], "75_84": [(23, "75 to 79"), (24, "80 to 84")],
    "85_plus": [(25, "85 years")],
}


def lookup_path(v: int) -> tuple[str, str]:
    if v <= 2012:
        return f"{BASE}{v}/documentation/5_year/user_tools/Sequence_Number_and_Table_Number_Lookup.txt", "lookup.txt"
    return f"{BASE}{v}/documentation/user_tools/ACS_5yr_Seq_Table_Number_Lookup.txt", "lookup.txt"


def _cells(text: str, v: int) -> dict[str, dict]:
    """table -> {'_seq': n, line: 0-based column}; every line used is label-checked."""
    rows = list(csv.reader(io.StringIO(text)))
    # Column order is fixed across releases (file id, table id, sequence, line, start, cells, total, title, subject);
    # header names differ (the 2011 release says "seq", "position", "Long Table Title") and "." marks an empty cell.
    if not rows[0][1].strip().lower().startswith("table id") or "title" not in rows[0][7].lower():
        raise ValueError(f"ACS {v}: unexpected lookup header {rows[0]}")
    tid, seq, line, start, title = 1, 2, 3, 4, 7
    blank = lambda x: x.strip() in ("", ".")  # noqa: E731
    info: dict[str, dict] = {}
    for r in rows[1:]:
        if len(r) <= title or r[tid].upper() not in ("B01001", "B25007"):
            continue
        t = r[tid].upper()
        if not blank(r[start]):
            info[t] = {"seq": int(r[seq]), "start": int(r[start]), "labels": {}}
        elif not blank(r[line]) and "." not in r[line] and t in info:
            info[t]["labels"][int(r[line])] = r[title].strip().lower()

    def check(t: str, ln: int, want: str) -> int:
        got = info[t]["labels"].get(ln, "")
        if want.lower() not in got:
            raise ValueError(f"ACS {v}: {t} line {ln} is {got!r}, expected it to contain {want!r}")
        return info[t]["start"] - 1 + ln - 1

    for t in ("B01001", "B25007"):
        if t not in info:
            raise ValueError(f"ACS {v}: {t} not in the lookup file")
    hh = {"_seq": info["B25007"]["seq"]}
    check("B25007", 2, "owner")
    check("B25007", 12, "renter")
    for i, (b, lab) in enumerate(zip(BANDS, HH_LABELS)):
        hh[b] = [check("B25007", 3 + i, lab), check("B25007", 13 + i, lab)]
    pop = {"_seq": info["B01001"]["seq"]}
    if not info["B01001"]["labels"].get(2, "").startswith("male"):
        raise ValueError(f"ACS {v}: B01001 line 2 is {info['B01001']['labels'].get(2)!r}, expected 'Male:'")
    check("B01001", 26, "female")
    for b, lines in POP_LINES.items():
        pop[b] = [check("B01001", ln + off, lab) for ln, lab in lines for off in (0, 24)]
    return {"B25007": hh, "B01001": pop}


def requests(source: dict) -> list[tuple[str, str, None]]:
    url, name = lookup_path(int(source["fetch"]["vintage"]))
    return [(url, name, None)]


def files_after_lookup(raw_dir: Path, source: dict) -> list[tuple[str, str]]:
    v = int(source["fetch"]["vintage"])
    cells = _cells((raw_dir / "lookup.txt").read_text(encoding="latin-1"), v)
    seqs = sorted({c["_seq"] for c in cells.values()})
    out = []
    for st in source["fetch"]["states"]:
        ab = STATE_DIRS[st][1]
        url = _state_url(v, st)
        if (v, st) in FOLDER_EXCEPTIONS:
            url = url.replace(f"/{STATE_DIRS[st][0]}/", f"/{FOLDER_EXCEPTIONS[(v, st)]}/")
        out.append((f"{url}g{v}5{ab}.txt", f"g{v}5{ab}.txt"))
        out += [(f"{url}{_seq_name(v, st, s)}", _seq_name(v, st, s)) for s in seqs]
    return out


def _counties(path: Path) -> dict[str, str]:
    """logrecno -> county geoid, from the fixed-width geography file (summary level 050, component 00)."""
    out = {}
    with path.open(encoding="latin-1") as f:
        for line in f:
            if line[8:11] == "050" and line[11:13] == "00":
                g = line[25:27] + line[27:30]
                if f"05000US{g}" not in line:
                    raise ValueError(f"{path.name}: county row without its GEOID 05000US{g} (layout changed?)")
                out[line[13:20]] = g
    return out


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    v = int(source["fetch"]["vintage"])
    cells = _cells((raw_dir / "lookup.txt").read_text(encoding="latin-1"), v)
    recs: list[dict] = []
    for st in source["fetch"]["states"]:
        ab = STATE_DIRS[st][1]
        geo = _counties(raw_dir / f"g{v}5{ab}.txt")
        vals: dict[tuple[str, str], dict[str, float]] = {}
        for t, kind in (("B25007", "householders"), ("B01001", "population")):
            c = cells[t]
            with zipfile.ZipFile(raw_dir / _seq_name(v, st, c["_seq"])) as z:
                text = z.read(f"e{v}5{ab}{c['_seq']:04d}000.txt").decode("latin-1")
            for r in csv.reader(io.StringIO(text)):
                g = geo.get(r[5].zfill(7))
                if g is None:
                    continue
                for b in BANDS:
                    x = [r[i].strip() for i in c[b]]
                    s = sum(float(y) for y in x if y not in ("", ".")) if all(y not in ("", ".") for y in x) else None
                    vals.setdefault((g, b), {})[kind] = s
        recs += [{"geoid": g, "band": b, **d} for (g, b), d in vals.items()]
    return (pl.DataFrame(recs, schema={"geoid": pl.Utf8, "band": pl.Utf8, "householders": pl.Float64, "population": pl.Float64})
            .with_columns(vintage=pl.lit(v, dtype=pl.Int32)).select("vintage", "geoid", "band", "householders", "population")
            .sort("geoid", "band"))
