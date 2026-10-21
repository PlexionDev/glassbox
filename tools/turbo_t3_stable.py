"""Turbocharger T3 (E-172): stable-reporting counties for the 2021→2023 rate check, from G0's reporting metadata.

What:   Counties whose BPS imputed share of units is at most 5% and whose reported units are positive in every year
        2019-2023 (the E-155 definition, pipeline/g0_bps_reporting.py), for the states given. Reporting metadata only:
        no permit level is written.
Input:  outputs/g0/bps_county_reporting.parquet (pipeline.g0_bps_reporting).
Output: outputs/turbo/t3/stable_2019_2023.json (git-ignored).
Usage:  uv run python tools/turbo_t3_stable.py 06 24 41
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parent.parent
MASKED = {"53", "37", "26", "30"}


def stable(states: list[str], first: int = 2019, last: int = 2023, max_imputed: float = 0.05) -> list[str]:
    if MASKED & set(states):
        raise SystemExit("masked state requested (D-157)")
    d = pl.read_parquet(ROOT / "outputs/g0/bps_county_reporting.parquet").filter(
        pl.col("geoid").str.slice(0, 2).is_in(states), pl.col("year").is_between(first, last))
    ok = (d.group_by("geoid").agg(n=pl.len(), good=((pl.col("imputed_share") <= max_imputed) & (pl.col("units_reported") > 0)).sum())
          .filter(pl.col("n") == last - first + 1, pl.col("good") == pl.col("n")))
    return sorted(ok["geoid"].to_list())


if __name__ == "__main__":
    out = ROOT / "outputs/turbo/t3/stable_2019_2023.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    ids = stable(sys.argv[1:])
    out.write_text(json.dumps({"definition": "imputed share <= 5% and reported units > 0 in every year 2019-2023 (E-155)", "geoids": ids}) + "\n")
    print(f"{len(ids)} stable counties -> {out.relative_to(ROOT)}")
