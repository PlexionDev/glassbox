"""E-184 leakage guard: the only reader of Census BPS place rows for the builder economics rebuild (R1 section 6, risk 6).

What:   Reads the BPS annual place files (data/raw/census_bps_place_national) for the rebuilt builder layer. Before E-184's
        scoring commit it refuses every permit value (buildings, units or valuation) of an outcome year at or after the
        first test outcome year (2010 = the first registered origin + the horizon), and it refuses before any file is
        opened. Identifier fields (state, BPS 6-digit ID, county, FIPS place, population, name) may be read for any year
        with values=False, which parses no permit column; R1's adequacy counts read the same fields.
Drops:  rows are dropped on identifiers only, before any value column is parsed:
          - counties excluded whole by the registration (`test_set.excluded_counties`: Hennepin, Travis, Multnomah, Harris,
            Wake, Durham and Kent);
          - states outside the registration's universe (`test_set.state_fips`; PA is development data and not read here);
          - sealed county-years (pipeline/sealed.py, validation/sealed_county_years.json), sealed places
            (validation/retrocasts/fresh_cases.json) and masked states (pipeline/no_inspection.py);
          - county totals (county code ending 000).
Opens:  only when validation/registrations/e184_registration.json records `scoring_commit` (the single registered score).
        Nothing here counts or reports refused or dropped values.
Usage:  from pipeline.e184_place_reader import read_place_rows; rows = read_place_rows(range(1990, 2010))
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from pipeline.no_inspection import is_masked
from pipeline.sealed import is_sealed

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data/raw/census_bps_place_national"
REGISTRATION = ROOT / "validation/registrations/e184_registration.json"
REGIONS = ("ne", "mw", "so", "we")
FIRST_TEST_OUTCOME_YEAR = 2010  # tested against the registration: min(origins) + horizon_years
SIZES = ("1", "2", "3-4", "5+")


class TestWindowRefused(RuntimeError):
    """A permit value of a test-window outcome year was asked for before E-184's scoring commit."""

    __test__ = False  # not a pytest test class


def registration(path: Path | None = None) -> dict:
    return json.loads((path or REGISTRATION).read_text())


def scoring_commit(path: Path | None = None) -> str | None:
    """The scoring commit recorded in the registered E-184 file; None while E-184 is unscored."""
    p = path or REGISTRATION
    if not p.exists():
        return None
    return registration(p).get("scoring_commit") or None


def first_test_outcome_year(path: Path | None = None) -> int:
    t = registration(path)["test_set"]
    return min(t["origins"]) + int(t["horizon_years"])


def check_years(years, values: bool, path: Path | None = None) -> None:
    """Raise TestWindowRefused if permit values of a test-window outcome year are asked for before the scoring commit."""
    if not values or scoring_commit(path) is not None:
        return
    late = sorted({int(y) for y in years if int(y) >= FIRST_TEST_OUTCOME_YEAR})
    if late:
        raise TestWindowRefused(
            f"BPS place permit values for outcome years {late[0]}-{late[-1]} are refused until E-184's scoring commit "
            f"(docs/BUILDER-ECONOMICS-R1.md section 6 risk 6; fit window is outcome years 1995-2009)")


def _sealed_places() -> set[str]:
    fc = json.loads((ROOT / "validation/retrocasts/fresh_cases.json").read_text())
    out = set()
    for s in fc.get("sealed_places", []):
        if s.get("state"):
            out.add(f"state:{s['state']}")
        for k in ("place", "geoid", "place_geoid"):
            if s.get(k):
                out.add(str(s[k]))
    return out


def read_place_rows(years, *, values: bool = True, raw: Path | None = None, path: Path | None = None) -> dict[int, list[dict]]:
    """Rows per year for the E-184 universe states. values=False returns identifiers only. See the module docstring."""
    years = sorted({int(y) for y in years})
    check_years(years, values, path)
    reg = registration(path)["test_set"]
    excluded = set(reg["excluded_counties"])
    states = set(reg["state_fips"])
    sealed_places = _sealed_places()
    src = raw or RAW
    out: dict[int, list[dict]] = {}
    for y in years:
        rows: list[dict] = []
        for rr in REGIONS:
            with (src / f"{rr}{y}a.txt").open(newline="", encoding="latin-1") as f:
                r = csv.reader(f)
                h = next(r)
                fc = h.index("FIPS Place") if "FIPS Place" in h else None
                pc = h.index("Pop") if "Pop" in h else None
                nc = h.index("Place") if "Place" in h else None
                for rec in r:
                    if len(rec) < 30 or not rec[0].strip().isdigit():
                        continue
                    st = rec[1].strip().zfill(2)
                    county = st + rec[3].strip().zfill(3)
                    fips = st + rec[fc].strip().zfill(5) if fc is not None and rec[fc].strip() else None
                    if (st not in states or county in excluded or county.endswith("000") or is_sealed(county, y)
                            or is_masked(st) or f"state:{st}" in sealed_places or (fips and fips in sealed_places)):
                        continue  # dropped on identifiers: no value column of this row is parsed
                    row = {"year": y, "state": st, "county": county, "id6": st + rec[2].strip(), "fips": fips,
                           "pop": (int(rec[pc].strip()) if rec[pc].strip().isdigit() else None) if pc is not None else None,
                           "name": rec[nc].strip() if nc is not None else None}
                    if values:
                        imp = rec[-24:-12]  # imputed block: (bldgs, units, value) for 1, 2, 3-4, 5+
                        row["bldgs"] = {s: int(imp[3 * i]) for i, s in enumerate(SIZES)}
                        row["units"] = {s: int(imp[3 * i + 1]) for i, s in enumerate(SIZES)}
                    rows.append(row)
        out[y] = rows
    return out
