"""City permit-level truth: registry, guards and measures (W2, D-107).

What:   `load(city, y0, y1, purpose)` returns the canonical permit table of one city (adapters/city_permits/) after
        three guards, then writes it under outputs/city_permits/ (git-ignored; never data/processed):
        1. Sealing (D-083, D-087, D-102): a city inside a sealed place (fresh_cases.json sealed_places, every entry,
           pre-registered or not) or a sealed county (validation/sealed_county_years.json) is refused for every year:
           its portal is never contacted.
        2. Outcome gate: for each retrocast case on the city (a place case with the city's FIPS, or a state case in the
           city's state), a read touching the case's years from its reform year on is allowed only once the case's
           score.json is committed and unchanged (informational re-scores), or at scoring time for a case whose
           pre-registration named this source (`at_scoring_case`, through the may_load_outcomes gate).
        3. ADU lock (D-082): in California, the 21 hold-out counties are refused in every year and every county in the
           final-test years (2024–2025); reads also pass through pipeline.crossval.assert_adu_final_untouched.
        `measure(df, name)` turns the table into a case outcome; `truth_for_case(case)` says which source and measure a
        case's ADU or conversion outcome uses where one exists (the D-107 rule); `calibration_rule()` evaluates the
        pre-registered rule for using permit-level truth in ADU-uptake calibration.
Why:    docs/WEAKNESSES.md W2; E-076.
Usage:  uv run python -m pipeline.city_permits <city> <y0> <y1> [--purpose ...]
"""

from __future__ import annotations

import argparse
import datetime as dt
import importlib
import json
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/city_permits"
RAW = OUT / "raw"
READ_LOG = OUT / "read_log.jsonl"

# Usable adapters (open licence, scriptable). Portals catalogued but not usable are in data-catalog (D-107 table).
ADAPTERS = {
    "san_francisco": "adapters.city_permits.san_francisco",
    "minneapolis": "adapters.city_permits.minneapolis",
    "austin": "adapters.city_permits.austin",
    "houston": "adapters.city_permits.houston",
}
# Dropped from use (D-299, Paul 2026-10-25): the adapter code stays for its parsing tests; loading it is refused.
DROPPED = {
    "pittsburgh": "D-299: WPRDC kept out (its site data-use agreement needs click-through acceptance and adds an indemnity "
                  "clause); city_permits_pittsburgh is dropped from use and Census BPS remains the Pittsburgh source",
}
ADU_MEASURES = ("adu_gross",)
CONVERSION_STRUCTURES = ("2-4",)


def adapter(city: str):
    if city in DROPPED:
        raise SystemExit(f"{city}: dropped from use ({DROPPED[city]})")
    if city not in ADAPTERS:
        raise SystemExit(f"{city}: no usable city permit adapter (usable: {', '.join(ADAPTERS)}); see data-catalog for the rest")
    return importlib.import_module(ADAPTERS[city])


# --- guards ------------------------------------------------------------------------------------------------------
def sealed_reason(city: dict) -> str | None:
    """Why the city's portal must not be read at all, or None."""
    from pipeline.retrocast import place_seals
    from pipeline.sealed import sealed_rules
    for s in place_seals():
        if city["state"] == s["state"] and (s["fips_place"] is None or city["place_fips"][2:] == s["fips_place"]):
            return f"sealed place ({s['case_id']}, fresh_cases.json sealed_places)"
    for r in sealed_rules():  # a 2-digit prefix seals the whole state
        if city["county_fips"].startswith(r["prefix"]) or city["state"] == r["prefix"]:
            return f"sealed county ({r['case_id']}, validation/sealed_county_years.json)"
    return None


def linked_cases(city: dict) -> list[dict]:
    """Retrocast cases whose outcome this city's permits measure: place cases on the city, state cases in its state."""
    from pipeline.retrocast import CASES
    out = []
    for p in sorted(CASES.glob("*.json")):
        c = json.loads(p.read_text())
        if c.get("label") == "smoke":
            continue
        place = c.get("place") or {}
        if place.get("geoid") == city["place_fips"] or (not place and c.get("state") == city["state"]):
            out.append(c)
    return out


def case_scored(case_id: str) -> bool:
    """score.json committed and unchanged, for a case whose prereg passes the outcome gate."""
    from pipeline.retrocast import CASE_OUT, _committed_unchanged, may_load_outcomes
    p = CASE_OUT / case_id / "score.json"
    return may_load_outcomes(case_id) and p.exists() and _committed_unchanged(p)


def prereg_names_permit_truth(case_id: str, city_id: str) -> bool:
    """The case's pre-registration names THIS city's permit source as its primary outcome."""
    from pipeline.retrocast import CASE_OUT
    p = CASE_OUT / case_id / "prereg.json"
    t = json.loads(p.read_text()).get("permit_level_truth") or {} if p.exists() else {}
    return t.get("source") == f"city_permits:{city_id}" and t.get("role") == "primary"


def outcome_years(case: dict) -> tuple[int, int]:
    """The years a case's outcome may come from: its reform year to the end of its outcome window (or later)."""
    y_ref = int(case["reform_date"][:4])
    return y_ref, 9999


def check_allowed(city: dict, y0: int, y1: int, at_scoring_case: str | None = None) -> list[str]:
    """Raise SystemExit when a guard refuses; else the list of gates passed (for the read log)."""
    from pipeline.retrocast import may_load_outcomes
    why = sealed_reason(city)
    if why:
        raise SystemExit(f"{city['id']}: {why}: its portal is never read (D-083/D-087)")
    passed = []
    if city["state"] == "06":
        from pipeline.crossval import adu_final_test, locked
        spec, held = adu_final_test(), set(locked("adu_uptake"))
        if city.get("county_name", "") in held:
            raise SystemExit(f"{city['id']}: {city.get('county_name')} County is an ADU hold-out county (D-051, D-082): never read")
        final_all = spec.get("all_counties_years", [])
        if final_all and y1 >= min(final_all):
            raise SystemExit(f"{city['id']}: {min(final_all)} on is the ADU final test set for every California county (D-082)")
        passed.append("D-082 lock")
    for c in linked_cases(city):
        a, b = outcome_years(c)
        if y1 < a or y0 > b:
            continue
        if case_scored(c["id"]):
            passed.append(f"{c['id']} scored")
        elif at_scoring_case == c["id"] and may_load_outcomes(c["id"]) and prereg_names_permit_truth(c["id"], city["id"]):
            passed.append(f"{c['id']} scoring (prereg names permit-level truth)")
        else:
            raise SystemExit(f"{city['id']} {y0}–{y1}: outcome years of {c['id']} are sealed until its score.json is committed "
                             f"(or, for a new case, until scoring under a pre-registration that names this source)")
    return passed


def load(city_id: str, y0: int, y1: int, purpose: str, at_scoring_case: str | None = None, refetch: bool = False) -> pl.DataFrame:
    mod = adapter(city_id)
    city = mod.CITY
    # Whole-file sources (one spreadsheet or a fixed archive) download every year they hold whatever is asked for:
    # the gate covers the years the fetch actually pulls, not only y0..y1.
    f0, f1 = city.get("file_years", (y0, y1))
    gates = check_allowed(city, min(y0, f0), max(y1, f1), at_scoring_case)  # before any request reaches the portal
    raw = RAW / city_id
    raw.mkdir(parents=True, exist_ok=True)
    marker = raw / f".fetched_{y0}_{y1}"
    if refetch or not marker.exists():
        mod.fetch(raw, y0, y1)
        marker.write_text(dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds") + "\n")
    df = mod.clean(raw, y0, y1)
    if city["state"] == "06":
        from pipeline.crossval import assert_adu_final_untouched
        assert_adu_final_untouched(df.with_columns(pl.lit(city["county_name"]).alias("county_name")), f"city permits {city_id}")
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{city_id}_{y0}_{y1}.parquet"
    df.write_parquet(out)
    with READ_LOG.open("a") as f:
        f.write(json.dumps({"time": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "city": city_id,
                            "years": [y0, y1], "purpose": purpose, "gates": gates, "rows": df.height}) + "\n")
    return df


# --- measures ----------------------------------------------------------------------------------------------------
def _issued(df: pl.DataFrame) -> pl.DataFrame:
    return df.filter(pl.col("status") != "other")


def measure(df: pl.DataFrame, name: str) -> dict:
    """A case outcome from the canonical table, with its breakdown. Totals only."""
    if name == "units_2_4_incl_conversions":
        d = _issued(df).filter(pl.col("structure").is_in(["2", "3-4"]))
        by = {wc: int(d.filter(pl.col("work_class") == wc)["units_added"].sum()) for wc in sorted(set(d["work_class"]))}
        return {"value": int(d["units_added"].sum()), "by_work_class": by,
                "by_structure": {st: int(d.filter(pl.col("structure") == st)["units_added"].sum()) for st in sorted(set(d["structure"]))},
                "new_buildings_only": by.get("new_building", 0),
                "adu_units_reported_separately": int(_issued(df).filter(pl.col("structure") == "adu")["units_added"].sum()),
                "conversions_recorded_on_1_unit_occupancy": int(_issued(df).filter((pl.col("structure") == "1") & (pl.col("work_class") == "conversion"))["units_added"].sum()),
                "by_year": {int(y): int(v) for y, v in d.group_by("year").agg(pl.col("units_added").sum()).sort("year").iter_rows()}}
    if name == "adu_units":
        d = _issued(df).filter(pl.col("structure") == "adu")
        return {"value": int(d["units_added"].sum()), "permits": int(d["permits"].sum()),
                "by_type": {t: int(d.filter(pl.col("adu_type") == t)["units_added"].sum()) for t in sorted(set(d["adu_type"]))},
                "by_year": {int(y): int(v) for y, v in d.group_by("year").agg(pl.col("units_added").sum()).sort("year").iter_rows()}}
    if name == "units_1_city_summary":
        d = df.filter((pl.col("structure") == "1") & (pl.col("granularity") == "monthly_summary"))
        return {"value": int(d["units_added"].sum()), "what": "single-family permits applied for (city monthly summary)",
                "by_year": {int(y): int(v) for y, v in d.group_by("year").agg(pl.col("units_added").sum()).sort("year").iter_rows()}}
    if name == "units_1":
        d = _issued(df).filter(pl.col("structure") == "1")
        return {"value": int(d["units_added"].sum())}
    raise ValueError(f"unknown measure {name}")


def city_for_place(geoid: str) -> str | None:
    for cid in ADAPTERS:
        if importlib.import_module(ADAPTERS[cid]).CITY["place_fips"] == geoid:
            return cid
    return None


def truth_for_case(case: dict) -> dict | None:
    """The D-107 rule: an ADU or conversion-sensitive (2–4 unit) place case whose city has a usable permit-level
    adapter is scored on it. None when the case is not ADU/conversion-sensitive or no permit-level source exists."""
    f, place = case.get("forecast") or {}, case.get("place") or {}
    is_adu = f.get("measure") in ADU_MEASURES or "adu" in (place.get("components") or [])
    is_conv = place.get("structure") in CONVERSION_STRUCTURES
    if not (is_adu or is_conv) or not place.get("geoid"):
        return None
    cid = city_for_place(place["geoid"])
    if not cid or importlib.import_module(ADAPTERS[cid]).CITY.get("summary_only") or sealed_reason(adapter(cid).CITY):
        return None  # a sealed city's portal is never read, so it cannot be a case's truth
    return {"source": f"city_permits:{cid}", "measure": "adu_units" if is_adu else "units_2_4_incl_conversions",
            "rule": "D-107: ADU and conversion outcomes use permit-level truth where a usable city source exists; the BPS figure is reported beside it"}


# --- calibration rule (E-076, pre-registered) ---------------------------------------------------------------------
def calibration_rule(tuning_counties: list[str]) -> dict:
    """Permit-level truth replaces HCD county counts in ADU-uptake calibration only if a usable adapter with ADU types
    covers EVERY tuning county the fit uses, and no hold-out county-year is read (D-082)."""
    from pipeline.crossval import locked
    covered = sorted({importlib.import_module(m).CITY.get("county_name") for m in ADAPTERS.values()} & set(tuning_counties))
    held = sorted(set(tuning_counties) & set(locked("adu_uptake")))
    adopt = bool(tuning_counties) and len(covered) == len(set(tuning_counties)) and not held
    return {"adopt": adopt, "tuning_counties": len(set(tuning_counties)), "covered_by_permit_level_truth": covered,
            "hold_out_counties_in_list": held,
            "why": "adopted" if adopt else f"permit-level ADU-by-type truth covers {len(covered)} of {len(set(tuning_counties))} tuning counties"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("city", choices=sorted(ADAPTERS))
    ap.add_argument("y0", type=int)
    ap.add_argument("y1", type=int)
    ap.add_argument("--purpose", default="manual")
    ap.add_argument("--refetch", action="store_true")
    a = ap.parse_args()
    df = load(a.city, a.y0, a.y1, a.purpose, refetch=a.refetch)
    print(f"{a.city} {a.y0}–{a.y1}: {df.height} rows → {OUT / f'{a.city}_{a.y0}_{a.y1}.parquet'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
