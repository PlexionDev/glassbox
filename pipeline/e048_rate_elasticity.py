"""E-048: the model's interest-rate sensitivity of missing-middle and ADU output, for comparison with published evidence.

What:   Runs the current model (live draws, `node cli/run.ts --live`) for PA, NH and OR under rate shifts entered
        through the existing CLI settings and reports, for each scenario increment's five-year P50:
          - Treasury semi-elasticity: d ln Q per +1 point in the 10-year Treasury, central difference at ±1 point
            (`--set treasury_10y_shift_pp=±1`); the 2% and 10% endpoints of the stress tests are listed too;
          - required-return semi-elasticity: the small-builder risk premium pinned at 3.5% ± 1 point, against a base
            also pinned at 3.5% (`--set risk_premium_small_builder=...`);
          - arc elasticity d ln Q / d ln R, R = Treasury + premium (4.29% + 3.5% at today's rate), from the premium runs
            (also reported from the Treasury runs, which move the construction-loan rate too);
          - the ratio missing middle ÷ ADU of the Treasury semi-elasticity (E-048's "about 2×").
        Operationalisation fixed in E-048's record before the figures were tabulated.
Output: validation/experiments/e048/model_elasticities.json
Usage:  uv run python -m pipeline.e048_rate_elasticity
"""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/e048"
RESULT = ROOT / "validation/experiments/e048/model_elasticities.json"
STATES = {"42": "PA", "33": "NH", "41": "OR"}
PREMIUM = 0.035  # central risk_premium_small_builder (assumptions/scenarios.yaml)
KEYS = ["adu_benchmark", "missing_middle_benchmark", "tod_benchmark"]


def run(st: str, name: str, args: list[str]) -> dict:
    out = OUT / st / name
    try:
        subprocess.run(["node", "cli/run.ts", "--state", st, "--live", "--sensitivity", "skip", "--out-dir", str(out), *args],
                       cwd=ROOT, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:
        print(e.stderr)
        raise
    r = json.loads((out / f"run_{st}.json").read_text())
    # treasury_10y_used is the data-year rate; the applied setting is recorded in "settings".
    s = {"settings": args, "baseline": r["baseline"]["five_year_total"]["p50"], "treasury": r["treasury_10y_used"]["pct"]}
    for x in r["scenarios"]:
        if x["scenario"] in KEYS:
            s[x["scenario"]] = x["increment_vs_baseline"]["five_year_total"]["p50"]
    return s


def semi(lo: float, hi: float, step: float) -> float | None:
    """d ln Q per +1 point, central difference over a span of 2·step points."""
    return None if lo <= 0 or hi <= 0 else (math.log(hi) - math.log(lo)) / (2 * step)


def rnd(x: float | None, n: int) -> float | None:
    return None if x is None else round(x, n)


def ratio(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None or b == 0 else round(a / b, 2)


def main() -> int:
    res: dict = {}
    for st, ab in STATES.items():
        t = {n: run(st, n, ["--set", f"treasury_10y_shift_pp={v}"]) for n, v in (("t_minus1", -1), ("t_plus1", 1))}
        base = run(st, "base", [])
        tq = base["treasury"]
        t["rates_2pct"] = run(st, "rates_2pct", ["--set", f"treasury_10y_shift_pp={2 - tq:.3f}"])
        t["rates_10pct"] = run(st, "rates_10pct", ["--set", f"treasury_10y_shift_pp={10 - tq:.3f}"])
        p = {n: run(st, n, ["--set", f"risk_premium_small_builder={v:.4f}"])
             for n, v in (("prem_base", PREMIUM), ("prem_minus1", PREMIUM - 0.01), ("prem_plus1", PREMIUM + 0.01))}
        R = (tq + PREMIUM * 100) / 100
        dlnR = math.log((R + 0.01) / (R - 0.01))
        row = {"treasury_pct": tq, "required_return_pct": round(R * 100, 2), "levels": {"base": base, **t, **p}, "metrics": {}}
        raw = {}
        for k in KEYS:
            ts = semi(t["t_minus1"][k], t["t_plus1"][k], 1)
            ps = semi(p["prem_minus1"][k], p["prem_plus1"][k], 1)
            raw[k] = (ts, ps)
            row["metrics"][k] = {
                "treasury_semi_elasticity_per_point": rnd(ts, 3),
                "treasury_pct_change_per_point": None if ts is None else round(math.expm1(ts) * 100, 1),
                "premium_semi_elasticity_per_point": rnd(ps, 3),
                # Pre-specified metric: required return moved through the premium (the construction rate stays put).
                "elasticity_wrt_required_return": None if ps is None else round(ps * 2 / dlnR, 2),
                # Same, moved through the Treasury (which also moves the construction-loan rate).
                "elasticity_wrt_required_return_via_treasury": None if ts is None else round(ts * 2 / dlnR, 2),
                "rates_2pct_to_10pct": [round(t["rates_2pct"][k]), round(base[k]), round(t["rates_10pct"][k])],
            }
        row["ratio_mm_over_adu_treasury"] = ratio(raw["missing_middle_benchmark"][0], raw["adu_benchmark"][0])
        row["ratio_mm_over_adu_premium"] = ratio(raw["missing_middle_benchmark"][1], raw["adu_benchmark"][1])
        row["baseline_treasury_semi_elasticity_per_point"] = rnd(semi(t["t_minus1"]["baseline"], t["t_plus1"]["baseline"], 1), 3)
        res[ab] = row
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps({"description": __doc__.split("\n\n")[0], "states": res}, indent=1) + "\n")
    for ab, row in res.items():
        print(ab, "R", row["required_return_pct"], "ratio T", row["ratio_mm_over_adu_treasury"], "ratio prem", row["ratio_mm_over_adu_premium"],
              "baseline", row["baseline_treasury_semi_elasticity_per_point"])
        for k, m in row["metrics"].items():
            print("  ", k, m)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
