"""Oklahoma public budget inputs, staged the way New Hampshire's were (D-404), for the Oklahoma budgets (fiscal lane
after D-415).

What:   For every Oklahoma county, the three local inputs the fiscal calculation needs, each from a national Census
        source fetched through the guard (pipeline/fiscal_fetch.py), so no state site is read for them:
          - per-pupil current spending: the county's school districts' current spending for elementary and secondary
            education over their fall enrolment (Census Annual Survey of School System Finances, FY2023, elsec23.txt;
            source fiscal_school_finance_2023, TCURELSC x 1,000 over V33, districts summed by their county code CONUM),
            measured;
          - effective property tax rate: the county's median real estate taxes paid over its median home value (ACS
            2020-2024 5-year B25103 over B25077, county; source fiscal_acs5_values), estimated, with the reason
            "effective rate from median taxes paid over median home value, not the statutory rate"; a county whose
            estimate is suppressed or whose margin of error exceeds its estimate has no staged rate (listed). The
            calculation itself uses the published run's own rate for the county (its pooled ACS rate,
            value_gap/counties/*/property_tax_rate/pooled), so the budgets and the homes come from one run; the staged
            rate is kept beside it for comparison;
          - county and municipal general spending per resident: each level's general spending (current operations,
            capital outlay, interest, assistance and payments to other governments; 2022 Census of Governments
            individual unit file, source fiscal_cog_finance_2022) over the county's residents (the county government's
            population in the same file), measured.
        Nothing here is specific to Oklahoma except the state code: the readers are pipeline/fiscal_inputs.py's own
        (school_finance, acs_county, cog), so the staged values are the ones pipeline/fiscal.py uses. No budget figure
        is computed here: pipeline/fiscal.py computes them from validation/fiscal/inputs_40.json, which holds the
        published Oklahoma run (outputs/hero_baselines/run_40.json, checked against its SHA-256).
Output: validation/fiscal/staged_inputs_40.json
Usage:  uv run --frozen python -m pipeline.fiscal_ok_staging
"""

from __future__ import annotations

import json
from pathlib import Path

from pipeline import fiscal_inputs as FI

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "validation/fiscal/staged_inputs_40.json"
ST = "40"
RATE_WHY = "effective rate from median taxes paid over median home value, not the statutory rate"


def per_pupil(school: dict) -> dict[str, dict]:
    """{county: per-pupil current spending} from fiscal_inputs.school_finance's county sums."""
    return {g: {"value": round(s["current_spending"] / s["pupils"]), "pupils": s["pupils"], "label": "measured",
                "basis": "the county's school districts (survey county code), current spending over fall enrolment"}
            for g, s in school.items() if s["pupils"] > 0 and s["current_spending"] > 0}


def tax_rates(acs: dict) -> tuple[dict[str, dict], list[str]]:
    """{county: effective rate} where both ACS estimates are usable (estimate > 0, margin of error no larger than the
    estimate); the counties without one are returned as a list, never filled in."""
    out, none = {}, []
    for g, c in sorted(acs.items()):
        t, v = c.get("b25103"), c.get("b25077")
        if all(x is not None and x["est"] > 0 and x["se"] * FI.Z90 <= x["est"] for x in (t, v)):
            out[g] = {"value": round(t["est"] / v["est"], 5), "label": "estimated", "why": RATE_WHY}
        else:
            none.append(g)
    return out, none


def spending_per_resident(cog: dict) -> dict[str, dict]:
    """{county: county and municipal general spending per resident} over the county government's population."""
    out = {}
    for g, c in cog.items():
        pop = c.get("population")
        if not pop:
            continue
        out[g] = {lv: {"value": round(c.get(f"{lv}_general_spending", 0) / pop, 2), "label": "measured"} for lv in ("county", "municipality")}
        out[g]["population"], out[g]["population_basis"] = pop, c.get("population_basis")
    return out


def build() -> dict:
    sch, sch_recs = FI.school_finance(ST)
    acs, acs_recs = FI.acs_county(ST)
    cog, _, cog_recs = FI.cog(ST)
    pp, (rates, no_rate), spr = per_pupil(sch), tax_rates(acs), spending_per_resident(cog)
    counties = sorted(set(pp) | set(rates) | set(spr))
    return {"what": "Oklahoma fiscal inputs staged from national Census sources: per-pupil current spending, the effective property tax rate, and county and municipal general spending per resident for each county; no budget figure is computed here",
            "decision": "D-416 (staged the way D-404 staged New Hampshire's)", "state_fips": ST,
            "built_by": "uv run --frozen python -m pipeline.fiscal_ok_staging",
            "counties": {g: {"per_pupil_current_spending": pp.get(g), "effective_property_tax_rate": rates.get(g), "general_spending_per_resident": spr.get(g)} for g in counties},
            "no_usable_rate": no_rate,
            "files": [r for r in sch_recs + acs_recs + cog_recs if r["file"] in ("elsec23.txt", "acsdt5y2024-b25103.dat", "acsdt5y2024-b25077.dat", "2022_Individual_Unit_File.zip")]}


def main() -> int:
    out = build()
    OUT.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    c = out["counties"].values()
    print(f"wrote {OUT.relative_to(ROOT)}: {len(out['counties'])} counties, {sum(1 for x in c if x['per_pupil_current_spending'])} with per-pupil spending, "
          f"{sum(1 for x in c if x['effective_property_tax_rate'])} with a rate, {sum(1 for x in c if x['general_spending_per_resident'])} with spending per resident")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
