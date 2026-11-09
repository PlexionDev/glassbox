"""D-363 before and after: eligible lots, the five benchmarks, the PA bills and the current-law baseline (D-363 phase 3).

What:   Reads the same app runs made before the change (a worktree of the integration commit the branch started from,
        `node app/scripts/build-bundles.ts --run`, whose run IDs equal the committed bundles') and after it (this branch,
        the regeneration), and writes validation/accuracy/d363_before_after.json: for PA, NH, IN, KS and OK, statewide
        and per county, P10 / P50 / P90 of eligible lots, of each benchmark's five-year increment and of each PA bill's
        headline scenario, and the current-law baseline, each with its anchor (run file and JSON pointer). Statewide
        eligible lots are the sums of the county quantiles (the run stores no statewide eligible-lot draws), so they are
        labelled as such; every other statewide figure is the run's own five-year quantile.
Usage:  uv run python tools/d363_before_after.py --before <worktree>/outputs/app-runs --after outputs/app-runs
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/accuracy/d363_before_after.json"
STATES = {"pa": "42", "nh": "33", "in": "18", "ks": "20", "ok": "40"}
BENCH = ("adu_benchmark", "missing_middle_benchmark", "tod_benchmark", "parking_benchmark", "fee_benchmark")
# PA bills: the run and the scenario that carries each bill's headline (app/bundles.config.json choices).
BILLS = {"HB 2186": ("pa-hb2186", "adu_all_types"), "SB 1346": ("pa-sb1346", "adu_all_types"),
         "HB 2185": ("pa-hb2185", "missing_middle_benchmark"), "HB 2155": ("pa-current", "parking_benchmark")}
Q = ("p10", "p50", "p90")


def q(x: dict | None) -> list | None:
    return [x[k] for k in Q] if x else None


def run(base: Path, d: str, fips: str) -> tuple[dict, str]:
    p = base / d / f"run_{fips}.json"
    return json.loads(p.read_text()), f"outputs/app-runs/{d}/run_{fips}.json"


def scen(doc: dict, sid: str) -> tuple[str, dict]:
    """(JSON pointer, scenario); the ADU bills' headline is the run's all-types scenario (adu_all_types_scenario)."""
    if sid == "adu_all_types":
        return "/adu_all_types_scenario", doc["adu_all_types_scenario"]
    i, s = next((i, s) for i, s in enumerate(doc["scenarios"]) if s["scenario"] == sid)
    return f"/scenarios/{i}", s


def county_q(s: dict) -> dict:
    out = {}
    for c in s.get("counties") or []:
        v = c.get("five_year_total") or c.get("increment_five_year") or (c.get("increment_vs_baseline") or {}).get("five_year_total")
        if v:
            out[c["geoid"]] = q(v)
    return out


def side(base: Path, abbr: str, fips: str, d: str, sids) -> dict:
    doc, path = run(base, d, fips)
    res = {"run_id": doc["run_id"], "file": path,
           "baseline": {"q": q(doc["baseline"]["five_year_total"]), "ptr": f"{path}#/baseline/five_year_total"},
           "scenarios": {}}
    for sid in sids:
        ptr, s = scen(doc, sid)
        res["scenarios"][sid] = {"q": q(s["increment_vs_baseline"]["five_year_total"]),
                                 "ptr": f"{path}#{ptr}/increment_vs_baseline/five_year_total", "counties": county_q(s)}
    cs = doc["eligible_lots"]["counties"]
    res["eligible_lots"] = {
        "statewide_sum_of_county_quantiles": [sum(c["eligible_lots"][k] for c in cs) for k in Q],
        "ptr": f"{path}#/eligible_lots/counties",
        "counties": {c["geoid"]: {"name": c["name"], "q": q(c["eligible_lots"]), "basis": c["basis"], "confidence": c["confidence"]} for c in cs}}
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", type=Path, required=True)
    ap.add_argument("--after", type=Path, default=ROOT / "outputs/app-runs")
    a = ap.parse_args()
    out = {"decision": "D-363", "what": __doc__.split("Usage:")[0].strip(), "states": {}}
    for abbr, fips in STATES.items():
        st = {}
        for which, base in (("before", a.before), ("after", a.after)):
            st[which] = {"current": side(base, abbr, fips, f"{abbr}-current", BENCH)}
            if abbr == "pa":
                st[which]["bills"] = {}
                for bill, (d, sid) in BILLS.items():
                    s = side(base, abbr, fips, d, (sid,))
                    st[which]["bills"][bill] = {"run_id": s["run_id"], "scenario": sid, **s["scenarios"][sid],
                                                "baseline": s["baseline"]}
        b, f = st["before"]["current"], st["after"]["current"]
        st["baseline_unchanged"] = b["baseline"]["q"] == f["baseline"]["q"]
        out["states"][abbr] = st
    k = {"before": {"eligible_k_rural": 0.9034, "eligible_k_suburban": 0.9619, "eligible_k_urban": 0.8906}}
    import yaml
    params = {p["id"]: p["value"] for p in yaml.safe_load((ROOT / "assumptions/eligibility.yaml").read_text())["parameters"]}
    k["after"] = {x: params[x] for x in k["before"]}
    out["eligibility_parameters"] = k
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    for abbr, st in out["states"].items():
        b, f = st["before"]["current"], st["after"]["current"]
        print(abbr.upper(), "baseline", b["baseline"]["q"], "->", f["baseline"]["q"], "unchanged" if st["baseline_unchanged"] else "CHANGED")
        print("   eligible lots (sum of county quantiles)", b["eligible_lots"]["statewide_sum_of_county_quantiles"], "->", f["eligible_lots"]["statewide_sum_of_county_quantiles"])
        for sid in BENCH:
            print("  ", sid, b["scenarios"][sid]["q"], "->", f["scenarios"][sid]["q"])
        for bill in st["before"].get("bills", {}):
            print("  ", bill, st["before"]["bills"][bill]["q"], "->", st["after"]["bills"][bill]["q"])


if __name__ == "__main__":
    main()
