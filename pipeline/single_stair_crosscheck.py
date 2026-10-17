"""Crude cross-check for the single-stair lever (P1 lever 4; E-086, D-122). Reported, not gating.

What:   Mean homes per 5+ unit building permitted (Census BPS county table, 2015-2024) in the three U.S. jurisdictions
        that have long allowed single-stair apartment buildings of up to six stories (Seattle: King County, WA; New
        York City: its five counties; Honolulu: Honolulu County, HI; per Pew 2025), against a fixed list of large
        core counties whose codes required two stairs above three stories over the same years. Writes
        validation/single_stair_crosscheck.json (aggregates only).
Why:    No before/after data exist for the encoded statutes (2024-2026 laws; BPS does not record stairs or stories).
        If a single stair makes small 4-6 story buildings feasible, places that allow it should permit, on average,
        somewhat smaller 5+ unit buildings. A sign check of the mechanism, not of the lever's size.
Method: Per county group, sum units_5p and bldgs_5p over 2015-2024; mean = units ÷ buildings. The peer list was fixed
        at pre-registration (E-086). Sealed county-years (validation/sealed_county_years.json) are never read: the table
        is loaded through sealed.read_county_permits, and every group is checked against the seal rules.
Limits: Building size reflects land prices, zoning, the lot pattern and the market far more than stairs; Seattle's
        rule has floor-area limits; New York's housing is dominated by large buildings. Crude by design.
Usage:  uv run python -m pipeline.single_stair_crosscheck
"""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl

from pipeline import sealed

ROOT = Path(__file__).resolve().parent.parent
PERMITS = sealed.PERMITS  # the county permit table, read through sealed.read_county_permits (D-087)
OUT = ROOT / "validation/single_stair_crosscheck.json"
YEARS = (2015, 2024)
SINGLE_STAIR = {
    "Seattle (King County, WA)": ["53033"],
    "New York City (5 counties)": ["36005", "36047", "36061", "36081", "36085"],
    "Honolulu (Honolulu County, HI)": ["15003"],
}
# Large core counties of other big cities (two stairs above three stories over 2015-2024). Fixed before the run.
PEERS = {
    "Portland (Multnomah, OR)": ["41051"], "San Francisco (CA)": ["06075"], "Oakland (Alameda, CA)": ["06001"],
    "Los Angeles (CA)": ["06037"], "Denver (CO)": ["08031"], "Minneapolis (Hennepin, MN)": ["27053"],
    "Boston (Suffolk, MA)": ["25025"], "Philadelphia (PA)": ["42101"], "Washington (DC)": ["11001"],
    "Chicago (Cook, IL)": ["17031"], "Austin (Travis, TX)": ["48453"], "Atlanta (Fulton, GA)": ["13121"],
    "Pittsburgh (Allegheny, PA)": ["42003"], "Baltimore city (MD)": ["24510"], "San Diego (CA)": ["06073"],
}


def group_mean(df: pl.DataFrame, geoids: list[str]) -> dict:
    assert not any(sealed.is_sealed(g, y) for g in geoids for y in range(YEARS[0], YEARS[1] + 1)), "sealed county-year in a cross-check group"
    sub = df.filter(pl.col("geoid").is_in(geoids))
    units, bldgs = int(sub["units_5p"].sum()), int(sub["bldgs_5p"].sum())
    return {"geoids": geoids, "units_5p": units, "bldgs_5p": bldgs, "homes_per_building": round(units / bldgs, 1) if bldgs else None}


def main() -> None:
    every = [g for v in (*SINGLE_STAIR.values(), *PEERS.values()) for g in v]
    df = (sealed.read_county_permits(PERMITS, columns=["year", "geoid", "units_5p", "bldgs_5p"])
          .filter(pl.col("year").is_between(*YEARS) & pl.col("geoid").is_in(every)))
    ss = {k: group_mean(df, v) for k, v in SINGLE_STAIR.items()}
    peers = {k: group_mean(df, v) for k, v in PEERS.items()}
    pm = sorted(x["homes_per_building"] for x in peers.values() if x["homes_per_building"] is not None)
    median = pm[len(pm) // 2] if len(pm) % 2 else (pm[len(pm) // 2 - 1] + pm[len(pm) // 2]) / 2
    below = {k: (x["homes_per_building"] is not None and x["homes_per_building"] < median) for k, x in ss.items()}
    out = {
        "experiment": "E-086", "decision": "D-122", "years": list(YEARS),
        "source": "US Census Bureau, Building Permits Survey, county annual (the processed county permit table, sealed rows dropped at load; public domain)",
        "metric": "homes per 5+ unit building permitted (units_5p / bldgs_5p, summed over the years)",
        "single_stair_places": ss, "peer_counties": peers, "peer_median_homes_per_building": round(median, 1),
        "single_stair_below_peer_median": below,
        "reading": "reported, not gating: a sign check of the mechanism (smaller buildings where one stair is allowed), heavily confounded",
    }
    OUT.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({"peer_median": out["peer_median_homes_per_building"], **{k: v["homes_per_building"] for k, v in ss.items()}, "below": below}, indent=1))


if __name__ == "__main__":
    main()
