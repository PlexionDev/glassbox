"""E-193 leakage guard: the only reader of Census BPS place rows for the Pencils test (lane P; E-193 registration `reader`).

What:   Reads BPS place files for E-193: the annual place files (`{ne,mw,so,we}{yyyy}a.txt`, permit history for the past
        share input) and the September year-to-date place files (`{rr}{yy}09y.txt`, the outcome product). The rules, in
        the order they run:
          1. Before any file is opened, a request is refused (TestWindowRefused) when it asks for a permit value
               - of the test outcome year 2026 (September 2026 year-to-date files) unless the E-193 scoring unlock
                 holds (pipeline/scoring_unlock.py) and the start marker exists; tranche B values additionally need the
                 fresh tranche B registration and its own unlock (the registration's tranche order); every 2026 value of
                 a tranche that is still closed is refused;
               - of any year after the last input year the vintage allows (annual files after 2024: origin 2025 reads
                 permit rows through 2024 only; September year-to-date files of 2025: never an input or a fit outcome).
             Identifier fields (state, county, FIPS place, population, name) may be read with values=False for any year
             but 2026, which parses no permit column.
          2. Rows are dropped on identifiers only, before any value column is parsed:
               - Pennsylvania (development data: P1 and G0) and every state outside the registration's universe;
               - the registration's excluded counties (tuning retrocasts and case counties, whole);
               - sealed county-years (pipeline/sealed.is_sealed), sealed places and sealed states
                 (pipeline/district_allocation._sealed_places, the seal guard's call), masked states (no_inspection);
               - counties locked in the demand family (pipeline/crossval.locked("demand"), the guard's membership
                 call): their permit outcomes are held for that family's final test, so neither the fit nor the test
                 reads them (lane P addition, reported to the coordinator: it narrows the registered universe);
               - county totals (county code 000) and rows with no FIPS place code.
        Nothing here counts or reports values of refused or dropped rows; sealed and locked files are never opened here.
Downloads: fetch_fit_files() fetches the September year-to-date files of the fit window (2010 to 2024) through
        pipeline.http (terms basis, robots and the AI-agent rule in pipeline/source_access.py; a refusal is final).
        fetch_test_files() is the only path to a 2026 file: it requires the scoring unlock and the start marker, turns
        the release archive off (GLASSBOX_ARCHIVE=0) and records each file's URL, UTC time, bytes and SHA-256.
Usage:  from pipeline.e193_place_reader import read_rows; rows = read_rows("annual", range(2004, 2023))
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRATION = "validation/registrations/e193_registration.json"
TRANCHE_B_REGISTRATION = "validation/registrations/e193b_registration.json"
UNLOCK = "validation/accuracy/e193_scoring_unlock.json"
STARTED = "validation/accuracy/e193_scoring_started.json"
UNLOCK_B = "validation/accuracy/e193b_scoring_unlock.json"
STARTED_B = "validation/accuracy/e193b_scoring_started.json"
ANNUAL_RAW = ROOT / "data/raw/census_bps_place_national"
SEP_RAW = ROOT / "data/raw/e193_sep_ytd"
TEST_RAW = ROOT / "data/raw_asof/e193"
REGIONS = {"ne": "Northeast%20Region", "mw": "Midwest%20Region", "so": "South%20Region", "we": "West%20Region"}
BPS_PLACE = "https://www2.census.gov/econ/bps/Place/"
TEST_YEAR = 2026
LAST_ANNUAL_INPUT_YEAR = 2024  # origin 2025: permit rows through 2024 (registration vintage_note)
FIT_YEARS = range(2010, 2025)  # fit outcome years (registration fit.outcome_years)
SIZES = ("1", "2", "3-4", "5+")
LOCKED_FAMILIES = ("demand",)


class TestWindowRefused(RuntimeError):
    """A permit value outside what E-193 may read now was asked for (refused before any file opened)."""

    __test__ = False


def registration(root: Path = ROOT) -> dict:
    return json.loads((root / REGISTRATION).read_text())


def tranche_of(state: str, root: Path = ROOT) -> str:
    """The registered tranche of a state FIPS (registration test_set.tranches; seed_used 20261111)."""
    t = registration(root)["test_set"]["tranches"]
    for k, v in t.items():
        if state in v["state_fips"]:
            return k
    raise KeyError(f"state {state} is in no E-193 tranche")


def _unlock_holds(unlock: str, started: str, experiment: str, root: Path) -> list[str]:
    from pipeline.scoring_unlock import unlock_problems
    probs = unlock_problems(unlock, experiment=experiment, allowed_after=(started,), root=root)
    if not (root / started).is_file():
        probs.append(f"{started} (the start marker) does not exist")
    return probs


def check_request(kind: str, years, *, values: bool, tranches=("A", "B"), root: Path = ROOT) -> None:
    """Rule 1 of the module docstring. Raises TestWindowRefused before any file is opened."""
    if kind not in ("annual", "sep_ytd"):
        raise ValueError(f"kind must be annual or sep_ytd (got {kind!r})")
    ys = sorted({int(y) for y in years})
    if TEST_YEAR in ys and kind == "annual":
        raise TestWindowRefused("BPS annual place files for 2026 do not exist for E-193; refused")
    if TEST_YEAR in ys and kind == "sep_ytd":
        # identifiers of the 2026 files are counted only at scoring (single-tranche rule), so even values=False needs
        # the unlock: the reader never opens a 2026 file before it
        probs = _unlock_holds(UNLOCK, STARTED, "E-193", root)
        if "B" in tranches:
            if not (root / TRANCHE_B_REGISTRATION).is_file():
                probs.append(f"tranche B is closed: {TRANCHE_B_REGISTRATION} (a fresh registration pushed before it opens) does not exist")
            else:
                probs += _unlock_holds(UNLOCK_B, STARTED_B, "E-193B", root)
        if probs:
            raise TestWindowRefused("E-193 2026 place values are refused until the scoring unlock holds:\n  " + "\n  ".join(probs))
    if values:
        late = [y for y in ys if y != TEST_YEAR and ((kind == "annual" and y > LAST_ANNUAL_INPUT_YEAR) or (kind == "sep_ytd" and y > max(FIT_YEARS)))]
        if late:
            raise TestWindowRefused(f"E-193: {kind} place values for {late} are refused (vintage strict: origin 2025 reads permit rows "
                                    f"through {LAST_ANNUAL_INPUT_YEAR}; no September year-to-date file after {max(FIT_YEARS)} is a fit outcome)")


class _Drops:
    """Rule 2: identifier-only drops, built once per read (guard calls; no sealed or locked file is opened here)."""

    def __init__(self, root: Path) -> None:
        from pipeline import crossval
        from pipeline.district_allocation import _sealed_places
        t = registration(root)["test_set"]
        self.states = set(t["state_fips"]) - {"42"}
        self.excluded = set(t["excluded_counties"])
        self.sealed_places = _sealed_places()
        self.locked = set().union(*(set(map(str, crossval.locked(f))) for f in LOCKED_FAMILIES))

    def reason(self, st: str, county: str, fips: str | None, year: int) -> str | None:
        from pipeline.no_inspection import is_masked
        from pipeline.sealed import is_sealed
        if st == "42":
            return "pennsylvania"
        if st not in self.states:
            return "state_outside_universe"
        if county.endswith("000"):
            return "county_total"
        if county in self.excluded:
            return "excluded_county"
        if is_sealed(county, year):
            return "sealed_county_year"
        if f"state:{st}" in self.sealed_places or is_masked(st):
            return "sealed_or_masked_state"
        if fips and fips in self.sealed_places:
            return "sealed_place"
        if county in self.locked:
            return "locked_county"
        if not fips:
            return "no_fips_place"
        return None


def _path(kind: str, rr: str, year: int, raw: Path | None) -> Path:
    if kind == "annual":
        return (raw or ANNUAL_RAW) / f"{rr}{year}a.txt"
    base = raw or (TEST_RAW if year == TEST_YEAR else SEP_RAW)
    return base / f"{rr}{year % 100:02d}09y.txt"


def read_rows(kind: str, years, *, values: bool = True, tranches=("A", "B"), raw: Path | None = None, root: Path = ROOT,
              counts: dict | None = None) -> dict[int, list[dict]]:
    """Rows per year after the drops. values=False returns identifiers only. `counts` (optional) receives the number of
    rows dropped per reason (identifier counts only; nothing about their values)."""
    years = sorted({int(y) for y in years})
    check_request(kind, years, values=values, tranches=tranches, root=root)
    drops = _Drops(root)
    keep_tr = set(tranches)
    out: dict[int, list[dict]] = {}
    for y in years:
        rows: list[dict] = []
        for rr in REGIONS:
            with _path(kind, rr, y, raw).open(newline="", encoding="latin-1") as f:
                r = csv.reader(f)
                h = next(r)
                fc, pc, nc = h.index("FIPS Place"), h.index("Pop"), h.index("Place")
                for rec in r:
                    if len(rec) < 30 or not rec[0].strip().isdigit():
                        continue
                    st = rec[1].strip().zfill(2)
                    county = st + rec[3].strip().zfill(3)
                    fp = rec[fc].strip()
                    fips = st + fp.zfill(5) if fp and fp.strip("0") else None
                    why = drops.reason(st, county, fips, y)
                    if why is None and y == TEST_YEAR and tranche_of(st, root) not in keep_tr:
                        why = "closed_tranche"
                    if why:
                        if counts is not None:
                            counts[why] = counts.get(why, 0) + 1
                        continue  # dropped on identifiers: no value column of this row is parsed
                    pop = rec[pc].strip()
                    row = {"year": y, "state": st, "county": county, "fips": fips, "pop": int(pop) if pop.isdigit() else None,
                           "name": rec[nc].strip()}
                    if values:
                        imp = rec[-24:-12]  # imputed block: (bldgs, units, value) for 1, 2, 3-4, 5+
                        row["bldgs"] = {s: int(imp[3 * i]) for i, s in enumerate(SIZES)}
                        row["units"] = {s: int(imp[3 * i + 1]) for i, s in enumerate(SIZES)}
                    rows.append(row)
        out[y] = rows
    return out


def _download(url: str, dest: Path) -> dict:
    from pipeline import bandwidth, http
    with bandwidth.source("census_bps_place"):
        d = http.download(url, dest, timeout_s=900)
    return {"url": url, "path": str(dest.relative_to(ROOT)) if dest.is_relative_to(ROOT) else str(dest), "bytes": d["bytes"],
            "sha256": d["sha256"], "fetched_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds")}


def fetch_fit_files(years=FIT_YEARS) -> dict:
    """The September year-to-date place files of the fit window (outcome years 2010 to 2024 only)."""
    from pipeline.source_access import AccessRefused
    ys = sorted({int(y) for y in years})
    if any(y not in FIT_YEARS for y in ys):
        raise TestWindowRefused(f"fit files are outcome years {FIT_YEARS.start} to {FIT_YEARS.stop - 1} only (asked {ys})")
    rec = {"files": [], "refused": []}
    for y in ys:
        for rr, folder in REGIONS.items():
            url = f"{BPS_PLACE}{folder}/{rr}{y % 100:02d}09y.txt"
            try:
                rec["files"].append(_download(url, SEP_RAW / f"{rr}{y % 100:02d}09y.txt"))
            except (AccessRefused, RuntimeError, OSError) as e:  # final for this file: no mirror, no cache
                rec["refused"].append({"url": url, "why": str(e)[:300]})
    return rec


def fetch_test_files(root: Path = ROOT, tranches=("A",), dest: Path | None = None) -> dict:
    """The only path to a 2026 file (scoring only): unlock and start marker first, release archive off."""
    check_request("sep_ytd", [TEST_YEAR], values=True, tranches=tranches, root=root)
    os.environ.update({"GLASSBOX_ARCHIVE": "0"})  # E-189 amendment 1: the outcome bytes stay out of the release archive
    files = {}
    for rr, folder in REGIONS.items():
        url = f"{BPS_PLACE}{folder}/{rr}{TEST_YEAR % 100:02d}09y.txt"
        files[rr] = _download(url, (dest or root / "data/raw_asof/e193") / f"{rr}{TEST_YEAR % 100:02d}09y.txt")
    return {"release_archive": "off (GLASSBOX_ARCHIVE=0)", "files": files}


SOC_PUF = "https://www.census.gov/construction/chars/xls/soc25.xlsx"  # houses sold in 2025 (microdata page, read 2026-11-11)


def fetch_soc_puf(root: Path = ROOT, tranches=("A",), dest: Path | None = None) -> dict:
    """The Survey of Construction public use file for component P6: unseen until the score, so it is fetched only after
    the scoring unlock and the start marker hold (the same gate as the 2026 rows), with the release archive off."""
    check_request("sep_ytd", [TEST_YEAR], values=True, tranches=tranches, root=root)
    os.environ.update({"GLASSBOX_ARCHIVE": "0"})
    return _download(SOC_PUF, (dest or root / "data/raw_asof/e193") / "soc25.xlsx")


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["fetch-fit"]:
        r = fetch_fit_files()
        out = ROOT / "validation/builder_econ/e193/fit_outcome_files.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(r, indent=1) + "\n")
        print(f"{len(r['files'])} files, {len(r['refused'])} refused -> {out.relative_to(ROOT)}")
