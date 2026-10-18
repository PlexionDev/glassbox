"""E-056: city 2–4 unit range errors binned by the city's prior five-year volume — hide-one-city test.

What:   From a case's city back-test rows (outputs/retrocasts/<case>/place_2_4_backtest_data/backtest.json, written
        by `pipeline.retrocast refit`; other cities of the BPS region, the case's city and sealed cities already
        left out), compares two ways of setting a city's 80% range around the model's median:
          - pooled: centred log errors of every other city (production, D-072);
          - binned: centred log errors of the other cities whose prior five-year average falls in the same volume
            tercile (tercile cut points fixed from the whole pool before scoring).
        Hide-one-city: a city's rows are scored with errors from the other cities only (median recomputed).
        Scores per row: 80% coverage and the interval score on the log scale,
        (u − l) + (2/0.2)·max(0, l − y) + (2/0.2)·max(0, y − u), with y = log(actual + 1) etc.
        Mean paired change (binned − pooled) and its city-clustered SE.
Why:    E-055 traced Minneapolis's right-skewed city range to one pooled error set that mixes low-volume cities
        (actuals well above the model) with high-volume cities.
Output: validation/e056_city_range_bins.json (aggregates only).
        --quantiles-out (E-108, D-146): every row's pooled hide-one-city range at quantiles p05-p95 in 5-point steps
        (the same centred errors and median as the 80% range above, so its p10/p90 give the same coverage), the
        model's own draw quantiles when the back-test rows carry them (cli/baseline-backtest.ts --row-quantiles),
        and 80% / 50% hits, so 50% coverage of the city back-test is measurable (validation/e056_city_quantiles.json).
Usage:  uv run python -m pipeline.e056_city_range_bins [--case mpls_2040_2019] [--rows <backtest.json>] [--quantiles-out <file>]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALPHA = 0.2
LEVELS = [round(0.05 * k, 2) for k in range(1, 20)]  # E-108: p05-p95 in 5-point steps
qkey = lambda p: f"p{round(p * 100):02d}"


def quantile(v: list[float], p: float) -> float:
    s = sorted(v)
    x = p * (len(s) - 1)
    i = int(math.floor(x))
    return s[i] if i + 1 >= len(s) else s[i] + (x - i) * (s[i + 1] - s[i])


def centred(errs: list[float]) -> list[float]:
    s = sorted(errs)
    m = s[len(s) // 2]  # same median rule as cli/baseline-backtest.ts
    return [e - m for e in s]


def interval_score(y: float, lo: float, hi: float) -> float:
    return (hi - lo) + (2 / ALPHA) * max(0.0, lo - y) + (2 / ALPHA) * max(0.0, y - hi)


def tercile(avg5: float, cuts: tuple[float, float]) -> int:
    return 0 if avg5 < cuts[0] else 1 if avg5 < cuts[1] else 2


def evaluate(rows: list[dict]) -> dict:
    le = lambda r: math.log((r["a"] + 1) / (r["m"] + 1))
    cuts = (quantile([r["avg5"] for r in rows], 1 / 3), quantile([r["avg5"] for r in rows], 2 / 3))
    for r in rows:
        r["bin"] = tercile(r["avg5"], cuts)
    out = []
    for r in rows:
        others = [x for x in rows if x["g"] != r["g"]]
        y, med = math.log(r["a"] + 1), math.log(r["m"] + 1)
        row = {"g": r["g"], "bin": r["bin"]}
        for name, pool in (("pooled", others), ("binned", [x for x in others if x["bin"] == r["bin"]])):
            c = centred([le(x) for x in pool])
            lo, hi = med + quantile(c, ALPHA / 2), med + quantile(c, 1 - ALPHA / 2)
            row[name] = {"cover": lo <= y <= hi, "width": hi - lo, "is": interval_score(y, lo, hi), "n_pool": len(pool)}
        out.append(row)
    return {"cuts": cuts, "rows": out}


def quantile_rows(rows: list[dict]) -> list[dict]:
    """E-108: each row's pooled hide-one-city range at LEVELS (units), with 80% and 50% hits on the log scale."""
    le = lambda r: math.log((r["a"] + 1) / (r["m"] + 1))
    out = []
    for r in rows:
        c = centred([le(x) for x in rows if x["g"] != r["g"]])
        y, med = math.log(r["a"] + 1), math.log(r["m"] + 1)
        lq = {p: med + quantile(c, p) for p in LEVELS}
        below = sum(1 for e in c if med + e < y) + 0.5 * sum(1 for e in c if med + e == y)
        out.append({"g": r["g"], "s": r["s"], "o": r["o"], "a": r["a"], "m": r["m"], "backtest_p10": r["p10"], "backtest_p90": r["p90"],
                    "hide_one_city": {qkey(p): round(math.exp(v) - 1, 3) for p, v in lq.items()},
                    "inside_80": lq[0.1] <= y <= lq[0.9], "inside_50": lq[0.25] <= y <= lq[0.75], "pit": round(below / len(c), 4),
                    **({"draws": r["q"]} if "q" in r else {})})
    return out


def clustered(rows: list[dict]) -> dict:
    by = defaultdict(list)
    for r in rows:
        by[r["g"]].append(r["binned"]["is"] - r["pooled"]["is"])
    n, g = len(rows), len(by)
    mean = sum(sum(v) for v in by.values()) / n
    var = sum((sum(v) - mean * len(v)) ** 2 for v in by.values()) / n ** 2 * g / max(1, g - 1)
    return {"mean_change_in_interval_score": round(mean, 4), "se_city_clustered": round(math.sqrt(var), 4), "rows": n, "cities": g}


def summary(rows: list[dict], key: str) -> dict:
    return {"coverage_80": round(sum(r[key]["cover"] for r in rows) / len(rows), 3),
            "median_width_log": round(quantile([r[key]["width"] for r in rows], 0.5), 3),
            "mean_interval_score": round(sum(r[key]["is"] for r in rows) / len(rows), 3)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default="mpls_2040_2019")
    ap.add_argument("--out", default="validation/e056_city_range_bins.json")
    ap.add_argument("--rows", help="back-test rows file (default outputs/retrocasts/<case>/place_2_4_backtest_data/backtest.json)")
    ap.add_argument("--quantiles-out", help="E-108: also write every row's quantiles here")
    a = ap.parse_args()
    rows_path = Path(a.rows) if a.rows else ROOT / "outputs/retrocasts" / a.case / "place_2_4_backtest_data/backtest.json"
    rows_bytes = rows_path.read_bytes()
    rows = json.loads(rows_bytes)["rows"]
    ev = evaluate(rows)
    res = {"description": __doc__.split("\n\n")[0], "case_pool": a.case,
           "tercile_cuts_avg5_units_a_year": [round(c, 1) for c in ev["cuts"]],
           "all": {"pooled": summary(ev["rows"], "pooled"), "binned": summary(ev["rows"], "binned"), "binned_vs_pooled": clustered(ev["rows"])},
           "by_bin": {}}
    for b in range(3):
        rs = [r for r in ev["rows"] if r["bin"] == b]
        res["by_bin"][str(b)] = {"rows": len(rs), "cities": len({r["g"] for r in rs}), "pooled": summary(rs, "pooled"), "binned": summary(rs, "binned"),
                                 "binned_vs_pooled": clustered(rs)}
    (ROOT / a.out).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    if a.quantiles_out:
        qr = quantile_rows(rows)
        if round(sum(r["inside_80"] for r in qr) / len(qr), 3) != res["all"]["pooled"]["coverage_80"]:
            raise SystemExit("quantile rows do not reproduce the pooled 80% coverage")
        q = {"description": "E-108 (D-146): city 2-4 unit back-test rows (hide-one-city) with full quantiles: each row's pooled range "
                            "around the model's median from the other cities' centred log errors (E-056 'pooled', the production rule), "
                            "at p05-p95 in 5-point steps, in units; draws = the model's own five-year-total draw quantiles from the "
                            "back-test (leave-one-origin-out ranges, cli/baseline-backtest.ts --row-quantiles); inside_80 / inside_50 "
                            "and pit (share of the pooled errors below the actual) on the log scale. g = city id, s = state FIPS, "
                            "o = origin, a = actual, m = model median.",
             "case_pool": a.case, "experiment": "E-108",
             "made_by": {"rows_file_sha256": hashlib.sha256(rows_bytes).hexdigest(),
                         "rows_command": "node cli/baseline-backtest.ts --data-dir outputs/retrocasts/<case>/place_2_4_backtest_data "
                                         "--origins <refit origins> --geography place --out <rows file> --write-range-errors <scratch> --row-quantiles "
                                         "(the refit back-test of pipeline.retrocast place_structure_refit, plus --row-quantiles)",
                         "command": f"uv run --frozen python -m pipeline.e056_city_range_bins --case {a.case} --rows <rows file> --quantiles-out {a.quantiles_out}"}, "decision": "D-146", "levels": [qkey(p) for p in LEVELS],
             "coverage": {"80": res["all"]["pooled"]["coverage_80"], "50": round(sum(r["inside_50"] for r in qr) / len(qr), 3)},
             "rows_n": len(qr), "cities": len({r["g"] for r in qr}), "rows": qr}
        (ROOT / a.quantiles_out).write_text(json.dumps(q, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
