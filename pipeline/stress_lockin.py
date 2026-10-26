"""High mortgage-rate lock-in stress scenario (D-165): a STRESS SCENARIO, NOT A FORECAST, and NOT FITTED.

What:   Runs PA and NH at live draws without the stress and with `--stress-lockin mild|central|strong`
        (assumptions/reporting/stress_lockin.yaml): fewer resales (share of released homes reaching the market down),
        slower older-owner releases (D-062 release rates down) and a partial shift of demand to new construction
        (baseline permits up). Reports, for each setting, five-year net homes, homes released by older owners and the
        long-range view's state balance to 2040 with its flag, and the change from the unstressed run; the effect range
        is mild..strong. States on the no-inspection list (validation/no_inspection.json, D-157; empty since D-284) are run but reported as pass/fail only: pass = the stress
        moves net homes up and releases down at every setting, the long-range block runs, and the run labels itself.
Why:    E-129 (D-162) could not test lock-in out of sample, so the baseline omits it; this shows how much it could matter.
Output: validation/stress_lockin.json and .md (PA and NH figures; masked states pass/fail only)
Usage:  uv run python -m pipeline.stress_lockin
"""

from __future__ import annotations

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from pipeline import no_inspection

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs/stress_lockin"
SHOWN = {"42": "Pennsylvania", "33": "New Hampshire"}
MASKED = {s["fips"]: s["abbr"] for s in no_inspection.rule()["states"]}  # D-157 list (validation/no_inspection.json; empty since D-284)
LEVELS = ["mild", "central", "strong"]
LABEL = "stress scenario, not a forecast"


def run(st: str, level: str | None) -> dict:
    out = OUT / f"{st}_{level or 'none'}"
    args = ["node", "cli/run.ts", "--state", st, "--live", "--sensitivity", "skip", "--out-dir", str(out)]
    if level:
        args += ["--stress-lockin", level]
    subprocess.run(args, cwd=ROOT, check=True, capture_output=True)
    return json.loads((out / f"run_{st}.json").read_text())


def pick(r: dict) -> dict:
    vg = r["value_gap"]
    lr = r["long_range_context"]["state"]["baseline"]
    return {"net_homes_2027_2031": vg["net_homes_five_year"]["total"],
            "released_by_older_owners_2027_2031": vg["homes_reaching_market_five_year"]["released_by_older_owners"],
            "long_range_balance_2027_2040": lr["balance_2027_2040"], "long_range_status": lr["status"],
            "long_range_first_likely_surplus_year": lr["first_likely_surplus_year"]}


def delta(a: dict, b: dict) -> dict:
    return {k: b[k]["p50"] - a[k]["p50"] for k in ("net_homes_2027_2031", "released_by_older_owners_2027_2031", "long_range_balance_2027_2040")} | \
           {f"{k}_pct": round(100 * (b[k]["p50"] - a[k]["p50"]) / a[k]["p50"], 1) for k in ("net_homes_2027_2031", "released_by_older_owners_2027_2031") if a[k]["p50"]}


def check(a: dict, b: dict, run_b: dict) -> bool:
    d = delta(a, b)
    return (run_b.get("stress_scenario", {}).get("label") == LABEL and d["net_homes_2027_2031"] > 0
            and d["released_by_older_owners_2027_2031"] < 0 and isinstance(b["long_range_status"], str))


def main() -> int:
    jobs = [(st, lv) for st in [*SHOWN, *MASKED] for lv in [None, *LEVELS]]
    with ThreadPoolExecutor(max_workers=4) as ex:
        runs = dict(zip(jobs, ex.map(lambda j: run(*j), jobs)))
    params = {lv: {k: runs[("42", lv)]["stress_scenario"][k] for k in ("release_rate_multiplier", "share_to_market_multiplier", "new_construction_uplift")} for lv in LEVELS}
    doc = {"description": __doc__.split("\n\n")[0], "label": LABEL, "fitted": False, "decision": "D-165",
           "parameters": "assumptions/reporting/stress_lockin.yaml", "settings": params, "draws": "live (1,000)", "states": {}, "masked_states_pass_fail": {}}
    for st, name in SHOWN.items():
        base = pick(runs[(st, None)])
        by = {lv: pick(runs[(st, lv)]) for lv in LEVELS}
        dd = {lv: delta(base, by[lv]) for lv in LEVELS}
        doc["states"][st] = {"name": name, "unstressed": base, "stressed": by, "change_p50": dd,
                             "effect_range_mild_to_strong": {k: [dd["mild"][k], dd["strong"][k]] for k in dd["central"]},
                             "check": "pass" if all(check(base, by[lv], runs[(st, lv)]) for lv in LEVELS) else "fail"}
    for st, ab in MASKED.items():
        base = pick(runs[(st, None)])
        doc["masked_states_pass_fail"][ab] = "pass" if all(check(base, pick(runs[(st, lv)]), runs[(st, lv)]) for lv in LEVELS) else "fail"
    doc["passed"] = all(s["check"] == "pass" for s in doc["states"].values()) and all(v == "pass" for v in doc["masked_states_pass_fail"].values())
    (ROOT / "validation/stress_lockin.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    f = lambda r: f"{r['p50']:,} ({r['p10']:,}–{r['p90']:,})"
    md = ["# High mortgage-rate lock-in: stress scenario, not a forecast (D-165)", "",
          "Not fitted. The baseline omits mortgage-rate lock-in (E-129, D-162). Settings from assumptions/reporting/stress_lockin.yaml: "
          + "; ".join(f"{lv}: release rates ×{p['release_rate_multiplier']}, share reaching the market ×{p['share_to_market_multiplier']}, new construction +{p['new_construction_uplift']:.0%}" for lv, p in params.items()) + ".", "",
          "| State | Setting | Net homes 2027–2031 | Released by older owners | Long-range balance 2027–2040 | Long-range flag |", "|---|---|---|---|---|---|"]
    for st, s in doc["states"].items():
        md.append(f"| {s['name']} | none | {f(s['unstressed']['net_homes_2027_2031'])} | {f(s['unstressed']['released_by_older_owners_2027_2031'])} | {f(s['unstressed']['long_range_balance_2027_2040'])} | {s['unstressed']['long_range_status']} |")
        for lv in LEVELS:
            x, d = s["stressed"][lv], s["change_p50"][lv]
            md.append(f"| {s['name']} | {lv} | {f(x['net_homes_2027_2031'])}, {d['net_homes_2027_2031']:+,} | {f(x['released_by_older_owners_2027_2031'])}, {d['released_by_older_owners_2027_2031']:+,} | {f(x['long_range_balance_2027_2040'])}, {d['long_range_balance_2027_2040']:+,} | {x['long_range_status']} |")
    masked_txt = (" Masked states (D-157), pass/fail only: " + ", ".join(f"{k} {v}" for k, v in doc["masked_states_pass_fail"].items()) + "."
                  if doc["masked_states_pass_fail"] else " No state is on the no-inspection list (D-284), so none is run as pass/fail only.")
    md += ["", "Changes are P50 differences from the unstressed run (same seed)." + masked_txt, ""]
    (ROOT / "validation/stress_lockin.md").write_text("\n".join(md))
    print("\n".join(md))
    return 0 if doc["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
