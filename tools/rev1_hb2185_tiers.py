"""Revision candidate 1 (D-286 rules b and c): HB 2185's municipal population tiers as each Pennsylvania county's cap mix.

What:   For every Pennsylvania county subdivision (municipality) in the ACS 2020-2024 5-year tables (B01003 population,
        B25024_002 detached homes; source census_acs5_cousub), the bill's tier: under 5,000 residents not reached;
        5,000-9,999 duplexes (cap 2); 10,000-19,999 triplexes (cap 3); 20,000 or more quadplexes (cap 4). Each county's
        mix is the share of its detached homes in each tier (bills/definitions/hb2185.json; "or denser zoning districts"
        is not modelled: no district data).
Output: outputs/rev1/hb2185_cap_tiers.json for `node cli/run.ts --mm-cap-tiers` (stageR/revision1 only).
Usage:  uv run --frozen python tools/rev1_hb2185_tiers.py [--data data/rev1/processed/acs5_cousub_housing.parquet]
"""
import argparse, json
from pathlib import Path
import polars as pl

TIERS = [(20000, 4), (10000, 3), (5000, 2)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/rev1/processed/acs5_cousub_housing.parquet")
    ap.add_argument("--out", default="outputs/rev1/hb2185_cap_tiers.json")
    a = ap.parse_args()
    df = pl.read_parquet(a.data).filter((pl.col("state_fips") == "42") & (pl.col("summary_level") == "060"))
    df = df.with_columns(county=pl.col("geoid").str.slice(0, 5), pop=pl.col("population").fill_null(0), det=pl.col("units_1_detached").fill_null(0))
    def cap(p: float) -> int:
        for lo, c in TIERS:
            if p >= lo:
                return c
        return 0
    df = df.with_columns(cap=pl.col("pop").map_elements(cap, return_dtype=pl.Int64))
    out, summary = {}, {"municipalities": df.height, "by_cap": {}}
    for (county,), g in df.group_by(["county"], maintain_order=True):
        tot = g["det"].sum()
        mix = []
        for c in (2, 3, 4):
            s = g.filter(pl.col("cap") == c)["det"].sum()
            if s > 0:
                mix.append({"cap": c, "share": round(s / tot, 6)})
        out[county] = mix
    for c in (0, 2, 3, 4):
        g = df.filter(pl.col("cap") == c)
        summary["by_cap"][str(c)] = {"municipalities": g.height, "detached_homes": int(g["det"].sum())}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"decision": "D-286", "source": "census_acs5_cousub (ACS 2020-2024)", "rule": "HB 2185 tiers: <5,000 none; 5,000-9,999 cap 2; 10,000-19,999 cap 3; >=20,000 cap 4; shares of county detached homes", "summary": summary, "counties": dict(sorted(out.items()))}, indent=1) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
