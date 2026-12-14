"""Permit history for the workspace timeline (docs/GLASSBOX-DASHBOARD-SPEC.md Section 3): Pennsylvania, 1990 to the latest
year, by building type, for the state, its 67 counties and its 203 House and 50 Senate districts.

What:   Census Building Permits Survey (BPS), units authorized, imputed totals (the first four structure-size groups):
        single-family (1 unit), 2 to 4 units (2 units + 3-4 units) and 5+ units. ADUs are not measured by the BPS (no
        Pennsylvania ADU count exists), so none is shown.
          - Counties: the annual county files, co<year>a.txt: 1990-1999 from data/raw/census_bps_county_1990s (fetched for
            this work through pipeline.http, source census_bps_county_1990s, release archive), 2000 on from
            data/raw/census_bps_county (production source census_bps_county).
          - State: the sum of its counties (stated on screen).
          - Districts: the place files (ne<year>a.txt, data/raw/census_bps_place_national) allocated by E-181's location
            basis (D-269), as the production split builds it (pipeline/district_allocation_e181.py production()): each
            permit-issuing place's units are spread over the district parts of its 2020 census blocks with people, by
            block population; a place with no FIPS place code in the block file (townships, county permit offices) over
            the county's blocks outside the year's placed places. Rows are read with that module's load(): a place in a
            file before 2007 has no FIPS code and is linked by its 6-digit BPS ID to the 2007+ files; a place with no
            2007+ row cannot be placed, so its units are left out of the district series and reported for that year
            (unplaced, per county). District values are allocations (rounded to whole homes), and the place files' totals
            can differ from the county files'.
        Writes app/public/bundles/pa/history.json with each input file's SHA-256.
Why:    "History: Census building permits by year, from 1990 to the latest year, for the selected geography, split by
        building type." Counties, districts and places only.
        Other states (D-535): the same files and method for any state with district assignments, written to
        app/public/bundles/<abbr>/history.json (--state <abbr>); Pennsylvania's file is unchanged.
Run:    uv run --frozen python -m pipeline.workspace_history [--state PA] [--check]   (--check: rebuild in memory and compare with the
        committed file; used by the Rules Gate number check when the inputs are present)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "public" / "bundles" / "pa" / "history.json"
STATE = "42"
STATE_NAME = "Pennsylvania"


def use_state(abbr: str) -> None:
    """Point the module at one state (D-535): its FIPS code and name from app/bundles.config.json, its bundle folder."""
    global OUT, STATE, STATE_NAME
    cfg = json.loads((ROOT / "app" / "bundles.config.json").read_text())
    s = next((x for x in cfg["states"] if x["abbr"] == abbr.upper()), None)
    if abbr.upper() == "PA":
        s = {"abbr": "PA", "fips": "42", "name": "Pennsylvania"}
    if s is None or s["abbr"] == "MT":  # Montana is held back from the app (no bundle is built for it)
        raise SystemExit(f"{abbr}: not a state in app/bundles.config.json")
    STATE, STATE_NAME = s["fips"], s["name"]
    OUT = ROOT / "app" / "public" / "bundles" / abbr.lower() / "history.json"
FIRST, LAST = 1990, 2025
TYPES = ("1", "2-4", "5+")
COUNTY_DIRS = {range(1990, 2000): ROOT / "data/raw/census_bps_county_1990s", range(2000, LAST + 1): ROOT / "data/raw/census_bps_county"}
PLACE_DIR = ROOT / "data/raw/census_bps_place_national"
BLOCKS = ROOT / "data/processed/districts/sld_block_assignment.parquet"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def county_file(y: int) -> Path:
    return next(d for r, d in COUNTY_DIRS.items() if y in r) / f"co{y}a.txt"


def county_rows(y: int) -> dict[str, tuple[str, list[int]]]:
    """county GEOID -> (name, [1-unit, 2-units, 3-4 units, 5+ units]) for Pennsylvania (imputed totals)."""
    out = {}
    for line in county_file(y).read_text(encoding="latin-1").splitlines():
        f = [x.strip() for x in line.split(",")]
        if len(f) < 17 or not f[0].isdigit() or f[1].zfill(2) != STATE:
            continue
        out[STATE + f[2].zfill(3)] = (f[5], [int(f[i]) for i in (7, 10, 13, 16)])
    return out


def _types(u: list[int]) -> list[float]:
    return [u[0], u[1] + u[2], u[3]]


def build() -> dict:
    import polars as pl
    from pipeline.district_allocation_e181 import load

    years = list(range(FIRST, LAST + 1))
    # ---- counties and state
    counties: dict[str, dict] = {}
    for i, y in enumerate(years):
        for g, (name, u) in county_rows(y).items():
            c = counties.setdefault(g, {"name": name, **{t: [None] * len(years) for t in TYPES}})
            c["name"] = name if y == LAST else c["name"]
            for t, v in zip(TYPES, _types(u)):
                c[t][i] = v
    state = {t: [sum(c[t][i] for c in counties.values() if c[t][i] is not None) for i in range(len(years))] for t in TYPES}

    # ---- districts: E-181 location basis
    b = pl.read_parquet(BLOCKS, columns=["county", "place", "pop", "sldl_district", "sldu_district"]).filter(
        pl.col("county").str.starts_with(STATE) & (pl.col("pop") > 0))
    blocks: dict[str, list[tuple]] = defaultdict(list)
    for county, place, pop, lo, up in b.iter_rows():
        blocks[county].append((place if place and not place.endswith("99999") else None, pop, lo, up))

    def frac(bl) -> dict[str, dict[str, float]]:
        out = {}
        for ch, k in (("house", 2), ("senate", 3)):
            tot: dict[str, float] = defaultdict(float)
            for x in bl:
                if x[k] and x[k] != "ZZZ":
                    tot[x[k]] += x[1]
            s_ = sum(tot.values())
            out[ch] = {d: v / s_ for d, v in tot.items()} if s_ > 0 else {}
        return out

    rows = load(range(FIRST, LAST + 1))
    acc = {ch: defaultdict(lambda: [[0.0] * len(years) for _ in TYPES]) for ch in ("house", "senate")}
    unplaced: dict[str, list[int]] = defaultdict(lambda: [0] * len(years))
    for i, y in enumerate(years):
        by_county: dict[str, list[dict]] = defaultdict(list)
        for r in rows[y]:
            if r["county"].startswith(STATE):
                by_county[r["county"]].append(r)
        for county, places in by_county.items():
            bl = blocks.get(county)
            if not bl:
                continue
            have = {x[0] for x in bl if x[0]}
            placed = {p["fips"] for p in places if p["linked"] and p["fips"] in have}
            rest = [x for x in bl if x[0] not in placed] or bl
            fr_rest = frac(rest)
            fr_own: dict[str, dict] = {}
            for p in places:
                if not p["linked"]:
                    unplaced[county][i] += sum(p["u"])
                    continue
                if p["fips"] in placed:
                    fr = fr_own.get(p["fips"]) or fr_own.setdefault(p["fips"], frac([x for x in bl if x[0] == p["fips"]]))
                else:
                    fr = fr_rest
                vals = _types(p["u"])
                for ch, shares in fr.items():
                    for d, f in shares.items():
                        for k in range(len(TYPES)):
                            acc[ch][d][k][i] += vals[k] * f
    districts = {ch: {d: {t: [round(v) for v in acc[ch][d][k]] for k, t in enumerate(TYPES)} for d in sorted(acc[ch])} for ch in acc}
    # each district's counties (from its blocks), for the unplaced note
    dcounties: dict[str, dict[str, set]] = {"house": defaultdict(set), "senate": defaultdict(set)}
    for county, bl in blocks.items():
        for x in bl:
            if x[2] and x[2] != "ZZZ":
                dcounties["house"][x[2]].add(county)
            if x[3] and x[3] != "ZZZ":
                dcounties["senate"][x[3]].add(county)

    files = {str(y): {"county": county_file(y).relative_to(ROOT).as_posix(), "county_sha256": _sha(county_file(y)),
                      "place": f"data/raw/census_bps_place_national/ne{y}a.txt", "place_sha256": _sha(PLACE_DIR / f"ne{y}a.txt")} for y in years}
    return {
        "about": "Permit history for the workspace timeline (pipeline/workspace_history.py): Census BPS units authorized, imputed totals, by building type.",
        "source": "U.S. Census Bureau, Building Permits Survey, annual county and place files (public domain)",
        "years": years,
        "types": {"1": "Single-family (1 unit)", "2-4": "2 to 4 units", "5+": "5 or more units"},
        "adu": ("not measured: the Building Permits Survey does not count accessory dwelling units, and Pennsylvania publishes no ADU count"
                if STATE == "42" else "not measured: the Building Permits Survey does not count accessory dwelling units"),
        "state_method": f"sum of the {len(counties)} county files",
        "district_method": "place files allocated to districts by E-181's location basis (D-269): each place's units spread over the district parts of its 2020 census blocks with people by block population; townships and county permit offices over the county's other blocks; places in files before 2007 linked to the 2007+ files by BPS ID, and places with no 2007+ row not placed (reported per county and year)",
        "files": files,
        "blocks": {"file": BLOCKS.relative_to(ROOT).as_posix(), "sha256": _sha(BLOCKS)},
        "state": state,
        "counties": dict(sorted(counties.items())),
        "districts": districts,
        "unplaced_by_county": {c: v for c, v in sorted(unplaced.items()) if any(v)},
        "district_counties": {ch: {d: sorted(v) for d, v in sorted(m.items())} for ch, m in dcounties.items()},
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--state", default="PA", help="state abbreviation (default PA)")
    a = ap.parse_args()
    use_state(a.state)
    doc = build()
    text = json.dumps(doc, separators=(",", ":")) + "\n"
    if a.check:
        same = OUT.read_text() == text
        print("history.json matches its inputs" if same else "history.json differs from a rebuild from its inputs")
        return 0 if same else 1
    OUT.write_text(text)
    n = len(doc["counties"])
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size:,} bytes): {n} counties, {len(doc['districts']['house'])} House and "
          f"{len(doc['districts']['senate'])} Senate districts, years {doc['years'][0]} to {doc['years'][-1]}; "
          f"unplaced county-years {sum(1 for v in doc['unplaced_by_county'].values() for x in v if x)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
