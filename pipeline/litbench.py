"""Literature benchmarks, model side (D-112 specs; D-115): the Glassbox forecast each validation/litbench spec asks for.

What:   One command per test, each writing validation/litbench/<test>/forecast.json (P10/P50/P90 or a committed table,
        run IDs, code commit, inputs hash, the spec's SHA-256) from runs of the pinned model (cli/run.ts):
          t2   Chicago 2013 TOD ordinance: the TOD benchmark for Cook County as of 2013-09-10 (as-of build through the
               retrocast harness into outputs/litbench/asof/, CTA stations open on 2013-09-11 in the City of Chicago,
               600 ft radius), the 2015 increment pro rata to 2015-09-24, scaled to the 2013-treated land.
          t9   93 metros: R_m = (P_shock − P_base) / P_base from today's production runs per state, with and without
               --demand-shock jobs=0.01,lf=0.01 (sealed county-years dropped from the permit table at load, D-087).
          t3   Austin ADUs: the ADU benchmark for Texas as of 2015-11-18 (refit overlay of pre-cutoff evidence), gross
               ADUs before substitution in Travis County 2016–2024 times the city's share of its single-family homes.
          t5   Houston lot size: the E-071 scenario on the D-098 as-of build and refit unchanged, horizon 2014–2020.
          s8   California 2017: checks the frozen files' SHA-256 and writes a frozen extract (no new run).
        `build <test>` / `refit <test>` run the retrocast harness's as-of build and refit for t2 and t3 with every
        output redirected to this worktree (outputs/litbench/asof/, data/raw_asof/, validation/litbench/refit/):
        shared data folders are never written.
Why:    Literature benchmarks are scored only if the forecast is fixed before the paper's estimate is unsealed
        (docs/LITERATURE-BENCHMARKS.md Part 2; D-112). The specs fix the quantity; this module computes it.
Usage:  uv run python -m pipeline.litbench {build|refit|t2|t9|t3|t5|s8} [test]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import subprocess
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent
LB = ROOT / "validation/litbench"
CASES = LB / "cases"
REFIT = LB / "refit"
ASOF = ROOT / "outputs/litbench/asof"
RUNS = ROOT / "outputs/litbench/runs"
PROCESSED = ROOT / "data/processed"
PINNED_MODEL_COMMIT = "39a9551"
# Everything a forecast depends on that lives in the repo besides this module and the litbench folder: none of it may
# differ from the pinned commit.
MODEL_PATHS = ["model", "cli", "adapters", "assumptions", "pipeline/retrocast.py", "pipeline/sealed.py", "package-lock.json", "uv.lock",
               "validation/sealed_county_years.json", "validation/retrocasts"]
SPEC_DIRS = {"t2": "t2_freemark_chicago_tod", "t9": "t9_saiz_elasticities", "t3": "t3_pew_austin", "t5": "t5_houston_lot_size", "s8": "s8_ucsd_adu"}
CASE_IDS = {"t2": "litbench_t2_chicago_tod_2013", "t3": "litbench_t3_austin_adu_2015"}


# --- shared ------------------------------------------------------------------------------------------------------
def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def check_pinned() -> str:
    """The code commit, after checking the model code is the pinned commit's and the tree is clean."""
    diff = subprocess.run(["git", "diff", "--quiet", PINNED_MODEL_COMMIT, "HEAD", "--", *MODEL_PATHS], cwd=ROOT).returncode
    if diff:
        raise SystemExit(f"model code differs from the pinned commit {PINNED_MODEL_COMMIT} ({', '.join(MODEL_PATHS)})")
    dirty = git("status", "--porcelain", "--", *MODEL_PATHS, "pipeline/litbench.py", "validation/litbench/cases", "validation/litbench/refit")
    if dirty:
        raise SystemExit(f"uncommitted changes in model or litbench inputs:\n{dirty}")
    return git("rev-parse", "HEAD")


def spec(test: str) -> tuple[dict, str]:
    p = LB / SPEC_DIRS[test] / "spec.json"
    return json.loads(p.read_text()), sha256(p)


def run_model(args: list[str], out_dir: Path, state: str) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["node", "cli/run.ts", "--state", state, "--sensitivity", "skip", "--out-dir", str(out_dir.relative_to(ROOT)), *args]
    subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True)
    run = json.loads((out_dir / f"run_{state}.json").read_text())
    run["_command"] = " ".join(cmd)
    return run


def inputs_hash(runs: list[dict]) -> str:
    """SHA-256 over every input table checksum the runs report (sorted, deduplicated)."""
    rows = sorted({f"{v.get('source')}|{v.get('table_sha256')}" for r in runs for v in r["reproduce"].get("data_versions", [])})
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def scale(q: dict, f: float, nd: int = 1) -> dict:
    return {k: round(q[k] * f, nd) for k in ("p10", "p50", "p90")}


def write_forecast(test: str, body: dict, runs: list[dict], code_commit: str, name: str = "forecast.json") -> Path:
    sp, sp_sha = spec(test)
    out = {
        "test_id": sp["test_id"], "decision": "D-115", "spec_decision": sp["decision"], "spec_sha256": sp_sha,
        "label": "tuning" if sp.get("tuning_case") else "literature benchmark (not a tuning case)",
        "written_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "code_commit": code_commit, "pinned_model_commit": PINNED_MODEL_COMMIT,
        "run_ids": sorted({r["run_id"] for r in runs}), "inputs_sha256": inputs_hash(runs) if runs else None,
        "blindness": "Written by the model agent (D-115) before any sealed estimate was opened; the sealed file, docs/LITERATURE-BENCHMARKS.md, "
                     "docs/EVIDENCE-BASE.md, validation/evidence/ and the paper were not read.",
        **body,
    }
    p = LB / SPEC_DIRS[test] / name
    p.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {p.relative_to(ROOT)} (sha256 {sha256(p)})")
    return p


# --- as-of build and refit through the retrocast harness, redirected into this worktree ---------------------------
def harness():
    import pipeline.retrocast as rc
    rc.CASES, rc.ASOF_ROOT, rc.CASE_OUT = CASES, ASOF, REFIT
    rc.RAW_ROOT = ROOT / "data/raw_asof"  # this worktree's own download cache (data/raw_asof is not a shared link here)
    for p in (rc.RAW_ROOT, ASOF):
        if p.is_symlink():
            raise SystemExit(f"{p} is a link to shared data; refusing to write there")
    return rc


def build(test: str) -> None:
    rc = harness()
    out = rc.build(CASE_IDS[test])
    if test == "t2":
        t2_rail_stops(out)


def refit(test: str) -> None:
    harness().refit(CASE_IDS[test])


# --- T2: Chicago TOD ---------------------------------------------------------------------------------------------
CTA_NTD = "50066"
# CTA stations outside the City of Chicago (the ordinance is the city's): Evanston, Wilmette, Skokie, Oak Park, Forest
# Park, Cicero, Rosemont. Stations on the city line (Austin Blvd, Harlem Ave O'Hare branch, Cicero Ave on the Pink Line)
# are kept: their station areas are partly in the city.
CTA_OUTSIDE_CITY = {"South Boulevard", "Main", "Dempster", "Davis", "Foster", "Noyes", "Central-Purple", "Linden",
                    "Oakton-Skokie", "Dempster-Skokie", "Oak Park-Blue", "Harlem-Forest Park", "Forest Park", "Oak Park-Green",
                    "Ridgeland", "Harlem-Green", "Harlem/Lake (Harlem Av entry)", "Harlem/Lake (Marion St entry)", "54th/Cermak", "Rosemont"}
# Opened after 2013-09-11 (CTA): Cermak-McCormick Place (2015-02-08), Washington/Wabash (2017-08-31), Damen on the
# Green Line (2024). Randolph/Wabash and Madison/Wabash were open in 2013 but are absent from today's table (closed
# 2015 and 2017); they are not added back (both lie within about 600 ft of Washington/Wabash, Adams/Wabash or Lake).
CTA_OPENED_AFTER = {"Cermak-McCormick Place": "2015-02-08", "Washington/Wabash": "2017-08-31", "Damen-Green": "2024-07-08"}
DEDUPE_MILES = 0.06  # stops of one station (several lines, several entrances) within ~320 ft are one station area
TREATED_SQMI = {"density_class": 0.53, "parking_class": 4.51}  # spec geography.treated (paper Table 2)
RADIUS_MILES = 600 / 5280
T2_WINDOW = (dt.date(2013, 9, 11), dt.date(2015, 9, 24))
T2_DISTRICTS = 16


def _miles(a_lat: float, a_lon: float, b_lat: float, b_lon: float) -> float:
    """Haversine miles, as model/src/tod.ts milesBetween."""
    r = math.pi / 180
    h = math.sin((b_lat - a_lat) * r / 2) ** 2 + math.cos(a_lat * r) * math.cos(b_lat * r) * math.sin((b_lon - a_lon) * r / 2) ** 2
    return 2 * 3958.8 * math.asin(min(1.0, math.sqrt(h)))


def chicago_2013_stops(src: Path) -> tuple[pl.DataFrame, dict]:
    stops = pl.read_parquet(src).filter(pl.col("ntd_id") == CTA_NTD)
    names = set(stops["stop_name"].to_list())
    missing = sorted((set(CTA_OUTSIDE_CITY) | set(CTA_OPENED_AFTER)) - names)
    if missing:
        raise SystemExit(f"T2: expected CTA stops not in rail_stops: {missing}")
    kept = stops.filter(~pl.col("stop_name").is_in(sorted(CTA_OUTSIDE_CITY | set(CTA_OPENED_AFTER))) & ~pl.col("street_running")).sort("stop_id")
    stations: list[dict] = []
    for r in kept.iter_rows(named=True):
        hit = next((s for s in stations if _miles(s["lat"], s["lon"], r["lat"], r["lon"]) <= DEDUPE_MILES), None)
        if hit:
            hit["merged"].append(r["stop_name"])
        else:
            stations.append({**r, "merged": [r["stop_name"]]})
    df = pl.DataFrame([{k: s[k] for k in stops.columns} for s in stations]).select(stops.columns)
    note = {"cta_stops_in_table": stops.height, "removed_outside_city": sorted(CTA_OUTSIDE_CITY), "removed_opened_after_2013_09_11": CTA_OPENED_AFTER,
            "not_added_back": "Randolph/Wabash and Madison/Wabash (open in 2013, closed 2015/2017, absent from today's table)",
            "stops_kept": kept.height, "stations_after_merging_stops_within_miles": DEDUPE_MILES, "stations": df.height,
            "merged_groups": [s["merged"] for s in stations if len(s["merged"]) > 1]}
    return df, note


def t2_rail_stops(out: Path) -> None:
    """Replace the as-of folder's rail_stops (today's national table, copied by the build) with the 2013 CTA stations."""
    df, note = chicago_2013_stops(out / "rail_stops.parquet")
    df.write_parquet(out / "rail_stops.parquet", compression="snappy")
    man = json.loads((out / "asof_manifest.json").read_text())
    man["tables"]["rail_stops"] = {"status": "static_edited", "note": "today's National Transit Map stops cut to CTA stations in the City of Chicago "
                                   "open on 2013-09-11 (pipeline/litbench.py chicago_2013_stops)", "sha256": sha256(out / "rail_stops.parquet"), "edit": note}
    (out / "asof_manifest.json").write_text(json.dumps(man, indent=1, ensure_ascii=False) + "\n")
    print(f"T2 rail stops: {note['stations']} stations ({note['stops_kept']} stops kept of {note['cta_stops_in_table']})")


def station_land(data: Path, max_density: float) -> dict:
    """Port of model/src/tod.ts stationAreas for Cook County: homes and land within the radius, with and without the
    density cap (tracts at or above max_density homes per sq mi left out)."""
    stops = pl.read_parquet(data / "rail_stops.parquet").filter(~pl.col("street_running"))
    tracts = pl.read_parquet(data / "tract_housing.parquet").filter(pl.col("geoid") == "17031")
    circle = math.pi * RADIUS_MILES ** 2
    out = {"capped": {"homes": 0.0, "land_sqmi": 0.0, "tracts": 0}, "uncapped": {"homes": 0.0, "land_sqmi": 0.0, "tracts": 0}}
    pts = list(zip(stops["lat"].to_list(), stops["lon"].to_list()))
    for t in tracts.iter_rows(named=True):
        land, hu = t["land_sqmi"], t["housing_units"] or 0
        if not land or land <= 0:
            continue
        reach = RADIUS_MILES + math.sqrt(land / math.pi)
        near = sum(1 for la, lo in pts if _miles(t["lat"], t["lon"], la, lo) <= reach)
        if near == 0:
            continue
        share = min(1.0, near * circle / land)
        for k in ("capped", "uncapped"):
            if k == "capped" and hu / land >= max_density:
                continue
            out[k]["homes"] += hu * share
            out[k]["land_sqmi"] += land * share
            out[k]["tracts"] += 1
    return {k: {kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in v.items()} for k, v in out.items()}


def t2() -> None:
    code = check_pinned()
    cid = CASE_IDS["t2"]
    case = json.loads((CASES / f"{cid}.json").read_text())
    data, refit_dir = ASOF / cid, REFIT / cid
    base = ["--as-of", case["as_of_date"], "--data-dir", str(data.relative_to(ROOT)), "--refit", str(refit_dir.relative_to(ROOT)),
            "--set", f"horizon_start_year={case['horizon_start_year']}", "--set", f"tod_radius_miles={RADIUS_MILES:.6f}"]
    r15 = run_model([*base, "--score-years", "2015-2015"], RUNS / "t2/y2015", "17")
    r1415 = run_model([*base, "--score-years", "2014-2015"], RUNS / "t2/y2014_2015", "17")
    tod = next(s for s in r15["scenarios"] if s["scenario"] == "tod_benchmark")
    inc15 = r15["score_years"]["scenarios"]["tod_benchmark"]["increment_net"]
    if r15["score_years"]["scenarios"]["tod_benchmark"]["increment_net"] != r1415["score_years"]["scenarios"]["tod_benchmark"]["increment_net"] \
            or tod["increment_vs_baseline"]["by_year"][0] != {"p10": 0, "p50": 0, "p90": 0}:
        raise SystemExit("T2: the TOD increment in model year 2014 is not zero; the window rule below assumes it is")
    counties = [c for c in tod["counties"] if any(c["five_year_total"][k] for k in ("p10", "p50", "p90"))]
    if [c["geoid"] for c in counties] != ["17031"]:
        raise SystemExit(f"T2: TOD increments outside Cook County: {[c['geoid'] for c in counties]}")
    land = station_land(data, tod["excluded_tracts_at_or_above_homes_per_sqmi"])
    if abs(land["capped"]["homes"] - tod["station_area_homes"]) > 1:
        raise SystemExit(f"T2: station-area port disagrees with the run ({land['capped']['homes']} vs {tod['station_area_homes']})")
    treated = sum(TREATED_SQMI.values())
    f_land = treated / land["uncapped"]["land_sqmi"]
    s, e = T2_WINDOW
    share_2015 = ((e - dt.date(2015, 1, 1)).days + 1) / 365
    share_2013 = ((dt.date(2013, 12, 31) - s).days + 1) / 365
    days = (e - s).days
    q = days / 91.3125
    primary = scale(inc15, share_2015 * f_land)
    per_dq = lambda x, qq: scale(x, 1 / T2_DISTRICTS / qq, 4)
    body = {
        "headline": f"Glassbox TOD increment on the 2013-treated land, 2013-09-11 to 2015-09-24: median {primary['p50']:.0f} units "
                    f"(80% range {primary['p10']:.0f}-{primary['p90']:.0f}); {per_dq(primary, q)['p50']:.2f} units per planning district per quarter",
        "forecast": {
            "quantity": "increment in new residential units permitted on the 2013-treated land attributable to the 2013 ordinance, 2013-09-11 to 2015-09-24",
            "primary_units": primary,
            "per_district_quarter": {**per_dq(primary, q), "districts": T2_DISTRICTS, "quarters": round(q, 4),
                                     "quarters_rule": f"(2015-09-24 minus 2013-09-11 = {days} days) / 91.3125, the spec's formula"},
            "per_district_year": {**per_dq(primary, q / 4), "years": round(q / 4, 4)},
            "per_district_quarter_at_spec_stated_Q_8_46": {**per_dq(primary, 8.46), "note": "the spec states Q = 8.46, but its own formula gives "
                                                           f"{q:.3f} ({days} days); both are given, the formula's value is the committed one"},
        },
        "method": {
            "scenario": "TOD benchmark (model/src/benchmarks.ts runTodBenchmark), Illinois as-of run, Cook County the only county with station areas",
            "as_of": {"date": case["as_of_date"], "acs": "ACS 2007-2011 5-year (the 2008-2012 release came out in December 2013)",
                      "bps_last_year": 2012, "build": "pipeline.retrocast build through pipeline/litbench.py (outputs redirected to outputs/litbench/asof/)",
                      "refit": f"validation/litbench/refit/{cid}/ (range errors from back-tests ending by 2012; overlay: σ and ADU priors from the Houston 2013 case)"},
            "reform_parameters": {"radius_miles": round(RADIUS_MILES, 6), "radius_note": "600 ft for every station",
                                  "pedestrian_streets": "not modelled (no Pedestrian Street layer); the 1,200 ft reach on Pedestrian Streets enters only through the treated-land scaling below"},
            "stations": json.loads((data / "asof_manifest.json").read_text())["tables"]["rail_stops"]["edit"],
            "treated_land": {
                "rule": "station-area homes scaled to the treated land: increment x (treated land / modelled station-area land without the density cap)",
                "treated_sqmi": TREATED_SQMI, "treated_total_sqmi": treated,
                "modelled_station_area": land, "factor": round(f_land, 4),
                "why": "the model's tract-disk approximation counts every tract within reach of a station, so its station-area land (all tracts, "
                       "no density cap) is the denominator consistent with its homes; tracts above the density cap stay at zero increment (D-053), "
                       "as the model treats them; no zoning-district filter is possible (B/C/D/M parcels cannot be selected)",
            },
            "window": {"model_years": r15["forecast_years"], "rule": "2013 share after 11 September (model year 2013 is a simulated bridge year, not a "
                       "forecast year, and the TOD ramp's first year is zero) + 2014 (zero: first ramp year) + 2015 pro rata to 2015-09-24",
                       "share_2013": round(share_2013, 4), "share_2013_used": 0, "share_2015": round(share_2015, 4)},
            "model_2015_increment_cook": inc15,
            "rounding": "run outputs are whole units before scaling (±0.5 unit)",
        },
        "secondary_by_class": {
            "rule": "proportional to land (the TOD scenario prices a mid-rise upzoning and cannot separate density from parking effects)",
            "density_class": scale(primary, TREATED_SQMI["density_class"] / treated),
            "parking_class": scale(primary, TREATED_SQMI["parking_class"] / treated),
        },
        "variants_reported_not_committed": {
            "full_2015_literal_reading": scale(inc15, f_land),
            "treated_land_over_capped_land": scale(inc15, share_2015 * treated / land["capped"]["land_sqmi"]),
            "density_class_land_only": scale(inc15, share_2015 * TREATED_SQMI["density_class"] / land["uncapped"]["land_sqmi"]),
        },
        "disclosures": [
            "Comparison group: the paper's estimate is relative to 2015-treated parcels; Glassbox's increment is relative to its own no-reform baseline.",
            "TOD parameters (five-year share of stock, anchor pencil share, density cap) are production values; their evidence includes post-2013 studies.",
            "rail_stops is today's National Transit Map table cut to 2013 CTA stations; tract and county homes are 2010 Census.",
            "Market factor relative to Montgomery County, MD (as-of ACS 2007-2011 for both).",
            "The TOD back-test is on the Stage D deferred list; this run uses the existing TOD scenario unchanged (no model change).",
        ],
        "runs": [{"run_id": r["run_id"], "command": r["_command"]} for r in (r15, r1415)],
    }
    write_forecast("t2", body, [r15, r1415], code)


# --- T9: metro demand-shock response ----------------------------------------------------------------------------
T9_DATA = ROOT / "outputs/litbench/t9_data"
T9_SHOCK = "jobs=0.01,lf=0.01"


def t9_data() -> tuple[Path, int]:
    """Today's processed tables with the sealed county-years dropped from the county permit table at load (D-087): every
    other file is a link to data/processed (read only), the permit table a filtered copy. Only row counts of sealed rows
    are taken."""
    from pipeline.sealed import drop_sealed, sealed_expr
    T9_DATA.mkdir(parents=True, exist_ok=True)
    for f in PROCESSED.iterdir():
        dest = T9_DATA / f.name
        if f.name == "permits_county_annual.parquet":
            continue
        if not dest.exists() and not dest.is_symlink():
            dest.symlink_to(f.resolve())
    full = pl.read_parquet(PROCESSED / "permits_county_annual.parquet")
    n_sealed = full.select(sealed_expr().sum()).item()
    drop_sealed(full).write_parquet(T9_DATA / "permits_county_annual.parquet", compression="snappy")
    return T9_DATA, n_sealed


def ct_overlap(old_counties: list[str]) -> dict[str, float]:
    """Connecticut planning region -> share of its 2010 homes in the given 1999 counties (towns summed with the Census
    town-to-region crosswalk, as adapters/national/census_counties_2010.py does)."""
    from adapters.national.census_bps import CROSSWALK, parse_crosswalk
    from adapters.national.census_counties_2010 import TOWNS, _gazetteer
    raw = ROOT / "data/raw_asof/counties_2010"
    region_of = {town: region for town, (region, _) in parse_crosswalk(raw / CROSSWALK).items()}
    towns = _gazetteer(raw / TOWNS).filter(pl.col("geoid").str.starts_with("09") & ~pl.col("geoid").str.ends_with("00000"))
    towns = towns.with_columns(region=pl.col("geoid").str.slice(5, 5).replace_strict(region_of, default=None), old=pl.col("geoid").str.slice(0, 5))
    if towns["region"].null_count():
        raise SystemExit("T9: Connecticut towns with no planning region")
    g = towns.group_by("region").agg(total=pl.col("housing_units").sum(), inside=pl.col("housing_units").filter(pl.col("old").is_in(old_counties)).sum())
    return {r["region"]: r["inside"] / r["total"] for r in g.iter_rows(named=True) if r["inside"] > 0}


def t9() -> None:
    code = check_pinned()
    sp, _ = spec("t9")
    data, n_sealed = t9_data()
    metros = sp["metros"]
    if len(metros) != 93:
        raise SystemExit(f"T9: spec lists {len(metros)} metros, expected 93")
    states = sorted({g[:2] for m in metros for g in m["county_fips_1999"]})
    runs, med = [], {"base": {}, "shock": {}}
    excluded: dict[str, list] = {}
    for st in states:
        for kind, extra in (("base", []), ("shock", ["--demand-shock", T9_SHOCK])):
            r = run_model(["--data-dir", str(data.relative_to(ROOT)), *extra], RUNS / f"t9/{kind}/{st}", st)
            runs.append(r)
            for c in r["baseline"]["counties"]:
                med[kind][c["geoid"]] = c["five_year_total"]["p50"]
            excluded[st] = [e.get("geoid") if isinstance(e, dict) else e for e in r.get("excluded_counties", [])]
        print(f"T9 state {st}: {len(med['base'])} counties so far", flush=True)
    hu = dict(pl.read_parquet(PROCESSED / "decennial_occupancy_county.parquet").filter(pl.col("year") == 2020).select("geoid", "housing_units").iter_rows())
    rows = []
    for m in metros:
        olds = m["county_fips_1999"]
        weights = {g: 1.0 for g in olds if not g.startswith("09")}
        ct: dict[str, float] = {}
        if any(g.startswith("09") for g in olds):
            ct = ct_overlap([g for g in olds if g.startswith("09")])
            weights.update(ct)
        have = {g: w for g, w in weights.items() if g in med["base"] and g in med["shock"]}
        missing = sorted(set(weights) - set(have))
        pb = sum(med["base"][g] * w for g, w in have.items())
        ps = sum(med["shock"][g] * w for g, w in have.items())
        ct_ok = not any(g.startswith("09") for g in missing)  # Connecticut's 1999 counties are covered when every overlapping region has a result
        cov_den = sum(hu.get(g, 0) for g in olds)
        cov_num = sum(hu.get(g, 0) for g in olds if (g.startswith("09") and ct_ok) or g in have)
        rows.append({"metro": m["metro"], "area_code_1999": m["area_code_1999"], "counties": len(olds),
                     "counties_used": sorted(have), **({"ct_planning_region_overlap": {k: round(v, 4) for k, v in sorted(ct.items())}} if ct else {}),
                     "counties_missing": missing, "housing_units_2020_covered_share": round(cov_num / cov_den, 4) if cov_den else None,
                     "p_base": pb, "p_shock": ps, "R": round((ps - pb) / pb, 6) if pb > 0 else None})
    rs = [r["R"] for r in rows if r["R"] is not None]
    body = {
        "headline": f"R_m computed for {len(rs)} of 93 metros (median R {sorted(rs)[len(rs) // 2]:.4f}); compared with the sealed elasticities by rank only",
        "forecast": {"quantity": "R_m = (P_shock - P_base) / P_base, P = sum over the metro's counties of the median five-year baseline permit total",
                     "table": rows},
        "method": {
            "model": "today's production settings and data (cli/run.ts, default horizon), one run per state with and without the shock, --sensitivity skip (no effect on the baseline)",
            "shock": f"--demand-shock {T9_SHOCK} (one percentage point more annual job and labour-force growth in every county)",
            "states": states,
            "sealed_county_years": f"dropped from the county permit table at load (D-087, validation/sealed_county_years.json): {n_sealed} rows, values never read; "
                                   "a county missing years is left out of the run by the model (excluded_counties)",
            "excluded_counties_by_state": {k: v for k, v in excluded.items() if v},
            "connecticut": "1999 NECMA counties mapped to the 2022 planning regions with the Census town-to-region crosswalk "
                           "(ct_cou_to_cousub_crosswalk.txt); each region's median is weighted by the share of its 2010 homes (Gazetteer towns) in the metro's 1999 counties",
            "coverage": "share of the metro's 2020 Census housing units (decennial_occupancy_county, 1999 county codes) in counties with a result; Connecticut counted as covered when every overlapping region has a result",
            "p_values": "sums of county medians (not the median of the sum), as the spec defines",
        },
        "runs": [{"run_id": r["run_id"], "command": r["_command"]} for r in runs],
    }
    write_forecast("t9", body, runs, code)
    # The spec names this file for the committed output; same content.
    src = LB / SPEC_DIRS["t9"] / "forecast.json"
    (LB / SPEC_DIRS["t9"] / "glassbox_forecast.json").write_bytes(src.read_bytes())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=["build", "refit", "t2", "t9", "t3", "t5", "s8"])
    ap.add_argument("test", nargs="?")
    a = ap.parse_args()
    if a.command in ("build", "refit"):
        if a.test not in CASE_IDS:
            raise SystemExit(f"{a.command}: test must be one of {', '.join(CASE_IDS)}")
        (build if a.command == "build" else refit)(a.test)
    else:
        globals()[a.command]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
