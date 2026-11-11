"""E-192 (F2) scorer: the registered pass rule on measured room shares against the Fits stage's ranges (D-391).

What:   Inputs: the count tool's result (tools/f2_room_counts.py: per evidence county and threshold, single-family
        parcels with a usable lot area and those at or above the threshold) and the model side
        (validation/accuracy/e192/model_ranges.json: P10, P50, P90 and the central value per county and threshold, from
        the model only). For each threshold (adu, mm), as validation/registrations/e192_registration.json f2_test fixes:
          F2_n          at least 10 evidence counties with a measured share (a county under 100 usable parcels, or
                        whose query failed, is dropped and counted); fewer: INSUFFICIENT EVIDENCE;
          F2_coverage   share of counties whose measured share lies in [P10, P90] at least 0.6;
          F2_log_ratio  median over counties of ln(measured / central) within [-0.15, 0.15];
          F2_by_class   coverage and median log ratio per density class; a class more than 0.2 below the pooled
                        coverage raises the G-A flag (reported, not gating).
        Combine: pipeline.protocol_v2.combine over every gating component and threshold (FAIL if any fails, else
        INSUFFICIENT EVIDENCE if any lacks evidence, else PASS). A measured share of 0 has no log ratio; it is kept
        for coverage and given ln(1e-6 / central) for the median, which counts it as far below (stated, fixed now).
        The gates read unrounded values; figures are rounded only in the report (D-391 revision). For the adu threshold
        the central value is the model's central share at or above T_adu (central_adu).
Pure:   no file or network access in score(); main() reads the two files named and prints the readings.
Usage:  uv run --frozen python tools/f2_score.py RESULT_JSON [--model validation/accuracy/e192/model_ranges.json]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.protocol_v2 import FAIL, INSUFFICIENT, PASS, combine  # noqa: E402

THRESHOLDS = ("adu", "mm")
MIN_COUNTIES = 10
MIN_PARCELS = 100
COVERAGE_MIN = 0.6
LOG_RATIO_MAX = 0.15
CLASS_MARGIN = 0.2
ZERO_FLOOR = 1e-6
CLASSES = ("rural", "suburban", "urban")


def measured_shares(counts: dict) -> tuple[dict[str, dict[str, float]], dict[str, list[str]]]:
    """{county: {threshold: share}} from the count rows, and the counties dropped per threshold with the reason."""
    shares: dict[str, dict[str, float]] = {}
    dropped: dict[str, list[str]] = {t: [] for t in THRESHOLDS}
    for county, row in sorted(counts.items()):
        for t in THRESHOLDS:
            r = row.get(t) or {}
            den, num = r.get("usable"), r.get("at_least")
            if not isinstance(den, int) or not isinstance(num, int):
                dropped[t].append(f"{county}: query failed")
            elif den < MIN_PARCELS:
                dropped[t].append(f"{county}: {den} usable single-family parcels (under {MIN_PARCELS})")
            elif not 0 <= num <= den:
                dropped[t].append(f"{county}: count at or above the threshold outside [0, usable]")
            else:
                shares.setdefault(county, {})[t] = num / den
    return shares, dropped


def _readings(rows: list[dict]) -> dict:
    """Unrounded readings (the gates read these); display() rounds for the report only."""
    n = len(rows)
    if n == 0:
        return {"n": 0, "coverage80": None, "median_log_ratio": None}
    return {"n": n, "coverage80": sum(r["inside"] for r in rows) / n, "median_log_ratio": median(r["log_ratio"] for r in rows)}


def display(x):
    return round(x, 4) if isinstance(x, float) else x


def score(counts: dict, model: dict) -> dict:
    """The registered readings for the first evidence set (model['sets']['first_set'])."""
    ranges = model["sets"]["first_set"]
    shares, dropped = measured_shares({c: v for c, v in counts.items() if c in ranges})
    missing = sorted(set(ranges) - set(counts))
    out: dict = {"thresholds": {}, "dropped": dropped, "not_queried": missing}
    verdicts: list[str] = []
    for t in THRESHOLDS:
        rows = []
        for c, s in shares.items():
            if t not in s:
                continue
            m, rg = s[t], ranges[c]
            if t == "adu" and "central_adu" not in rg:
                raise ValueError(f"f2 score: model range for {c} has no central_adu (the ADU central share at or above T_adu)")
            central = rg["central_adu"] if t == "adu" else rg["central"]
            rows.append({"county": c, "class": rg["density_class"], "measured": m, "p10": rg[t]["p10"], "p90": rg[t]["p90"], "central": central,
                         "inside": rg[t]["p10"] <= m <= rg[t]["p90"], "log_ratio": math.log(max(m, ZERO_FLOOR) / central)})
        pooled = _readings(rows)
        enough = pooled["n"] >= MIN_COUNTIES
        comp = {
            "F2_n": {"value": pooled["n"], "result": PASS if enough else INSUFFICIENT},
            "F2_coverage": {"value": display(pooled["coverage80"]), "result": INSUFFICIENT if not enough else (PASS if pooled["coverage80"] >= COVERAGE_MIN else FAIL)},
            "F2_log_ratio": {"value": display(pooled["median_log_ratio"]), "result": INSUFFICIENT if not enough else (PASS if abs(pooled["median_log_ratio"]) <= LOG_RATIO_MAX else FAIL)},
        }
        by_class = {}
        for cls in CLASSES:
            r = _readings([x for x in rows if x["class"] == cls])
            r["flag"] = r["coverage80"] is not None and pooled["coverage80"] is not None and r["coverage80"] < pooled["coverage80"] - CLASS_MARGIN
            by_class[cls] = {k: display(v) for k, v in r.items()}
        comp["F2_by_class"] = {"value": by_class, "gating": False}
        verdicts += [comp[k]["result"] for k in ("F2_n", "F2_coverage", "F2_log_ratio")]
        out["thresholds"][t] = {"components": comp, "rows": [{k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()} for r in rows]}  # rounded for display only
    out["result"] = combine(verdicts)
    out["rule"] = "registration f2_test: F2_n >= 10, F2_coverage >= 0.6, |F2_log_ratio| <= 0.15 per threshold; protocol v2 combine"
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("result")
    ap.add_argument("--model", default=str(ROOT / "validation/accuracy/e192/model_ranges.json"))
    a = ap.parse_args()
    res = json.loads(Path(a.result).read_text())
    print(json.dumps(score(res["counts"], json.loads(Path(a.model).read_text())), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
