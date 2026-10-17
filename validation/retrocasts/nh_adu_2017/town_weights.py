"""County weights for the New Hampshire 2017 ADU retrocast (D-101): each scored town's share of its county's
single-family detached homes, from the ACS 2011–2015 5-year release (public 2016-12-08, before the as-of date).

What:   Reads the release's New Hampshire sequence files (the same files the as-of build fetched into
        data/raw_asof/acs5_seq_2015) for counties (summary level 050) and county subdivisions (060, New Hampshire's
        towns), takes B25024 line 2 (1, detached; the line label is checked by the adapter) and writes
        town_weights.json: per town its county, detached homes and share of the county's.
Why:    The model runs counties; the outcome is town permit counts. Each town is scored as its county's gross ADUs ×
        the town's share of the county's single-family detached homes (one town per county here). Reads no outcome.
Usage:  PYTHONPATH=. uv run python validation/retrocasts/nh_adu_2017/town_weights.py
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from adapters.national import census_acs_seq as seq

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data/raw_asof/acs5_seq_2015"
OUT = Path(__file__).with_name("town_weights.json")
TOWNS = {"Londonderry": "33015", "Pelham": "33011"}  # town → county FIPS (Rockingham, Hillsborough)


def main() -> None:
    seq.KEEP_LEVELS = {"050", "060"}  # counties and county subdivisions (towns) of this release only
    df = seq.clean(RAW, {"fetch": {"vintage": 2015, "states": ["33"]}})
    names = {}
    with (RAW / "g20155nh.csv").open(encoding="latin-1") as f:
        for r in csv.reader(f):
            if r[2] == "060" and r[3] == "00":
                names[r[48].split("US")[1]] = r[49]
    out = {}
    for town, county in TOWNS.items():
        hits = [g for g, n in names.items() if g.startswith(county) and n.split(" town,")[0] == town]
        if len(hits) != 1:
            raise SystemExit(f"{town}: {len(hits)} county subdivisions named '{town} town' in {county}")
        t = df.filter(df["geoid"] == hits[0]).row(0, named=True)
        c = df.filter(df["geoid"] == county).row(0, named=True)
        out[town] = {"county": county, "subdivision_geoid": hits[0], "name": names[hits[0]],
                     "town_units_1_detached": t["units_1_detached"], "county_units_1_detached": c["units_1_detached"],
                     "weight": round(t["units_1_detached"] / c["units_1_detached"], 6)}
    OUT.write_text(json.dumps({"source": "ACS 2011–2015 5-year (released 2016-12-08), B25024 line 2 (1, detached), "
                                         "summary levels 050 and 060, New Hampshire sequence files",
                               "towns": out}, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
