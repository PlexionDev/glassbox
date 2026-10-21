"""Turbocharger T3 (E-174, D-240): national ACS 5-year county vintages 2009-2020 for the rolling-origin back-test.

What:   For each vintage, the sequence-based Summary File tables the model reads (adapters/national/census_acs_seq.py,
        the same reader as the retrocast as-of folders), for every state except the masked ones (D-157), fetched
        through pipeline.retrocast.build_acs -> pipeline.http (terms-and-robots guard, D-217; bandwidth caps, D-190).
        Raw files are cached in data/raw_asof/acs5_seq_<v>/ (git-ignored) and reused on later runs, so the download can
        be staged over several runs. Writes data/t3_acs/acs5_housing_<v>.parquet (county rows) and, per origin o = v + 1
        (ACS v is public by the time o's annual county permits are, May o + 1), data/t3_acs/origin_<o>/ with the four
        tables cli/turbo-t3.ts reads: acs5_housing (vintage v), county_land_area, permits_county_annual (years <= o) and
        treasury_yields_annual (full years <= o). data/t3_acs/manifest.json records every raw file's URL, bytes,
        SHA-256 and access date and each built file's SHA-256.
Approval: Paul, 2026-10-21: "Approve the ACS 2009-2020 county download (about 6 GB, through the checked pipeline, within
        the bandwidth limits, not committed) so T3 tests nationally."
Usage:  uv run --frozen python tools/turbo_t3_acs.py 2020 2019 ... [--skip-states 22]   (reruns reuse the cache; a state whose
        files the server refuses can be left out of a vintage, recorded in the manifest and declared in the registration)
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run as a script from the repository root
from adapters.national.census_acs_seq import STATE_DIRS
from pipeline.http import sha256_of
from pipeline.retrocast import build_acs
from pipeline.sealed import read_county_permits

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data/t3_acs"
MASKED = {"53", "37", "26", "30"}
STATES = sorted(s for s in STATE_DIRS if s not in MASKED)
P = ROOT / "data/processed"


def build(v: int, skip: set[str] = frozenset()) -> dict:
    states = [s for s in STATES if s not in skip]
    df, recs, newest = build_acs(v, states)
    counties = df.filter(pl.col("summary_level") == "050") if "summary_level" in df.columns else df.filter(pl.col("geoid").str.len_chars() == 5)
    if counties.filter(pl.col("geoid").str.slice(0, 2).is_in(list(MASKED))).height:
        raise SystemExit("masked state rows in the build (D-157)")
    found = counties["geoid"].str.slice(0, 2).n_unique()
    if found != len(states) or counties.height < 2800 - 70 * len(skip):
        raise SystemExit(f"ACS {v}: {found} states and {counties.height} counties built; expected {len(states)} states")
    for col in ("units_1_detached", "year_built_total", "built_1939_earlier", "median_value_usd", "median_gross_rent_usd", "median_household_income_usd", "household_income_p80_usd", "housing_units", "occupied"):
        filled = counties[col].is_not_null().mean()
        if filled < 0.98:
            raise SystemExit(f"ACS {v}: {col} filled for {filled:.1%} of counties")
    OUT.mkdir(parents=True, exist_ok=True)
    acs_path = OUT / f"acs5_housing_{v}.parquet"
    counties.write_parquet(acs_path, compression="snappy")
    o = v + 1
    od = OUT / f"origin_{o}"
    od.mkdir(exist_ok=True)
    counties.write_parquet(od / "acs5_housing.parquet", compression="snappy")
    pl.read_parquet(P / "county_land_area.parquet").write_parquet(od / "county_land_area.parquet", compression="snappy")
    read_county_permits(P / "permits_county_annual.parquet").filter(pl.col("year") <= o).write_parquet(od / "permits_county_annual.parquet", compression="snappy")  # sealed county-years dropped (D-087)
    pl.read_parquet(P / "treasury_yields_annual.parquet").filter(pl.col("year") <= o, ~pl.col("partial_year")).write_parquet(od / "treasury_yields_annual.parquet", compression="snappy")
    return {"vintage": v, "origin": o, "newest_year_built_band_from": newest, "states": len(states), "states_not_built": sorted(skip), "counties": counties.height,
            "built": {str(p.relative_to(ROOT)): sha256_of(p) for p in [acs_path, *sorted(od.glob("*.parquet"))]},
            "raw_files": len(recs), "raw_bytes": sum(int(r.get("bytes") or 0) for r in recs),
            "raw": [{k: r.get(k) for k in ("url", "bytes", "sha256", "cached")} for r in recs],
            "built_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}


if __name__ == "__main__":
    man_path = OUT / "manifest.json"
    man = json.loads(man_path.read_text()) if man_path.exists() else {"what": __doc__.split("\n\n")[0], "masked_states_left_out": sorted(MASKED), "vintages": {}}
    args = sys.argv[1:]
    skip = set(args[args.index("--skip-states") + 1].split(",")) if "--skip-states" in args else set()
    for arg in [a for i, a in enumerate(args) if a != "--skip-states" and (i == 0 or args[i - 1] != "--skip-states")]:
        v = int(arg)
        if not 2009 <= v <= 2020:
            raise SystemExit("vintages 2009-2020 only (Paul's approval)")
        rec = build(v, skip)
        man["vintages"][str(v)] = rec
        OUT.mkdir(parents=True, exist_ok=True)
        man_path.write_text(json.dumps(man, indent=1) + "\n")
        print(f"ACS {v}: {rec['counties']} counties, {rec['raw_files']} raw files, {rec['raw_bytes'] / 1e6:.0f} MB -> data/t3_acs/origin_{rec['origin']}")
