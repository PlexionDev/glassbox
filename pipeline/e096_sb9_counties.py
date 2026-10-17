"""E-096 non-Houston check: SB 9 activity across California counties against home values and the split pencil test.

What:   OBSERVED  homes given building permits in California's HCD Annual Progress Reports (Table A2, data.ca.gov
                  datastore; one aggregate SQL query, county totals only, no record requested) whose NOTES or
                  PROJECT_NAME mention SB 9 (`sb 9`, `sb-9`, `sb9`, not followed by a digit) or a lot split, with the
                  permit issued in the report year, report years 2022-2025; per 1,000 ACS single-family detached homes
                  (data/processed/acs5_housing.parquet). A lot-split-only count is reported, not scored.
        VALUES    ACS county median home value (same table).
        MECHANISM lever 2's split channel on California (`node cli/run.ts --state 06 --lot-size-cap ks_sb418`): the
                  county's split homes (gross, net of substitution, five-year p50) per 1,000 single-family detached
                  homes, with the E-096 value-based pencil test (after) and without it (E-095, before).
        Counties with at least 10,000 single-family detached homes; Spearman rank correlations with 90% bootstrap
        intervals over counties (2,000 resamples, seed 96).
Rule:   (pre-registered in E-096) PASS only if both hold: (a) Spearman(observed, county median value) has a 90%
        interval above 0 (the direction the pencil test claims); (b) Spearman(observed, after mechanism) >= 0.3 with a
        90% interval above 0. Reported: the same for the before mechanism; the log-log slope of observed on value.
Limits: jurisdictions tag SB 9 projects inconsistently (notes are free text); two-unit SB 9 projects are counted
        with lot splits; the ks_sb418 cap (3,000 sq ft) is not SB 9's (1,200 sq ft lots, at most two units per lot);
        the mechanism's county pattern also carries density-class lot shares.
Terms:  data.ca.gov lists "No restrictions on public use" (license not specified); aggregate county counts only, as
        for the existing hcd_apr_adu_county source (D-051). ACS: public domain.
Usage:  uv run --frozen python -m pipeline.e096_sb9_counties --raw <dir> --after outputs/w9c/after_06/run_06.json \
            --before outputs/w9c/before_06/run_06.json --out validation/experiments/e096/sb9_counties.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import urllib.request
from pathlib import Path
from urllib.parse import urlencode

import polars as pl

from pipeline.sealed import read_county_permits

ROOT = Path(__file__).resolve().parent.parent
RESOURCE = "fe505d9b-8c36-42ba-ba30-08bc4f34e022"
SB9 = r"sb[ -]?9([^0-9]|$)"
SPLIT = r"lot[ -]?split"
SQL = (
    f'SELECT "CNTY_NAME" county, SUM("NO_BUILDING_PERMITS") units, '
    f'SUM(CASE WHEN "NOTES" ~* \'{SPLIT}\' OR "PROJECT_NAME" ~* \'{SPLIT}\' THEN "NO_BUILDING_PERMITS" ELSE 0 END) split_units, COUNT(*) n '
    f'FROM "{RESOURCE}" WHERE "YEAR"::int BETWEEN 2022 AND 2025 AND LEFT("BP_ISSUE_DT1"::text,4)="YEAR"::text '
    f'AND ("NOTES" ~* \'{SB9}\' OR "PROJECT_NAME" ~* \'{SB9}\' OR "NOTES" ~* \'{SPLIT}\' OR "PROJECT_NAME" ~* \'{SPLIT}\') GROUP BY 1 ORDER BY 1'
)
MIN_SF = 10000
B, SEED = 2000, 96


def ranks(x: list[float]) -> list[float]:
    order = sorted(range(len(x)), key=lambda i: x[i])
    r = [0.0] * len(x)
    i = 0
    while i < len(x):
        j = i
        while j + 1 < len(x) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x: list[float], y: list[float]) -> float:
    rx, ry = ranks(x), ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    sy = math.sqrt(sum((b - my) ** 2 for b in ry))
    return sxy / (sx * sy) if sx > 0 and sy > 0 else float("nan")


def boot(x: list[float], y: list[float]) -> dict:
    rng = random.Random(SEED)
    n = len(x)
    vals = []
    for _ in range(B):
        idx = [rng.randrange(n) for _ in range(n)]
        v = spearman([x[i] for i in idx], [y[i] for i in idx])
        if v == v:
            vals.append(v)
    vals.sort()
    return {"rho": round(spearman(x, y), 3), "ci90": [round(vals[int(0.05 * len(vals))], 3), round(vals[int(0.95 * len(vals)) - 1], 3)], "resamples": len(vals)}


def mech(path: str) -> dict[str, float]:
    r = json.loads(Path(path).read_text())
    return {c["geoid"]: c["lot_splits_gross_homes_net_of_substitution_five_year"]["p50"] for c in r["lot_size_cap_scenario"]["by_county_factors"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--before", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    raw = Path(a.raw)
    raw.mkdir(parents=True, exist_ok=True)
    url = f"https://data.ca.gov/api/3/action/datastore_search_sql?{urlencode({'sql': SQL})}"
    f = raw / "hcd_apr_sb9_county.json"
    if not f.exists():
        urllib.request.urlretrieve(url, f)
    payload = json.loads(f.read_text())
    if not payload.get("success"):
        raise SystemExit(f"data.ca.gov query failed: {payload.get('error')}")
    obs = {r["county"].replace(" County", "").strip().upper(): (float(r["units"] or 0), float(r["split_units"] or 0), int(r["n"])) for r in payload["result"]["records"] if r["county"]}

    names = {}
    for r in read_county_permits(columns=["state_fips", "geoid", "county_name"]).filter(pl.col("state_fips") == "06").select("geoid", "county_name").unique().to_dicts():
        names[r["geoid"]] = str(r["county_name"]).replace(" County", "").strip().upper()
    acs = pl.read_parquet(ROOT / "data" / "processed" / "acs5_housing.parquet").filter(pl.col("state_fips") == "06")
    after, before = mech(a.after), mech(a.before)
    rows = []
    for r in acs.to_dicts():
        g = r["geoid"]
        sf = r["units_1_detached"] or 0
        if sf < MIN_SF or g not in names or g not in after or g not in before or not r["median_value_usd"]:
            continue
        u, su, n = obs.get(names[g], (0.0, 0.0, 0))
        rows.append({"geoid": g, "county": names[g], "sf_detached": sf, "median_value": r["median_value_usd"], "sb9_units": u, "lot_split_units": su, "records": n,
                     "observed_per_1000": u / sf * 1000, "after_per_1000": after[g] / sf * 1000, "before_per_1000": before[g] / sf * 1000})
    ob = [x["observed_per_1000"] for x in rows]
    res_value = boot(ob, [x["median_value"] for x in rows])
    res_after = boot(ob, [x["after_per_1000"] for x in rows])
    res_before = boot(ob, [x["before_per_1000"] for x in rows])
    pos = [x for x in rows if x["observed_per_1000"] > 0]
    lx, ly = [math.log(x["median_value"]) for x in pos], [math.log(x["observed_per_1000"]) for x in pos]
    mxl, myl = sum(lx) / len(lx), sum(ly) / len(ly)
    slope = sum((p - mxl) * (q - myl) for p, q in zip(lx, ly)) / sum((p - mxl) ** 2 for p in lx)
    a_ok = res_value["ci90"][0] > 0
    b_ok = res_after["rho"] >= 0.3 and res_after["ci90"][0] > 0
    out = {
        "experiment": "E-096", "decision": "D-132",
        "source": {"publisher": "California HCD, Housing Element APR data by jurisdiction and year (Table A2), data.ca.gov",
                   "query_url": url, "response_sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "terms": "No restrictions on public use (data.ca.gov); aggregate county counts only"},
        "counties": len(rows), "min_sf_detached": MIN_SF,
        "observed_total_sb9_units": sum(x["sb9_units"] for x in rows), "observed_total_lot_split_units": sum(x["lot_split_units"] for x in rows),
        "counties_with_any": len(pos),
        "spearman_observed_vs_median_value": res_value,
        "spearman_observed_vs_mechanism_after_E096": res_after,
        "spearman_observed_vs_mechanism_before_E095": res_before,
        "loglog_slope_observed_on_value_positive_counties": round(slope, 3),
        "rule": "PASS only if (a) the 90% interval of Spearman(observed, median value) is above 0 and (b) Spearman(observed, after mechanism) >= 0.3 with its 90% interval above 0",
        "result": {"a_value_direction": a_ok, "b_mechanism_pattern": b_ok, "verdict": "PASS" if a_ok and b_ok else "FAIL"},
        "rows": sorted(({k: (round(v, 4) if isinstance(v, float) else v) for k, v in x.items()} for x in rows), key=lambda x: x["county"]),
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ("counties", "counties_with_any", "observed_total_sb9_units", "observed_total_lot_split_units", "spearman_observed_vs_median_value", "spearman_observed_vs_mechanism_after_E096", "spearman_observed_vs_mechanism_before_E095", "loglog_slope_observed_on_value_positive_counties", "result")}, indent=1))


if __name__ == "__main__":
    main()
