"""Census Building Permits Survey (BPS) — annual place (city, town, township) files, for chosen places only.

What:   Annual permits for the places listed in fetch.places (7-digit state + FIPS place codes), years
        fetch.years[0]–fetch.years[1]: imputed units and valuation by structure size (1, 2, 3–4, 5+), the same
        measures as the county table. Files {region}{YYYY}a.txt (Northeast, Midwest, South, West). The FIPS place
        column exists from 2007 on; earlier years are matched through the BPS 6-digit place ID, which is stable
        (looked up in the years that carry both). A place with no row in a year (no permits reported) is left
        missing, not zero.
Why:    City-level retrocast runs (docs/TUNING-PROGRAM.md Stage C; D-072): a city's own permit history sets its
        baseline. Only the places and years a case needs are read, and the years never go past the case's as-of
        cutoff, so no outcome year of a sealed case is downloaded.
Input:  https://www2.census.gov/econ/bps/Place/{Region}%20Region/{rr}{YYYY}a.txt
Output: table `permits_place_annual`: geoid (7 digits), state_fips, place_name, year, units_total, units_1, units_2,
        units_34, units_5p, value_1, value_2, value_34, value_5p, value_total. Written only into a retrocast's
        as-of data folder.
Source: https://www2.census.gov/econ/bps/Place/ (public domain).
"""

from __future__ import annotations

import csv
from pathlib import Path

import polars as pl

TABLE = "permits_place_annual"
MEASURES = ["bldgs_1", "units_1", "value_1", "bldgs_2", "units_2", "value_2", "bldgs_34", "units_34", "value_34", "bldgs_5p", "units_5p", "value_5p"]
# Census regions by state FIPS → BPS folder and file prefix.
NE = {"09", "23", "25", "33", "34", "36", "42", "44", "50"}
MW = {"17", "18", "19", "20", "26", "27", "29", "31", "38", "39", "46", "55"}
WE = {"02", "04", "06", "08", "15", "16", "30", "32", "35", "41", "49", "53", "56"}


def _region(st: str) -> tuple[str, str]:
    return ("Northeast", "ne") if st in NE else ("Midwest", "mw") if st in MW else ("West", "we") if st in WE else ("South", "so")


def _years(source: dict) -> range:
    y0, y1 = source["fetch"]["years"]
    return range(int(y0), int(y1) + 1)


def files(source: dict) -> list[tuple[str, str]]:
    regions = sorted({_region(str(p)[:2]) for p in source["fetch"]["places"]})
    return [(f"https://www2.census.gov/econ/bps/Place/{name}%20Region/{rr}{y}a.txt", f"{rr}{y}a.txt") for name, rr in regions for y in _years(source)]


def _rows(path: Path, drop=None, dropped: dict | None = None, require: tuple[str, ...] = ()) -> list[dict]:
    with path.open(newline="", encoding="latin-1") as f:
        return parse_rows(f, drop, dropped, require)


def parse_rows(lines, drop=None, dropped: dict | None = None, require: tuple[str, ...] = ()) -> list[dict]:
    """Rows of one place file (an open file or any iterable of lines; the first record is the header).

    `drop(year, state_fips, fips_place)` (D-102): returns the id of the seal a row falls under, or None. Such a row is
    skipped as soon as its identifiers (survey year, state, BPS ID, FIPS place) are read — no other field of it is
    parsed, and it is never returned; only its count goes into `dropped` (seal id → rows). A row sharing its state and
    BPS ID with a sealed row of the same file (one survey year per file) is dropped too, in case a part of a sealed
    place lacks its FIPS place code. A file without the FIPS place column (before 2007) cannot be filtered this way and
    is refused if `drop` is given. `require`: seal ids that must match at least one row, checked on identifiers alone
    before any value is parsed (a seal matching nothing means its rows could not be identified: the file is refused)."""
    reader = csv.reader(lines)
    header = next(reader, None) or []
    fips_col = header.index("FIPS Place") if "FIPS Place" in header else None
    if drop is not None and fips_col is None:
        raise ValueError("BPS place file without a FIPS Place column: sealed rows cannot be identified, so it is not read (D-102)")
    recs = [rec for rec in reader if len(rec) >= 30 and rec[0].strip().isdigit()]

    def ident(rec: list[str]) -> tuple[int, str, str, str]:
        y = int(rec[0])  # 1990s files carry a survey date like "9499" (two-digit year + "99")
        fp = rec[fips_col].strip() if fips_col is not None else ""
        return (y if 1900 <= y <= 2100 else 1900 + y // 100, rec[1].strip().zfill(2), rec[2].strip(), fp.zfill(5) if fp and drop is not None else fp)

    sealed_ids: dict[tuple[str, str], str] = {}
    if drop is not None and len({ident(rec)[0] for rec in recs}) > 1:  # one survey year per file; a garbled year could slip a seal
        raise ValueError("BPS place file with more than one survey year: sealed rows cannot be dated, so it is not read (D-102)")
    if drop is not None:  # identifiers only: which BPS IDs carry a sealed place's rows in this file
        for rec in recs:
            y, st, bid, fp = ident(rec)
            seal = drop(y, st, fp)
            if seal is not None:
                sealed_ids[(st, bid)] = seal
    missing = sorted(set(require) - set(sealed_ids.values()))
    if missing:
        raise ValueError(f"no row matched the seal of {', '.join(missing)}")
    out = []
    for rec in recs:
        y, st, bid, fp = ident(rec)
        if drop is not None:
            seal = drop(y, st, fp) or sealed_ids.get((st, bid))
            if seal is not None:
                if dropped is not None:
                    dropped[seal] = dropped.get(seal, 0) + 1
                continue  # a sealed place's row in a sealed year: discarded unread
        row = {"year": y, "state_fips": st, "bps_id": bid, "place_name": rec[-25].strip(), "fips_place": fp}
        row.update(zip(MEASURES, (int(x) for x in rec[-24:-12])))
        out.append(row)
    return out


def clean(raw_dir: Path, source: dict) -> pl.DataFrame:
    want = {str(p) for p in source["fetch"]["places"]}
    by_year = {}
    for name, rr in sorted({_region(p[:2]) for p in want}):
        for y in _years(source):
            by_year.setdefault(y, []).extend(_rows(raw_dir / f"{rr}{y}a.txt"))
    return clean_rows(by_year, source)


def clean_rows(by_year: dict[int, list[dict]], source: dict) -> pl.DataFrame:
    """The table from rows already parsed, by year (`clean` on files; D-102 builds pass rows read through the
    sealed-row filter)."""
    want = {str(p) for p in source["fetch"]["places"]}
    # BPS ID per wanted place, from the years that carry the FIPS place code.
    ids: dict[str, set[str]] = {p: set() for p in want}
    for rows in by_year.values():
        for r in rows:
            g = r["state_fips"] + r["fips_place"]
            if g in want:
                ids[g].add(r["state_fips"] + r["bps_id"])
    missing = [p for p, s in ids.items() if not s]
    if missing:
        raise ValueError(f"BPS place files: no FIPS place match for {missing} in years {min(by_year)}–{max(by_year)}")
    out = []
    for p, idset in ids.items():
        for y, rows in sorted(by_year.items()):
            hit = [r for r in rows if r["state_fips"] + r["bps_id"] in idset]
            if not hit:
                continue
            s = {m: sum(r[m] for r in hit) for m in MEASURES}
            out.append({"geoid": p, "state_fips": p[:2], "place_name": hit[0]["place_name"], "year": y,
                        "units_total": s["units_1"] + s["units_2"] + s["units_34"] + s["units_5p"],
                        **{k: s[k] for k in ("units_1", "units_2", "units_34", "units_5p", "value_1", "value_2", "value_34", "value_5p")},
                        "value_total": s["value_1"] + s["value_2"] + s["value_34"] + s["value_5p"]})
    return pl.DataFrame(out).sort("geoid", "year")
