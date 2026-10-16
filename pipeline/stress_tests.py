"""Stress tests (docs/TUNING-PROGRAM.md Stage B; E-032): extreme inputs move outputs the right way and stay plausible.

What:   Runs PA and NH at live draws under six stresses and compares each with the unstressed run:
          rates at 2% and at 10% (10-year Treasury), a lumber spike (costs outpace values 4%/yr ≈ +20% over five
          years), a recession (E-032: Treasury −1 point; home values −10% and costs −5% over two years ≈ costs
          outpace values 1%/yr over five; unemployment +3 points entered as job decline −1%/yr and labour-force
          decline −0.5%/yr, because the demand layer uses jobs and labour force, not the unemployment rate —
          D-066), zero fees, and a huge job boom (+5%/yr jobs).
        Each stress states the expected direction of the baseline and of every scenario increment, and a plausibility
        bound on the baseline change (no stress moves five-year statewide permits outside −70% … +60%, roughly the
        2006→2011 national fall and the 2011→2016 rebound).
Output: validation/stress_tests.json and .md
Usage:  uv run python -m pipeline.stress_tests   (`make stress`)
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/stress"
CURRENT_10Y = 4.293  # latest full-year average (2025), from the run's treasury_10y_used; checked below
def _central(pid: str) -> float:
    import yaml
    for f in ("scenarios", "benchmarks", "baseline"):
        for q in yaml.safe_load((ROOT / f"assumptions/{f}.yaml").read_text())["parameters"]:
            if q["id"] == pid:
                return float(q["value"])
    raise KeyError(pid)


SCEN = ["adu_benchmark", "missing_middle_benchmark", "parking_benchmark", "tod_benchmark", "fee_benchmark"]
# expected: baseline direction, scenario direction ("+", "-", "0", "≥", "≤", "any")
STRESSES = {
    "rates_2pct": {"args": ["--set", f"treasury_10y_shift_pp={2 - CURRENT_10Y:.3f}"], "baseline": "+", "scenarios": "+"},
    "rates_10pct": {"args": ["--set", f"treasury_10y_shift_pp={10 - CURRENT_10Y:.3f}"], "baseline": "-", "scenarios": "-"},
    "lumber_spike": {"args": ["--set", "cost_to_value_drift_pct=4"], "baseline": "-", "scenarios": "any"},
    # E-043: recession with credit tightening (Treasury down, builders' and lenders' spreads up), unemployment via jobs
    # and labour force. E-032's version without credit tightening is kept as recession_no_credit for comparison.
    "recession": {"args": ["--set", "treasury_10y_shift_pp=-1", "--set", f"risk_premium_small_builder={_central('risk_premium_small_builder') + 0.02:.4f}",
                           "--set", f"construction_rate_spread={_central('construction_rate_spread') + 0.02:.4f}", "--set", "cost_to_value_drift_pct=1",
                           "--demand-shock", "jobs=-0.01,lf=-0.005", "--credit-shock", "60,60"],
                  "baseline": "-", "scenarios": "≤"},
    "recession_no_credit": {"args": ["--set", "treasury_10y_shift_pp=-1", "--set", "cost_to_value_drift_pct=1", "--demand-shock", "jobs=-0.01,lf=-0.005"],
                            "baseline": "any", "scenarios": "any"},
    "zero_fees": {"args": ["--set", "fee_baseline_per_unit_usd=0"], "baseline": "0", "scenarios": "fee→0"},
    # With the E-046 channel a job boom raises the baseline too.
    "job_boom": {"args": ["--demand-shock", "jobs=0.05"], "baseline": "+", "scenarios": "≥"},
}


def run(st: str, name: str, args: list[str]) -> dict:
    out = OUT / name
    subprocess.run(["node", "cli/run.ts", "--state", st, "--live", "--sensitivity", "skip", "--out-dir", str(out), *args],
                   cwd=ROOT, check=True, capture_output=True)
    return json.loads((out / f"run_{st}.json").read_text())


def summary(r: dict) -> dict:
    s = {"baseline": r["baseline"]["five_year_total"]["p50"]}
    for x in r["scenarios"]:
        s[x["scenario"]] = x["increment_vs_baseline"]["five_year_total"]["p50"]
    return s


def check(sign: str, base: float, new: float) -> bool:
    tol = 1e-9 + 0.002 * abs(base)  # live draws: ignore changes under 0.2%
    return {"+": new > base + tol, "-": new < base - tol, "0": abs(new - base) <= tol, "≥": new >= base - tol,
            "≤": new <= base + tol, "any": True}[sign]


def main() -> int:
    res = {}
    for st in ("42", "33"):
        base_run = run(st, "base", [])
        assert abs(base_run["treasury_10y_used"]["pct"] - CURRENT_10Y) < 0.01, "update CURRENT_10Y"
        b = summary(base_run)
        res[st] = {"base": b, "stresses": {}}
        for name, spec in STRESSES.items():
            s = summary(run(st, name, spec["args"]))
            checks = {"baseline": check(spec["baseline"], b["baseline"], s["baseline"])}
            for k in SCEN:
                if name == "recession" and k in ("missing_middle_benchmark", "tod_benchmark"):
                    checks[k] = check("≤", b[k], s[k])  # relative-yield scenarios: flat allowed (E-043 rule)
                    continue
                if spec["scenarios"] == "fee→0":
                    checks[k] = (abs(s[k]) < 0.5) if k == "fee_benchmark" else True
                else:
                    checks[k] = check(spec["scenarios"], b[k], s[k])
            change = s["baseline"] / b["baseline"] - 1
            checks["plausible_baseline_change"] = -0.70 <= change <= 0.60
            res[st]["stresses"][name] = {"result": s, "baseline_change": round(change, 3), "checks": checks, "pass": all(checks.values())}
    passed = sum(x["pass"] for st in res.values() for x in st["stresses"].values())
    total = sum(len(st["stresses"]) for st in res.values())
    out = {"description": __doc__.split("\n\n")[0], "passed": passed, "total": total, "states": res}
    (ROOT / "validation/stress_tests.json").write_text(json.dumps(out, indent=1) + "\n")
    lines = ["# Stress tests (E-032)", "", f"{passed}/{total} pass.", "", "| State | Stress | Baseline change | Pass | Failed checks |", "|---|---|---|---|---|"]
    for st, v in res.items():
        for name, x in v["stresses"].items():
            lines.append(f"| {st} | {name} | {x['baseline_change']:+.1%} | {'yes' if x['pass'] else 'no'} | {', '.join(k for k, ok in x['checks'].items() if not ok) or '—'} |")
    (ROOT / "validation/stress_tests.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
