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
