"""E-096: home values beyond Houston's Inner Loop relative to the city and to Harris County (input to the T5 run).

What:   Mean value of owner-occupied homes (ACS 2017-2021 5-year, table-based Summary File: B25082 aggregate value /
        B25003 owner-occupied units) for (a) Houston city (place 4835000), (b) Harris County, (c) Houston inside an
        approximate Loop 610 polygon (pipeline/houston_loop610_share.py LOOP_610): Harris County tracts whose 2021
        Gazetteer internal point lies inside the polygon, less West University Place and Southside Place (separate
        cities inside the Loop), and (d) Houston beyond the Loop = (a) - (c), by aggregates. Medians cannot be
        subtracted, so the ratio of means beyond/city is the input: the T5 run gives the beyond-Loop area the
        reference's median value times this ratio. Also the B25077 medians of the city and the county.
Why:    E-096 routes lot splits through the pencil test against Houston's citywide market; T5 asks what the test gives
        for the area beyond the Inner Loop. The Census data are public domain; aggregate tables only.
Limits: 2017-2021 values (after the 2013 reform; the paper's tract values were from 2000), all owner-occupied homes
        (condominiums and townhouses included), a polygon approximation, tracts assigned by internal point.
Usage:  uv run --frozen python -m pipeline.e096_houston_values --raw <dir> --out validation/experiments/e096/houston_values.json
        (<dir> receives the downloads; never data/processed).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import urllib.request
from pathlib import Path

from pipeline.houston_loop610_share import LOOP_610, inside

BASE = "https://www2.census.gov/programs-surveys/acs/summary_file/2021/table-based-SF/data/5YRData/"
FILES = {
    "b25082": BASE + "acsdt5y2021-b25082.dat",
    "b25003": BASE + "acsdt5y2021-b25003.dat",
    "b25077": BASE + "acsdt5y2021-b25077.dat",
    "tracts": "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2021_Gazetteer/2021_gaz_tracts_48.txt",
}
CITY, COUNTY = "1600000US4835000", "0500000US48201"
EXCLUDE_PLACES = {"1600000US4877956": "West University Place city", "1600000US4869272": "Southside Place city"}


def fetch(raw: Path) -> dict[str, dict]:
    raw.mkdir(parents=True, exist_ok=True)
    meta = {}
    for k, url in FILES.items():
        p = raw / url.rsplit("/", 1)[1]
        if not p.exists():
            urllib.request.urlretrieve(url, p)
        meta[k] = {"url": url, "file": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    return meta


def table(path: Path, cols: list[str], keep) -> dict[str, list[float]]:
    out = {}
    with path.open() as f:
        head = f.readline().rstrip("\n").split("|")
        idx = [head.index(c) for c in cols]
        for line in f:
            r = line.rstrip("\n").split("|")
            if keep(r[0]):
                out[r[0]] = [float(r[i]) if r[i] not in ("", "null") else float("nan") for i in idx]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    raw = Path(a.raw)
    meta = fetch(raw)
    pts = {}
    with (raw / meta["tracts"]["file"]).open() as f:
        f.readline()
        for line in f:
            r = line.split("\t")
            if r[1].startswith("48201"):
                pts["1400000US" + r[1]] = (float(r[6]), float(r[7]))
    keep = lambda g: g in (CITY, COUNTY) or g in EXCLUDE_PLACES or g in pts
    agg = table(raw / meta["b25082"]["file"], ["B25082_E001"], keep)
    own = table(raw / meta["b25003"]["file"], ["B25003_E002"], keep)
    med = table(raw / meta["b25077"]["file"], ["B25077_E001"], lambda g: g in (CITY, COUNTY))
    inner_tracts = [g for g, (lat, lon) in pts.items() if inside(lat, lon, LOOP_610) and g in agg and g in own]
    s = lambda gs, t: sum(t[g][0] for g in gs if t[g][0] == t[g][0])
    inner_agg = s(inner_tracts, agg) - s(EXCLUDE_PLACES, agg)
    inner_own = s(inner_tracts, own) - s(EXCLUDE_PLACES, own)
    city_agg, city_own = agg[CITY][0], own[CITY][0]
    cty_agg, cty_own = agg[COUNTY][0], own[COUNTY][0]
    mean = {"city": city_agg / city_own, "harris": cty_agg / cty_own, "inner_loop_houston": inner_agg / inner_own,
            "beyond_loop_houston": (city_agg - inner_agg) / (city_own - inner_own)}
    out = {
        "experiment": "E-096", "decision": "D-132",
        "sources": meta, "acs": "American Community Survey 2017-2021 5-year, table-based Summary File (U.S. Census Bureau, public domain)",
        "inner_loop_tracts": len(inner_tracts), "excluded_places_inside_loop": EXCLUDE_PLACES,
        "owner_occupied_homes": {"city": city_own, "harris": cty_own, "inner_loop_houston": inner_own, "beyond_loop_houston": city_own - inner_own},
        "mean_value_owner_occupied": {k: round(v) for k, v in mean.items()},
        "median_value_b25077": {"city": med[CITY][0], "harris": med[COUNTY][0]},
        "ratios": {
            "beyond_loop_to_city_mean": round(mean["beyond_loop_houston"] / mean["city"], 4),
            "inner_loop_to_city_mean": round(mean["inner_loop_houston"] / mean["city"], 4),
            "city_to_harris_median": round(med[CITY][0] / med[COUNTY][0], 4),
            "city_to_harris_mean": round(mean["city"] / mean["harris"], 4),
        },
        "use": "ls_split_value_ratio_place (E-096 Houston refit) = beyond_loop_to_city_mean; the run's reference (citywide Houston) is Harris County's ACS median (city_to_harris_median shows how close the county is to the city)",
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("inner_loop_tracts", "owner_occupied_homes", "mean_value_owner_occupied", "median_value_b25077", "ratios")}, indent=1))


if __name__ == "__main__":
    main()
