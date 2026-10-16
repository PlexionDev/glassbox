"""Stage B1: why the lots-based building estimate misses (Allegheny ≈ 3× too high) — error attribution.

What:   For the 1,108 steadily building tuning counties (cli/calibrate-cost.ts --attribution), the hide-one
        estimate of single-family permits is level × share that pencils × single-family lots. This splits the
        miss by stage: (1) pencil-share response — does building per lot rise with the share that pencils as the
        model assumes (slope 1)? (2) exposure — do single-family lots, or growth in households, describe where
        homes get built? (3) county traits that line up with the misses (density class, pre-1940 stock, household
        and labour-force growth, vacancy); (4) whether urban counties share Allegheny's overestimate.
Inputs: validation/diagnostics/building_attribution_rows.json; data/processed/{acs5_housing, county_land_area,
        decennial_occupancy_county, laus_county_annual}.parquet.
Output: validation/diagnostics/building_attribution.json and .md
Usage:  uv run python -m pipeline.building_attribution
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from statistics import median

import polars as pl

from pipeline.attribution import spearman, within_slope

ROOT = Path(__file__).resolve().parent.parent
P = ROOT / "data/processed"


def main() -> int:
    rows = json.loads((ROOT / "validation/diagnostics/building_attribution_rows.json").read_text())["rows"]
    acs = pl.read_parquet(P / "acs5_housing.parquet").select("geoid", "housing_units", "built_1939_earlier", "year_built_total",
                                                             "vacant_for_rent", "vacant_for_sale", "occupied")
    land = pl.read_parquet(P / "county_land_area.parquet").select("geoid", "land_sqmi")
    occ = pl.read_parquet(P / "decennial_occupancy_county.parquet").pivot(on="year", index="geoid", values="occupied")
    lf = pl.read_parquet(P / "laus_county_annual.parquet").filter(pl.col("year").is_in([2015, 2024])).pivot(on="year", index="geoid", values="labor_force")
    cov = {r["geoid"]: r for r in acs.join(land, on="geoid").join(occ.rename({"2010": "occ10", "2020": "occ20"}), on="geoid", how="left")
           .join(lf.rename({"2015": "lf15", "2024": "lf24"}), on="geoid", how="left").iter_rows(named=True)}
    out_rows = []
    for r in rows:
        c = cov.get(r["geoid"])
        if not c or not c["land_sqmi"]:
            continue
        dens = c["housing_units"] / c["land_sqmi"]
        out_rows.append({**r, "class": "urban" if dens >= 750 else "suburban" if dens >= 75 else "rural",
                         "pre1940": (c["built_1939_earlier"] or 0) / max(1, c["year_built_total"] or 1),
                         "hh_growth_2010_20": (c["occ20"] / c["occ10"]) ** 0.1 - 1 if c["occ10"] and c["occ20"] else None,
                         "lf_growth_2015_24": (c["lf24"] / c["lf15"]) ** (1 / 9) - 1 if c["lf15"] and c["lf24"] else None,
                         "vacancy": ((c["vacant_for_rent"] or 0) + (c["vacant_for_sale"] or 0)) / max(1, (c["occupied"] or 0) + (c["vacant_for_rent"] or 0) + (c["vacant_for_sale"] or 0)),
                         "permits_per_lot": r["observed"] / r["lots"]})
    rs = [r for r in out_rows if r["hh_growth_2010_20"] is not None and r["lf_growth_2015_24"] is not None]
    miss = [r["log_miss"] for r in rs]
    # (1) pencil response within class: log(permits per lot) on log(P), model assumes slope 1.
    pr = [r for r in rs if r["p_pencil"] > 0]  # P = 0 rounds away in a few deep-gap counties
    b, se, n = within_slope([math.log(r["p_pencil"]) for r in pr], [math.log(r["permits_per_lot"]) for r in pr], [r["class"] for r in pr])
    # (2) exposure: how well lots vs household growth line up with permits (rank correlation with permits).
    hh_added = [max(0.0, r["hh_growth_2010_20"]) * r["households"] for r in rs]
    expo = {"single-family lots": round(spearman([r["lots"] for r in rs], [r["observed"] for r in rs]), 3),
            "households added per year 2010-20": round(spearman(hh_added, [r["observed"] for r in rs]), 3)}
    screen = {k: round(spearman([r[k] for r in rs], miss), 3) for k in ("pre1940", "hh_growth_2010_20", "lf_growth_2015_24", "vacancy", "p_pencil")}
    by_class = {k: {"n": len(v), "median_log_miss": round(median(v), 3), "factor": round(math.exp(median(v)), 2)}
                for k in ("rural", "suburban", "urban") for v in [[r["log_miss"] for r in rs if r["class"] == k]] if v}
    urban = sorted((r for r in rs if r["class"] == "urban"), key=lambda r: r["log_miss"])
    alle = next((r for r in rs if r["geoid"] == "42003"), None)
    out = {"description": __doc__.split("\n\n")[0], "counties": len(rs),
           "pencil_response_within_class": {"slope": round(b, 3), "se": round(se, 3), "model_assumes": 1.0},
           "exposure_rank_correlation_with_permits": expo, "screening_rank_correlation_with_miss": screen, "bias_by_class": by_class,
           "allegheny": alle, "urban_counties_most_overestimated": [{k: u[k] for k in ("geoid", "observed", "estimate", "log_miss", "pre1940", "hh_growth_2010_20")} for u in urban[:12]],
           "urban_share_overestimated_2x_or_more": round(sum(u["log_miss"] <= -math.log(2) for u in urban) / max(1, len(urban)), 3)}
    (ROOT / "validation/diagnostics/building_attribution.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


def exposure_test() -> dict:
    """E-040: hide-one-county and hide-one-state errors for three exposures (level refit without the held-out unit)."""
    rows = json.loads((ROOT / "validation/diagnostics/building_attribution_rows.json").read_text())["rows"]
    acs = pl.read_parquet(P / "acs5_housing.parquet").select("geoid", "housing_units", "built_1939_earlier", "year_built_total")
    land = pl.read_parquet(P / "county_land_area.parquet").select("geoid", "land_sqmi")
    occ = pl.read_parquet(P / "decennial_occupancy_county.parquet").pivot(on="year", index="geoid", values="occupied").rename({"2010": "o10", "2020": "o20"})
    cov = {r["geoid"]: r for r in acs.join(land, on="geoid").join(occ, on="geoid").iter_rows(named=True)}
    rs = []
    for r in rows:
        c = cov.get(r["geoid"])
        if not c or not c["land_sqmi"] or not c["o10"] or not c["o20"]:
            continue
        dens = c["housing_units"] / c["land_sqmi"]
        pre = (c["built_1939_earlier"] or 0) / max(1, c["year_built_total"] or 1)
        hh_add = max((c["o20"] - c["o10"]) / 10, 0.001 * r["households"])
        rs.append({**r, "class": "urban" if dens >= 750 else "suburban" if dens >= 75 else "rural",
                   "X": {"lots": r["lots"], "households_added": hh_add, "lots_x_post1940": r["lots"] * (1 - pre)}})
    out = {}
    base_err: dict[str, dict] = {}
    for name in ("lots", "households_added", "lots_x_post1940"):
        def err_for(group_key):
            e = {}
            for r in rs:
                rest = [q for q in rs if group_key(q) != group_key(r)]
                A = sum(q["observed"] for q in rest) / sum(q["p_pencil"] * q["X"][name] for q in rest)
                e[r["geoid"]] = math.log((r["observed"] + 0.5) / (A * r["p_pencil"] * r["X"][name] + 0.5))
            return e
        ec = err_for(lambda q: q["geoid"])
        es = err_for(lambda q: q["geoid"][:2])
        base_err[name] = {"county": ec, "state": es}
        out[name] = {"hide_one_county_mae": round(sum(abs(x) for x in ec.values()) / len(ec), 4),
                     "hide_one_state_mae": round(sum(abs(x) for x in es.values()) / len(es), 4),
                     "median_miss_by_class": {k: round(median([ec[r["geoid"]] for r in rs if r["class"] == k]), 3) for k in ("rural", "suburban", "urban")},
                     "allegheny_miss": round(ec.get("42003", float("nan")), 3)}
    for name in ("households_added", "lots_x_post1940"):
        for mode in ("county", "state"):
            d = {}
            for g in base_err["lots"][mode]:
                d.setdefault(g[:2], []).append(abs(base_err["lots"][mode][g]) - abs(base_err[name][mode][g]))
            sm = [sum(v) / len(v) for v in d.values()]
            mu = sum(sm) / len(sm)
            se = math.sqrt(sum((x - mu) ** 2 for x in sm) / (len(sm) - 1) / len(sm))
            out[name][f"improvement_vs_lots_{mode}"] = {"mean": round(mu, 4), "se_state_clustered": round(se, 4)}
    res = {"description": "E-040: exposure for new single-family building (value-gap building diagnostic)", "counties": len(rs), "exposures": out}
    (ROOT / "validation/diagnostics/building_exposure_test.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    return res


def type_level_test() -> dict:
    """E-041: one building level per county type vs one shared level (hide-one county and state)."""
    rows = json.loads((ROOT / "validation/diagnostics/building_attribution_rows.json").read_text())["rows"]
    acs = pl.read_parquet(P / "acs5_housing.parquet").select("geoid", "housing_units", "built_1939_earlier", "year_built_total")
    land = pl.read_parquet(P / "county_land_area.parquet").select("geoid", "land_sqmi")
    cov = {r["geoid"]: r for r in acs.join(land, on="geoid").iter_rows(named=True)}
    rs = []
    for r in rows:
        c = cov.get(r["geoid"])
        if not c or not c["land_sqmi"]:
            continue
        dens = c["housing_units"] / c["land_sqmi"]
        pre = (c["built_1939_earlier"] or 0) / max(1, c["year_built_total"] or 1)
        rs.append({**r, "class": "urban" if dens >= 750 else "suburban" if dens >= 75 else "rural", "X": {"lots": r["lots"], "lots_x_post1940": r["lots"] * (1 - pre)}})

    def errs(xname: str, by_type: bool, group) -> dict[str, float]:
        e = {}
        for r in rs:
            rest = [q for q in rs if group(q) != group(r) and (not by_type or q["class"] == r["class"])]
            A = sum(q["observed"] for q in rest) / sum(q["p_pencil"] * q["X"][xname] for q in rest)
            e[r["geoid"]] = math.log((r["observed"] + 0.5) / (A * r["p_pencil"] * r["X"][xname] + 0.5))
        return e

    def compare(a: dict, b: dict) -> dict:
        d = {}
        for g in a:
            d.setdefault(g[:2], []).append(abs(a[g]) - abs(b[g]))
        sm = [sum(v) / len(v) for v in d.values()]
        mu = sum(sm) / len(sm)
        return {"mean": round(mu, 4), "se_state_clustered": round(math.sqrt(sum((x - mu) ** 2 for x in sm) / (len(sm) - 1) / len(sm)), 4)}

    county = lambda q: q["geoid"]
    state = lambda q: q["geoid"][:2]
    base_c, base_s = errs("lots", False, county), errs("lots", False, state)
    out = {}
    for xname in ("lots", "lots_x_post1940"):
        ec, es = errs(xname, True, county), errs(xname, True, state)
        out[xname] = {"hide_one_county_mae": round(sum(map(abs, ec.values())) / len(ec), 4), "hide_one_state_mae": round(sum(map(abs, es.values())) / len(es), 4),
                      "improvement_vs_single_level_lots_county": compare(base_c, ec), "improvement_vs_single_level_lots_state": compare(base_s, es),
                      "median_miss_by_class": {k: round(median([ec[r["geoid"]] for r in rs if r["class"] == k]), 3) for k in ("rural", "suburban", "urban")},
                      "allegheny_miss": round(ec["42003"], 3)}
    res = {"description": "E-041: building level per county type", "counties": len(rs),
           "single_level_lots": {"hide_one_county_mae": round(sum(map(abs, base_c.values())) / len(base_c), 4), "hide_one_state_mae": round(sum(map(abs, base_s.values())) / len(base_s), 4)},
           "per_type": out}
    (ROOT / "validation/diagnostics/building_type_level_test.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    return res
