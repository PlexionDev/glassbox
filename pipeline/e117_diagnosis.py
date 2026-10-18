"""E-117 diagnosis (D-150): why the centring correction (E-115) worsens Portland's retrocast, and whether city series
gain from it out of sample. Diagnosis only: no setting fitted or changed.

What:   (1) Portland's E-115 retrocast (validation/experiments/e115/result.json; the run files of that experiment)
        split into the interval score's width and below-p10 parts, and the city 2-4 unit baseline's centring factor.
        (2) Out of sample on city series: the place 2-4 unit back-test pools that the three city retrocast refits use
        (pipeline/retrocast.py place_structure_refit: other cities of the case's BPS region with a full record, the
        case's own city and every sealed city left out, Montana from 2024 dropped; Midwest to 2018, West to 2019,
        South to 2022, the refits' origins), scored with production centring (mean) and with the centring correction
        (median), no range calibration (medians only matter here).
Inputs: outputs/seal2/place/<case>/{permits_county_annual,acs5_housing,county_land_area}.parquet (copied from the
        refits' outputs/retrocasts/<case>/place_2_4_backtest_data; SHA-256 recorded), bt_mean.json and bt_median.json
        from: node cli/baseline-backtest.ts --data-dir <dir> --origins <refit origins> --geography place
        --centre mean|median --rows yes --row-decimals 3 --out <dir>/bt_<centre>.json
Output: validation/experiments/e117/diagnosis.json
Usage:  uv run python -m pipeline.e117_diagnosis
"""

from __future__ import annotations

import hashlib
import json
import math
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POOLS = {"mpls_2040_2019": ("Midwest", [2008, 2010, 2012, 2013]), "portland_rip_2020": ("West", [2009, 2011, 2013, 2014]),
         "austin_home_2023": ("South", [2012, 2014, 2016, 2017])}


def le(a: float, e: float) -> float:
    return math.log((a + 1) / (e + 1))


def score(rows: list[dict]) -> dict:
    e = [le(r["a"], r["m"]) for r in rows]
    return {"n": len(rows), "mae": round(st.mean(abs(x) for x in e), 4), "bias": round(st.median(e), 4),
            "mae_last3": round(st.mean(abs(le(r["a"], r["last3"])) for r in rows), 4)}


def main() -> None:
    out: dict = {"id": "E-117", "decision_record": "D-150", "what": "diagnosis before pre-registration; no setting fitted"}
    pools, allm, alld = {}, [], []
    for c, (region, origins) in POOLS.items():
        d = ROOT / "outputs/seal2/place" / c
        m, md = (json.loads((d / f"bt_{x}.json").read_text()) for x in ("mean", "median"))
        allm += m["rows"]
        alld += md["rows"]
        pools[c] = {"region": region, "origins": origins, "pool_sha256": hashlib.sha256((d / "permits_county_annual.parquet").read_bytes()).hexdigest(),
                    "sealed_dropped": m["settings"]["sealed_excluded"]["county_years_dropped"],
                    "centre_mean": score(m["rows"]), "centre_median": score(md["rows"]),
                    "centring_gap_median": round(st.median(le(r["last3"], r["m"]) for r in m["rows"]), 4)}
    out["city_2_4_pools"] = pools
    out["city_2_4_pooled"] = {"centre_mean": score(allm), "centre_median": score(alld)}
    e115 = json.loads((ROOT / "validation/experiments/e115/result.json").read_text())["retrocasts"]
    c0 = next(r for r in e115["C0"] if r["case"] == "portland_rip_2020")
    c1 = next(r for r in e115["E115"] if r["case"] == "portland_rip_2020")
    part = lambda r: {"width": r["q"]["p90"] - r["q"]["p10"], "below_p10_penalty": round(10 * max(0, r["q"]["p10"] - r["actual"]), 1), "interval_score": r["interval_score"]}
    out["portland_retrocast"] = {
        "actual": c0["actual"], "C0": {"q": c0["q"], **part(c0)}, "E115": {"q": c1["q"], **part(c1)},
        "city_baseline_source": "the E-115 retro run files (outputs/e115/retro/{C0,E115}/portland_rip_2020/run_41.json, place.structure_2_4.baseline_five_year_total)", "city_baseline_five_year_C0": {"p10": 91, "p50": 707, "p90": 11192}, "city_baseline_five_year_E115": {"p10": 114, "p50": 886, "p90": 14026},
        "reading": ("Portland's outcome (315) sits below its whole 80% range under both, so the score is the range width plus 10 x the gap "
                    "below p10. Centring multiplies the city's 2-4 unit baseline by exp(gap), and the gap grows with the series' shock "
                    "variance: Portland's city series is very noisy (baseline p90/p10 = 123), so its factor is about 1.25 (p50 707 -> 886) "
                    "against about 1.05 for the median county. About 80% of the added score is width (p90 +3,082), the rest the higher p10."),
    }
    out["conclusion"] = ("On city 2-4 unit series the centring correction does not improve accuracy out of sample (pooled MAE "
                         f"{out['city_2_4_pooled']['centre_mean']['mae']} with mean centring vs {out['city_2_4_pooled']['centre_median']['mae']} with median; "
                         "per pool within 0.006), although it lowers their median bias; on county totals it removes the whole loss to the last-3-year "
                         "average (E-105, E-115). A revision that applies the correction by series family, with each family's weight set by its own "
                         "out-of-sample evidence (the same rule for every county and every city series), would leave city series near mean centring and "
                         "so leave Portland's retrocast unchanged. It needs no case-specific code, but it also means no retrocast tests the county change.")
    (ROOT / "validation/experiments/e117/diagnosis.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k] for k in ["city_2_4_pooled", "conclusion"]}, indent=1))


if __name__ == "__main__":
    main()
