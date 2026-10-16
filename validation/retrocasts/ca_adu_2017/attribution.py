"""Error attribution for the scored California 2017 ADU retrocast (after scoring; tuning case, D-075).

What:   Splits the pre-registered statewide gross (median 12,618, 2018–2019) across counties in proportion to each
        county's modelled ADU increment (the ramp has the same shape in every county), and compares with HCD ADU
        permits by county, uptake type (as-of 2010 tract densities), year and home value. Writes attribution.json.
Usage:  uv run python validation/retrocasts/ca_adu_2017/attribution.py   (needs the as-of build and its run output)
"""

import json
import math
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from pipeline.crossval import assert_adu_final_untouched  # noqa: E402

HERE = Path(__file__).parent
pre = json.loads((HERE / "prereg.json").read_text())
run = json.loads((ROOT / "outputs/retrocasts/ca_adu_2017/run_06.json").read_text())
adu = next(s for s in run["scenarios"] if s["scenario"] == "adu_benchmark")
model = pl.DataFrame([{"geoid": c["geoid"], "name": c["name"].replace(" County", ""), "m5": c["five_year_total"]["p50"]} for c in adu["counties"]])
t = pl.read_parquet(ROOT / "data/asof/ca_adu_2017/tract_housing.parquet").filter((pl.col("state_fips") == "06") & (pl.col("land_sqmi") > 0))
types = {}
for (g,), df in t.with_columns(d=pl.col("housing_units") / pl.col("land_sqmi")).sort("d").group_by("geoid", maintain_order=True):
    types[g] = "urban" if df.filter(df["housing_units"].cum_sum() >= df["housing_units"].sum() / 2)["d"][0] >= 750 else "not urban"
acs = pl.read_parquet(ROOT / "data/asof/ca_adu_2017/acs5_housing.parquet").select("geoid", "units_1_detached", "median_value_usd")
hcd = pl.read_parquet(ROOT / "data/processed/ca_adu_county_year.parquet").filter(pl.col("year").is_between(2018, 2019))
assert_adu_final_untouched(hcd, "California 2017 attribution")  # D-082: only the scored years, never the ADU final test set
act = hcd.filter(pl.col("year").is_between(2018, 2019)).group_by("county_name").agg(a=pl.col("adu_permits").sum(), years=pl.len())
p50 = pre["forecast_80pct"]["p50"]
df = (model.join(act, left_on="name", right_on="county_name", how="left").join(acs, on="geoid")
      .with_columns(type=pl.col("geoid").replace_strict(types, default="?"), m=pl.col("m5") / pl.col("m5").sum() * p50, a=pl.col("a").fill_null(0)))
la = df.filter(pl.col("name") == "Los Angeles").row(0, named=True)
rest = df.filter(pl.col("name") != "Los Angeles")
by_type = {r["type"]: {"actual": r["a"], "model_median_share": round(r["m"]), "ratio": round(r["a"] / r["m"], 2), "actual_per_1000_homes_yr": round(r["a"] / r["h"] / 2 * 1000, 2),
                       "model_per_1000_homes_yr": round(r["m"] / r["h"] / 2 * 1000, 2), "counties": r["n"]}
           for r in df.group_by("type").agg(pl.col("a").sum(), pl.col("m").sum(), h=pl.col("units_1_detached").sum(), n=pl.len()).iter_rows(named=True)}
pos = df.filter((pl.col("a") > 0) & (pl.col("m") > 0)).with_columns(lr=(pl.col("a") / pl.col("m")).log(), lv=pl.col("median_value_usd").log())
years = {int(y): int(v) for y, v in hcd.filter(pl.col("year").is_between(2018, 2019)).group_by("year").agg(pl.col("adu_permits").sum()).iter_rows()}
out = {
 "note": "After scoring (tuning case). County model figures are the pre-registered statewide median split by each county's share of the modelled five-year ADU increment.",
 "statewide": {"actual": int(df["a"].sum()), "model_p50": p50, "log_error": round(math.log((df["a"].sum() + 1) / (p50 + 1)), 3)},
 "los_angeles": {"actual": la["a"], "model": round(la["m"]), "ratio": round(la["a"] / la["m"], 2), "actual_per_1000_homes_yr": round(la["a"] / la["units_1_detached"] / 2 * 1000, 2),
                 "share_of_statewide_gap": round((la["a"] - la["m"]) / (df["a"].sum() - p50), 2)},
 "without_los_angeles": {"actual": int(rest["a"].sum()), "model": round(rest["m"].sum()), "ratio": round(rest["a"].sum() / rest["m"].sum(), 2),
                         "log_error": round(math.log(rest["a"].sum() / rest["m"].sum()), 3)},
 "by_uptake_type": by_type,
 "by_year": {"actual": years, "actual_2019_over_2018": round(years[2019] / years[2018], 2), "model_2019_over_2018_linear_ramp": 1.5},
 "home_value": {"spearman_log_ratio_vs_log_value": round(pos.select(pl.corr("lr", "lv", method="spearman")).item(), 2), "counties": pos.height},
 "absorption_median": run and sorted(c["absorption"]["p50"] for c in run["demand_absorption"]["counties"])[len(run["demand_absorption"]["counties"]) // 2],
 "coverage": {"counties_without_2018_19_rows": df.filter(pl.col("years").is_null())["name"].to_list(), "counties_with_one_year": df.filter(pl.col("years") == 1)["name"].to_list()},
}
(HERE / "attribution.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
