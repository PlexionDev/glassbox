"""P2.7 (E-181, D-269): counts of independently observed permit locations, and the P7 adequacy check (no registration).

What:   Census BPS annual place files 1990-2025 (data/raw/census_bps_place_national; fetched through pipeline.http and
        recorded in the release archive). Structure only: identifiers, county code, months reported, and whether the
        file carries FIPS place and population fields. No units, buildings or value column is read.
Seals:  sealed counties, sealed places (matched by FIPS place, or by the BPS 6-digit ID through the 2010+ files where
        a year has no FIPS place field), sealed states and masked states (D-157) are dropped on identifiers.
Then:   pipeline.protocol_v2.adequacy for P2.7 test (i) (actual county totals supplied) and test (ii) (county forecasts
        from the saved cycle_bias back-test, origins 2005-2020), with the 2020-2024 window kept or excluded.
Output: validation/p2/district_location_counts.json
Usage:  uv run --frozen python -m tools.p27_location_counts
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

from pipeline.district_allocation import RAW, REGIONS, _sealed_places, wholly_in_one_district
from pipeline.no_inspection import is_masked
from pipeline.protocol_v2 import adequacy, protocol_sha256
from pipeline.sealed import sealed_rules

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/p2/district_location_counts.json"
YEARS = range(1990, 2026)
HORIZON = 5


def _rows(y: int):
    for _, rr in REGIONS:
        with (RAW / f"{rr}{y}a.txt").open(newline="", encoding="latin-1") as f:
            r = csv.reader(f)
            h = next(r)
            fc = h.index("FIPS Place") if "FIPS Place" in h else None
            pc = h.index("Pop") if "Pop" in h else None
            mc = h.index("Number of")
            for rec in r:
                if len(rec) < 30 or not rec[0].strip().isdigit():
                    continue
                st = rec[1].strip().zfill(2)
                yield {"st": st, "county": st + rec[3].strip().zfill(3), "id6": st + rec[2].strip(),
                       "fips": st + rec[fc].strip().zfill(5) if fc is not None else None,
                       "pop": rec[pc].strip() if pc is not None else None, "months": rec[mc].strip()}, fc is not None, pc is not None


def counts() -> dict:
    sc = {r["prefix"] for r in sealed_rules()}
    sp = _sealed_places()
    id6_to_fips = {}
    for y in range(2010, 2026):
        for x, _, _ in _rows(y):
            if x["fips"]:
                id6_to_fips[x["id6"]] = x["fips"]
    per, counties_by_year = {}, {}
    for y in YEARS:
        n = {"rows_kept": 0, "rows_dropped_sealed_or_masked": 0, "rows_12_months_reported": 0}
        cnt = defaultdict(int)
        has_f = has_p = False
        for x, hf, hp in _rows(y):
            has_f, has_p = hf, hp
            fp = x["fips"] or id6_to_fips.get(x["id6"])
            if (any(x["county"].startswith(p) for p in sc) or (fp and fp in sp) or f"state:{x['st']}" in sp
                    or is_masked(x["st"]) or x["county"].endswith("000")):
                n["rows_dropped_sealed_or_masked"] += 1
                continue
            n["rows_kept"] += 1
            n["rows_12_months_reported"] += x["months"] == "12"
            cnt[x["county"]] += 1
        c2 = {c for c, k in cnt.items() if k >= 2}
        n.update({"counties_2plus_places": len(c2), "states": len({c[:2] for c in c2}),
                  "places_in_counties_2plus": sum(cnt[c] for c in c2),
                  "file_has_fips_place": has_f, "file_has_population": has_p})
        per[y] = n
        counties_by_year[y] = (n["places_in_counties_2plus"], sorted({c[:2] for c in c2}))
    return {"per_year": per, "_cy": counties_by_year}


def draft(origins: list[int], last: int, cy: dict) -> dict:
    ok = [o for o in origins if o + HORIZON <= last]
    rows = sum(cy[o + 1][0] for o in ok)
    states = sorted(set().union(*[set(cy[o + 1][1]) for o in ok])) if ok else []
    return {"experiment": "E-181", "gate": "noninferiority", "calibration_gating": True,
            "test_set": {"outcome": "BPS place permits as a share of the county's place permits, five-year windows",
                         "origins": origins, "horizon_years": HORIZON, "last_outcome_year": last, "rows": rows,
                         "state_fips": states, "groups": {}},
            "holdout": {"unit": "origin_block", "episodes": [], "states": []},
            "noninferiority": [{"id": "wis", "metric": "wis", "subset": "all_years", "level": "county", "margin": "wis_county"},
                               {"id": "bias", "metric": "bias", "subset": "all_years", "level": "county", "margin": "bias"},
                               {"id": "cov", "metric": "coverage", "subset": "all_years", "level": "county", "margin": "cov_county"},
                               {"id": "mix", "metric": "wis", "subset": "building_type", "level": "county", "margin": "wis_county"}]}


def main() -> int:
    c = counts()
    cy = c.pop("_cy")
    units = wholly_in_one_district()
    designs = {
        # test (i): history from 1990; an origin needs five prior years of place history (origin >= 1994)
        "test_i_2020_24_kept": (list(range(1994, 2021)), 2025),
        "test_i_2020_24_excluded": (list(range(1994, 2015)), 2019),
        # test (ii): county forecasts exist only at the cycle_bias origins 2005-2020
        "test_ii_2020_24_kept": (list(range(2005, 2021)), 2025),
        "test_ii_2020_24_excluded": (list(range(2005, 2015)), 2019),
    }
    res = {}
    for k, (o, last) in designs.items():
        a = adequacy(draft(o, last, cy))
        res[k] = {"origins": [min(o), max(o)], "last_outcome_year": last, "independent_periods": a["independent_periods"],
                  "macro_episodes_touched": a["macro_episodes_touched"], "pass_possible": a["pass_possible"],
                  "short": {x["component"]: {m: v for m, v in x["counts"].items() if v["have"] < v["need"]}
                            for x in a["components"] if not x["can_meet_minimums"]}}
    out = {"experiment": "E-181", "decision": "D-269", "what": __doc__.split("Output:")[0].strip(),
           "protocol_sha256": protocol_sha256(), "places_wholly_in_one_house_district_2020_blocks": len(units),
           "per_year": c["per_year"], "adequacy": res,
           "notes": ["files before 2008 carry no FIPS place and no population field: history-based shares use the BPS 6-digit ID",
                     "rows not reported for 12 months carry imputed figures, not observed locations",
                     "no registration: Paul rules on the holdout, place-level margins and test (ii) first"]}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    for k, v in res.items():
        print(k, v["independent_periods"], v["pass_possible"], v["short"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
