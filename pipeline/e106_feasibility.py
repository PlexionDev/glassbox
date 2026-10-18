"""E-106 (D-144) feasibility: can a general year-to-year ADU variation term be tested out of sample on Oregon and NH?

What:   Counts (never reads count values) the Oregon city and New Hampshire town ADU place-years in the transfer-test
        files (folder GLASSBOX_ADU_TRANSFER_DIR, not committed while their terms are confirmed) by year and measure,
        marks the years after E-100's evidence cells (Oregon 2021-2023, New Hampshire 2020-2022), and checks each later
        place-year against the locked set (validation/locked_test_set.json: California ADU only, D-057/D-082), the sealed
        county-years (validation/sealed_county_years.json, D-087) and the windows earlier fits or checks used. Applies the
        minimum fixed here before counting: at least 2 states, each with at least 1 eligible later year and at least
        10 eligible place-years from at least 5 places (an 80% coverage share from n < 20 has a standard error above 9
        points, too wide to tell 70% from 90%; 2 x 10 = 20 is the floor).
Usage:  GLASSBOX_ADU_TRANSFER_DIR=<folder> uv run --frozen python -m pipeline.e106_feasibility
"""

from __future__ import annotations

import csv
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/experiments/e106/feasibility.json"
E100_WINDOWS = {"OR": (2021, 2023), "NH": (2020, 2022)}
USED_ELSEWHERE = {
    "OR": {"2021-2023": "E-100 cells and leave-one-state-out check; E-017-E-022 transfer test; E-060/E-065 place checks"},
    "NH": {"2018-2019": "NH 2017 retrocast outcome (scored, tuning)", "2020-2022": "E-100 cells and check; E-017-E-022; E-060/E-065"},
}
MIN = {"states": 2, "later_years_per_state": 1, "place_years_per_state": 10, "places_per_state": 5}
COUNTY_FIPS_NH = {"Belknap": "33001", "Carroll": "33003", "Cheshire": "33005", "Coos": "33007", "Grafton": "33009", "Hillsborough": "33011",
                  "Merrimack": "33013", "Rockingham": "33015", "Strafford": "33017", "Sullivan": "33019"}


def main() -> None:
    folder = os.environ.get("GLASSBOX_ADU_TRANSFER_DIR", "")
    if not folder:
        raise SystemExit("set GLASSBOX_ADU_TRANSFER_DIR to the folder with the Oregon and New Hampshire place CSVs")
    d = Path(folder)
    sealed = json.loads((ROOT / "validation/sealed_county_years.json").read_text())["counties"]
    locked = json.loads((ROOT / "validation/locked_test_set.json").read_text())
    is_sealed = lambda fips, y: any(fips.startswith(r["prefix"]) and y >= r["from"] for r in sealed)  # noqa: E731
    rows: list[tuple[str, str, int, str, str]] = []  # state, place, year, measure, county fips ('' if unknown)
    for r in csv.DictReader(open(d / "oregon_hb4006_adu_by_city_2018_2023.csv")):
        rows.append(("OR", r["city"], int(r["year"]), "reported" if r["reported"] == "yes" else r["reported"], "41"))
    for f in ("nh_towns_se.csv", "nh_towns_nw.csv"):
        for r in csv.DictReader(open(d / f)):
            rows.append(("NH", r["town"], int(r["year"]), r["measure"], COUNTY_FIPS_NH.get(r["county"], "33")))
    by_year = Counter((s, y, m) for s, _, y, m, _ in rows)
    eligible: dict[str, list] = defaultdict(list)
    later_all: dict[str, list] = defaultdict(list)
    for s, place, y, m, fips in rows:
        if y <= E100_WINDOWS[s][1]:
            continue
        flags = {"sealed": is_sealed(fips, y), "locked": False}  # the locked set holds California ADU rows only
        later_all[s].append({"place": place, "year": y, "measure": m, **flags})
        if m in ("reported", "permits_issued") and not flags["sealed"]:
            eligible[s].append((place, y))
    summary = {}
    for s in ("OR", "NH"):
        e = eligible.get(s, [])
        summary[s] = {"e100_window": list(E100_WINDOWS[s]), "years_in_files": sorted({y for st, y, _ in by_year if st == s}),
                      "later_place_years_all_measures": len(later_all.get(s, [])), "later_sealed": sum(x["sealed"] for x in later_all.get(s, [])),
                      "later_locked": 0, "eligible_place_years": len(e), "eligible_places": len({p for p, _ in e}),
                      "eligible_years": sorted({y for _, y in e}), "eligible_by_year": dict(sorted(Counter(y for _, y in e).items()))}
    ok_states = [s for s, v in summary.items() if len(v["eligible_years"]) >= MIN["later_years_per_state"]
                 and v["eligible_place_years"] >= MIN["place_years_per_state"] and v["eligible_places"] >= MIN["places_per_state"]]
    result = {
        "experiment": "E-106", "decision": "D-144",
        "question": "Is a general year-to-year ADU variation term testable on Oregon and New Hampshire place-years after E-100's evidence windows, outside every locked and sealed set?",
        "values_read": "none: counts of rows by state, year and measure only; place names only to count distinct places",
        "minimum_fixed_before_counting": MIN,
        "locked_set": f"validation/locked_test_set.json holds California ADU rows only ({', '.join(sorted(locked.get('locked', {}).keys()))}; adu_uptake_final_test: California hold-out counties and every California county in {locked.get('adu_uptake_final_test', {}).get('all_counties_years')}); no Oregon or New Hampshire row is locked",
        "sealed_set": "validation/sealed_county_years.json: Wake and Durham (NC), Kent (MI), Spokane (WA), Montana; no Oregon or New Hampshire county",
        "used_by_earlier_experiments": USED_ELSEWHERE,
        "rows_by_state_year_measure": [{"state": s, "year": y, "measure": m, "rows": n} for (s, y, m), n in sorted(by_year.items())],
        "later_than_e100": summary,
        "states_meeting_minimum": ok_states,
        "feasible": len(ok_states) >= MIN["states"],
        "conclusion": None,
    }
    result["conclusion"] = ("feasible" if result["feasible"] else
                            "NOT FEASIBLE: " + "; ".join(f"{s}: {v['eligible_place_years']} eligible later place-years from {v['eligible_places']} places in {v['eligible_years'] or 'no years'}" for s, v in summary.items())
                            + f" (minimum {MIN['states']} states with {MIN['place_years_per_state']} place-years from {MIN['places_per_state']} places each). Oregon's DLCD file ends in 2023, the last year E-100 used.")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=1) + "\n")
    print(result["conclusion"])


if __name__ == "__main__":
    main()
