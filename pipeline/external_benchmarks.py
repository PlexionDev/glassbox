"""External benchmark panel (W3, D-108): Glassbox headlines beside published projections.

What:   For every Pennsylvania and New Hampshire headline in a production run (no-reform baseline, net homes, each
        scenario increment, and the four Pennsylvania bill runs), the published projections that can be compared with
        it, the conversion to a 2027-2031 five-year figure where a defensible one exists, the ratio, and a one-line
        explanation of the gap. Headlines with no comparable published projection get an explicit row saying what was
        searched.
Why:    Glassbox was benchmarked only against simple statistical rules (docs/WEAKNESSES.md W3).
Inputs: production runs in outputs/ (make app, plus the two bill runs below); the published figures are hand-entered
        in SOURCES and PUBLISHED, each with its URL, date, definition and citation terms. No published data file is
        stored and nothing here feeds the model.
Output: validation/external_benchmarks.json and docs/EXTERNAL-BENCHMARKS.md (the table section).

Usage:
  uv run python -m pipeline.external_benchmarks --lead-with-extracts   (no model run: bill rows led by their extracts)
  node cli/run.ts --state 42 && node cli/run.ts --state 33
  node cli/run.ts --state 42 --exclude-places 4260000:42101,4261000:42003 --out-dir outputs/bill_sb1346
      (needs data/processed/acs5_place_housing.parquet, D-093; pass --data-dir to a folder that has it)
  node cli/run.ts --state 42 --set middle_max_units=4 --middle-parking market --reach-population hb2185 --out-dir outputs/bill_hb2185
      (HB 2185 on its own section 602(d) reading, the tiers by town size: the bill's official run from freeze-5, D-405)
  node cli/run.ts --state 42 --set middle_max_units=4 --middle-parking market --out-dir outputs/bill_hb2185_statewide
      (HB 2185 applied in every municipality: a what-if, labelled as such; D-424)
  uv run python -m pipeline.external_benchmarks
"""

from __future__ import annotations

import json
from pathlib import Path

from pipeline import cycle_bias
from pipeline.no_inspection import is_masked
from pipeline.provenance_doc import plain_dashes
from pipeline.run_ids import canonical, canonical_command

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "validation/external_benchmarks.json"
OUT_MD = ROOT / "docs/EXTERNAL-BENCHMARKS.md"
RETRIEVED = "2026-10-17"
YEARS = 5  # Glassbox horizon 2027-2031

RUNS = {
    "42": "outputs/run_42.json",
    "33": "outputs/run_33.json",
    "SB 1346": "outputs/bill_sb1346/run_42.json",
    "HB 2185": "outputs/bill_hb2185/run_42.json",
    "HB 2185 statewide": "outputs/bill_hb2185_statewide/run_42.json",
}

# D-157: the panel reads Pennsylvania and New Hampshire runs only; a no-inspection state must never be added here.
if any(is_masked(Path(v).stem.removeprefix("run_")) for v in RUNS.values()):
    raise SystemExit("no-inspection state in the external benchmark panel (D-157)")

SOURCES = {
    "pa_hap_2026": {
        "publisher": "Commonwealth of Pennsylvania (Governor's Office; Department of Community and Economic Development)",
        "title": "Pennsylvania Housing Action Plan 2026-2035",
        "date": "2026-02-12",
        "url": "https://dced.pa.gov/housing-and-development/pennsylvania-housing-action-plan/",
        "document_url": "https://dced.pa.gov/download/housing-action-plan-2026/?wpdmdl=128767",
        "pages": "letter page; p. 12 'Housing Supply vs. Demand'; p. 13 'Increasing Housing Demand, Stalled Housing Supply'",
        "quote": "Pennsylvania will need to add 450,000 new housing units to our supply by 2035",
        "method_stated": "Based on demographic trends, current construction rates and aging homes; source footnoted as DCED; method and base year not published.",
        "citation_terms": "State government publication; no license or reuse terms stated. Figures cited with attribution and one short quote; no text, tables or graphics reproduced.",
    },
    "nh_hna_2023": {
        "publisher": "New Hampshire Housing (New Hampshire Housing Finance Authority); prepared by Root Policy Research",
        "title": "2023 New Hampshire Statewide Housing Needs Assessment",
        "date": "2023-03",
        "url": "https://files.portsmouthnh.gov/files/planning/NH_Statewide-Housing-Needs-Assessment-2023.pdf",
        "document_url": "https://files.portsmouthnh.gov/files/planning/NH_Statewide-Housing-Needs-Assessment-2023.pdf",
        "pages": "Executive Summary pp. 1-7; Section IV (Need Forecasts) p. 1",
        "quote": "building permit activity must increase by 36% statewide through 2030",
        "method_stated": "Household growth from population projections at a 71% ownership rate, plus the 2022 shortage needed to reach 5% rental and 2% owner vacancy, smoothed over 2020-2040; year-round units only (seasonal demand reported separately).",
        "citation_terms": "Public housing-finance agency report; no license or reuse terms stated. Figures cited with attribution and one short quote; nothing reproduced. Copy used is the one posted by the City of Portsmouth; no newer statewide assessment was found.",
    },
    "ufg_2024": {
        "publisher": "Up for Growth",
        "title": "Housing Underproduction in the U.S. 2024",
        "date": "2024-10-29",
        "url": "https://upforgrowth.org/apply-the-vision/housing-underproduction-reports/",
        "document_url": "https://upforgrowth.org/wp-content/uploads/2024/10/2024_Housing-Underproduction-in-the-U.S.-Report_Final-c-1.pdf",
        "pages": "p. 10, map 'Units of underproduction, 2022'",
        "quote": "the gap between the housing we have and the housing we need",
        "method_stated": "Target units = (households + missing households) x 1.05, minus occupied units (total less second/vacation homes and uninhabitable units); a stock gap in 2022, not a flow.",
        "citation_terms": "Copyright Up for Growth; no reuse terms stated. Two state figures cited with attribution; map and data not reproduced. The 2025 edition's public dataset is metro-level only.",
    },
    "pa_hb2186_fiscal_note": {
        "publisher": "Pennsylvania House Appropriations Committee",
        "title": "Fiscal Note, House Bill 2186, PN 3373",
        "date": "2026-06-01",
        "url": "https://www.palegis.us/legislation/bills/2025/hb2186",
        "document_url": "https://www.palegis.us/WU01/LI/BI/FN/2025/0/HB2186P3373.pdf",
        "pages": "p. 1",
        "quote": "This bill will have no impact on commonwealth funds.",
        "method_stated": "Fiscal effect on state funds only; no housing-unit estimate.",
        "citation_terms": "Official legislative record; cited with attribution.",
    },
}

# What was searched for a published projection of each reform's effect (all checked 2026-10-17).
SEARCHED_PA_REFORM = [
    "Pennsylvania Housing Action Plan 2026-2035 (lists ADUs, missing middle and parking reform as actions; no unit estimate for any)",
    "palegis.us bill pages for HB 2186, SB 1346, HB 2185 and HB 2155 (fiscal note only for HB 2186: no housing-unit estimate; none posted for the other three)",
    "PHFA Pennsylvania Comprehensive Housing Study (March 2024): affordability deficit only, no reform-effect projection",
    "Pew Charitable Trusts Pennsylvania housing brief (March 2025): historical permits vs households, recommends reforms, no projection",
    "Terner Center: reform-effect estimates are for California (SB 9) and none for Pennsylvania",
    "Up for Growth 2024 and 2025 reports: shortage levels only, no reform-effect projection",
    "Press and advocacy coverage of HB 2186 / SB 1346 (no unit estimate found)",
]
SEARCHED_NH_REFORM = [
    "2023 New Hampshire Statewide Housing Needs Assessment (recommends local and state action; no reform-effect estimate)",
    "HB 577 (2025) ADU law: bill record, NH Municipal Association guidance, NH BEA summary of changes (no unit estimate found)",
    "Terner Center: no New Hampshire estimates",
    "Up for Growth 2024 and 2025 reports: shortage levels only",
]
NOT_USED = [
    "National shortage estimates by mortgage and listing firms and realtor groups: national or metro level, and their reuse terms were not confirmed, so not cited",
    "Sources the repo rules restrict were not consulted",
]

# Headlines computed on baseline homes or equal to it, which inherit limit 23's low bias (docs/MODEL_AND_ASSUMPTIONS.md).
INHERITS_LOW_BIAS = {"baseline", "net_homes", "parking_benchmark", "fee_benchmark", "fee_companion_documented_fees"}

# Limit 23's text carries both bias figures with their start years, from the cycle file (Paul, 2026-10-19).
_BIAS = cycle_bias.short_disclosure(json.loads((ROOT / "validation/baseline_cycle_bias.json").read_text()))
LIMIT23_BASELINE = (
    f"Limit 23 applies: {_BIAS}, so in an expansion actual permits are more likely above this figure than below it."
)
LIMIT23_NET = (
    f"Limit 23 applies to the permitted component: {_BIAS}, so in an expansion actual net additions are more likely above "
    "this figure than below it."
)
LIMIT23_INCREMENT = (
    # Paul's ruling (2026-12-10) on the economist review: the parking and fee lean is stated as uncertain in both directions
    "Parking and fee effects could run high or low. Higher parking costs would make the effects larger; fee savings that "
    f"partly go into land prices would make them smaller. Net direction uncertain. Limit 23 applies: this increment is "
    f"computed on baseline homes and carries the baseline's errors ({_BIAS})."
)



# SB 1346's row label states its reach with the reading the law package uses (D-204); a test checks the committed
# outputs carry this exact text, so a full regeneration reproduces it.
SB1346_LABEL = "SB 1346 (ADU by right; the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether \"home rule municipality\" brings them in is a question for counsel)"

def _p(r: dict) -> dict:
    return {"p10": r["p10"], "p50": r["p50"], "p90": r["p90"]}


def _scenario(run: dict, name: str) -> dict:
    hit = next((s for s in run["scenarios"] if s["scenario"] == name), None)
    if hit is None:
        raise KeyError(f"run {run['run_id']}: no scenario {name!r}")
    return hit["increment_vs_baseline"]["five_year_total"]


def _cmp(source: str, figure: str, definition: str, conversion: str | None, comparable: float | None,
         gb_p50: float, kind: str, explanation: str, comparable_range: list[float] | None = None) -> dict:
    return {
        "source": source,
        "published_figure": figure,
        "published_definition": definition,
        "conversion_to_2027_2031": conversion,
        "comparable_five_year": None if comparable is None else round(comparable),
        "comparable_five_year_range": comparable_range,
        "ratio_glassbox_p50_to_published": None if comparable is None else round(gb_p50 / comparable, 3),
        "comparability": "converted" if comparable is not None else "side_by_side",
        "gap_kind": kind,
        "gap_explanation": explanation,
    }


def build() -> dict:
    runs = {k: json.loads((ROOT / v).read_text()) for k, v in RUNS.items()}
    pa, nh = runs["42"], runs["33"]
    rows: list[dict] = []

    def gb(run: dict, label: str, measure: str, rng: dict) -> dict:
        return {"label": label, "measure": measure, **_p(rng), "run_id": canonical(run["run_id"]),
                "command": canonical_command(run["run_id"], run["reproduce"]["command"])}

    # ---------------- Pennsylvania baseline
    hap_need_5 = 450_000 / 10 * YEARS            # 225,000
    hap_current_5 = (450_000 - 185_000) / 10 * YEARS  # 132,500 (26,500 a year)
    b = pa["baseline"]["five_year_total"]
    rows.append({
        "id": "PA-baseline", "state": "42", "headline": "baseline", "bill": None,
        "glassbox": gb(pa, "No-reform baseline", "homes permitted (Census Building Permits Survey units), statewide, 2027-2031", b),
        "comparisons": [
            _cmp("pa_hap_2026", "Shortfall of nearly 185,000 units by 2035 at the current build rate, against a need of 450,000; production must rise 18,500 a year (nearly 70%)",
                 "Housing units added to supply over the plan period 2026-2035 at the 'current build rate' (450,000 - 185,000 = 265,000; 26,500 a year, which the plan's +18,500 a year and 'nearly 70%' confirm). Whether permits or completions is not stated.",
                 "26,500 a year x 5", hap_current_5, b["p50"], "agreement",
                 "Agree within about 5%, but not independently: both carry recent building forward (the plan's 26,500 a year; Glassbox's recent 25,280 permits a year, with its median about 10% above that pace since E-117 moved each county's median onto its recent level). If limit 23's low bias holds, actual permits would run above the plan's current-rate path."),
            _cmp("pa_hap_2026", "450,000 new housing units needed by 2035",
                 "Homes needed to meet projected demand and replace aging homes, 2026-2035 (a target, not a forecast)",
                 "450,000 / 10 years x 5", hap_need_5, b["p50"], "definition",
                 "Definition: a need target, not a forecast; current law reaches about 62% of the needed pace, a five-year gap of about 86,000, close to the plan's own shortfall (about 92,500 per five years; this follows from the 1.05 ratio above)."),
            _cmp("ufg_2024", "Pennsylvania underproduction 105K units (2022)",
                 "Stock gap in 2022: target units (households incl. missing households x 1.05) minus occupied stock; a level, not a five-year flow",
                 None, None, b["p50"], "definition",
                 "Not convertible: a one-time stock gap, not a production pace; closing it would take production above household growth and replacement by about 105,000."),
        ],
        "no_comparable_published_projection": False, "searched": [], "limit_23": LIMIT23_BASELINE,
    })
    nhm = pa["value_gap"]["net_homes_five_year"]["total"]
    rows.append({
        "id": "PA-net-homes", "state": "42", "headline": "net_homes", "bill": None,
        "glassbox": gb(pa, "Net homes (new permitted + long-term vacant returned, net)", "net additions to homes in use, 2027-2031", nhm),
        "comparisons": [
            _cmp("pa_hap_2026", "450,000 new housing units needed by 2035",
                 "Homes needed to meet projected demand and replace aging homes, 2026-2035",
                 "450,000 / 10 years x 5", hap_need_5, nhm["p50"], "definition",
                 "Definition: net homes add vacant homes returned to use and subtract demolitions, which the plan's need counts as replacement; current law reaches about 74% of the needed pace (a target, not a forecast)."),
        ],
        "no_comparable_published_projection": False, "searched": [], "limit_23": LIMIT23_NET,
    })

    # ---------------- Pennsylvania scenarios and bills
    gap5 = 18_500 * YEARS  # the plan's added production per five years
    scen = [
        ("adu_benchmark", "ADU benchmark (one detached ADU per single-family lot, no parking)", False),
        ("missing_middle_benchmark", "Missing-middle benchmark (2-6 homes on single-family lots)", False),
        ("parking_benchmark", "Parking benchmark (minimums removed for 2+ home buildings)", True),
        ("tod_benchmark", "TOD benchmark (density near major transit stops)", False),
        ("fee_benchmark", "Fee benchmark ($50,000 to $25,000 per home)", True),
        ("fee_companion_documented_fees", "Fee companion (50% cut of documented-or-pooled county fees, E-101)", True),
    ]
    for name, label, _ in scen:
        inc = _scenario(pa, name)
        rows.append(_noproj("PA-" + name, "42", name, None, gb(pa, label, "additional homes permitted vs the no-reform baseline, 2027-2031", inc),
                            SEARCHED_PA_REFORM, LIMIT23_INCREMENT if name in INHERITS_LOW_BIAS else None,
                            {"plan_added_production_five_year": gap5,
                             "share_of_plan_gap": round(inc["p50"] / gap5, 3),
                             "note": "Context only, not a benchmark: the increment as a share of the Housing Action Plan's +18,500 homes a year (92,500 per five years)."}))
    bills = [
        ("HB 2186", "adu_benchmark", pa, "HB 2186 (ADU by right, all municipalities): detached ADUs only (its headline counts all ADU types, D-175)", False),
        ("SB 1346", "adu_benchmark", runs["SB 1346"], SB1346_LABEL, False),
        ("HB 2185", "missing_middle_benchmark", runs["HB 2185"], "HB 2185 (duplex to quadplex by right, no parking minimums for them), on its own section 602(d) reading: homes allowed by town size (the bill's official run)", False),
        ("HB 2185 statewide", "missing_middle_benchmark", runs["HB 2185 statewide"], "HB 2185 applied in every municipality (a what-if, not the bill's reading)", False),
        ("HB 2155", "parking_benchmark", pa, "HB 2155 (no municipal parking minimums): parking benchmark unchanged", True),
    ]
    for bill, name, run, label, _ in bills:
        inc = _scenario(run, name)
        row = _noproj("PA-" + bill.replace(" ", ""), "42", name, None if bill.endswith("statewide") else bill, gb(run, label, "additional homes permitted vs the no-reform baseline, 2027-2031", inc),
                      SEARCHED_PA_REFORM, LIMIT23_INCREMENT if name in INHERITS_LOW_BIAS else None,
                      {"plan_added_production_five_year": gap5, "share_of_plan_gap": round(inc["p50"] / gap5, 3),
                       "note": "Context only, not a benchmark: the increment as a share of the Housing Action Plan's +18,500 homes a year."})
        if bill == "HB 2186":
            row["comparisons"].append(_cmp("pa_hb2186_fiscal_note", "No impact on commonwealth funds (no housing-unit estimate)",
                                           "State fiscal cost only", None, None, inc["p50"], "definition",
                                           "Not comparable: the only official estimate for any of the four bills covers state funds, not homes."))
        rows.append(row)

    # ---------------- New Hampshire
    b = nh["baseline"]["five_year_total"]
    hna_permit_5 = 4_000 * 1.36 * YEARS            # 27,200
    hna_2030_5 = 59_934 / 10 * YEARS               # 29,967
    hna_2040_5 = 88_395 / 20 * YEARS               # 22,099
    seasonal_lo, seasonal_hi = 102_200 / 20 * YEARS, 111_700 / 20 * YEARS
    rows.append({
        "id": "NH-baseline", "state": "33", "headline": "baseline", "bill": None,
        "glassbox": gb(nh, "No-reform baseline", "homes permitted (Census Building Permits Survey units), statewide, 2027-2031", b),
        "comparisons": [
            _cmp("nh_hna_2023", "Permits must rise 36% through 2030 from about 4,000 a year (2017-2021)",
                 "Required building-permit pace to meet year-round need through 2030 (about 5,440 a year)",
                 "4,000 x 1.36 x 5", hna_permit_5, b["p50"], "agreement",
                 "Close (ratio about 0.98): recent permits (about 4,850 a year) are about 89% of the required pace; Glassbox's median (about 5,340 a year) sits about 10% above recent pace, which brings it near. Not an independent check: the published figure is a target. The requirement runs to 2030, Glassbox covers 2027-2031."),
            _cmp("nh_hna_2023", "59,934 year-round units needed 2020-2030 (includes part of the 2022 shortage of 23,670, smoothed over 2020-2040)",
                 "Year-round housing units needed, 2020-2030, shortage smoothed over 2020-2040; excludes seasonal and second homes",
                 "59,934 / 10 years x 5", hna_2030_5, b["p50"], "horizon",
                 "Horizon and definition: the 2020s need front-loads growth that the 2030s do not repeat; permits also include seasonal homes the need excludes, so year-round supply falls short by more than the ratio shows."),
            _cmp("nh_hna_2023", "88,395 year-round units needed 2020-2040; 102,200-111,700 including seasonal and second-home demand",
                 "Housing units needed, 2020-2040, including seasonal and second-home demand (the definition closest to all permits)",
                 "106,950 (midpoint) / 20 years x 5", (seasonal_lo + seasonal_hi) / 2, b["p50"], "definition",
                 "Current law meets the twenty-year average need including seasonal homes (ratio about 1.00; a target, not a forecast); the year-round-only figure (22,099 per five years) is below the baseline because it averages in a slower 2030s.",
                 [round(seasonal_lo), round(seasonal_hi)]),
            _cmp("ufg_2024", "New Hampshire underproduction 26K units (2022)",
                 "Stock gap in 2022, a level, not a five-year flow",
                 None, None, b["p50"], "definition",
                 "Not convertible: a one-time stock gap of the same order as the assessment's 23,670 shortage (2022)."),
        ],
        "no_comparable_published_projection": False, "searched": [], "limit_23": LIMIT23_BASELINE,
    })
    nhm = nh["value_gap"]["net_homes_five_year"]["total"]
    rows.append({
        "id": "NH-net-homes", "state": "33", "headline": "net_homes", "bill": None,
        "glassbox": gb(nh, "Net homes (new permitted + long-term vacant returned, net)", "net additions to homes in use, 2027-2031", nhm),
        "comparisons": [
            _cmp("nh_hna_2023", "59,934 year-round units needed 2020-2030",
                 "Year-round housing units needed, 2020-2030 (net additions to the year-round stock)",
                 "59,934 / 10 years x 5", hna_2030_5, nhm["p50"], "definition",
                 "Current law falls about 13% short of the 2020s year-round need (a target, not a forecast); permits include seasonal homes the need excludes, so year-round additions are likely lower still."),
        ],
        "no_comparable_published_projection": False, "searched": [], "limit_23": LIMIT23_NET,
    })
    for name, label, _ in [
        ("adu_benchmark", "ADU benchmark (increment over current law RSA 674:71-73)", False),
        ("missing_middle_benchmark", "Missing-middle benchmark (2-6 homes on single-family lots)", False),
        ("parking_benchmark", "Parking benchmark (minimums removed for 2+ home buildings)", True),
        ("tod_benchmark", "TOD benchmark (density near major transit stops)", False),
        ("fee_benchmark", "Fee benchmark ($50,000 to $25,000 per home)", True),
    ]:
        inc = _scenario(nh, name)
        rows.append(_noproj("NH-" + name, "33", name, None, gb(nh, label, "additional homes permitted vs the no-reform baseline, 2027-2031", inc),
                            SEARCHED_NH_REFORM, LIMIT23_INCREMENT if name in INHERITS_LOW_BIAS else None, None))

    lead_with_extracts(rows)
    for r in rows:
        summary = json.loads((ROOT / f"validation/golden/live/run_{r['state']}.json").read_text())["summary"]
        r["golden_live_p50_at_build"] = summary[_golden_key(r["headline"])]

    return {
        "decision": "D-108",
        "weakness": "W3",
        "retrieved": RETRIEVED,
        "horizon": "2027-2031",
        "conversion_rule": "A published figure is converted only when it is a statewide flow over a stated period: its annual average x 5 years. Stock gaps (a level at one date) and figures with no unit count are shown side by side with the difference in definition stated, with no ratio.",
        "ratio": "Glassbox P50 / converted published figure",
        "freshness": "Each row stores the golden live P50 of its headline at build time (golden_live_p50_at_build); a test fails when the golden runs move, so the panel must be rebuilt after any change to model outputs.",
        "inputs_note": "SB 1346 run used the Census ACS place table (acs5_place_housing) built in the bills worktree, since the shared processed folder lacks it; all other data identical (the plain PA run gives the same run ID with that folder).",
        "sources": SOURCES,
        "not_used": NOT_USED,
        "rows": rows,
    }


# Coordinator's ruling (2026-12-12, D-532 follow-up): each bill row leads with the figure the app shows, read from the
# bill's published run extract (docs/generated/runs/<name>.json, read by name only), with that extract's run ID and
# command. Where the row's own run counts detached ADUs only, that figure stays as a second, labelled like-for-like
# line with its own run ID and exact command, never the headline. The statewide HB 2185 what-if has no extract.
EXTRACT_HEADLINE = {  # bill: (extract name, where its headline sits in the extract, label)
    "HB 2186": ("pa_hb2186", ("adu_all_types_scenario", "increment_vs_baseline", "five_year_total"),
                "HB 2186 (ADU by right, all municipalities): all ADU types, the bill's headline"),
    "SB 1346": ("pa_sb1346", ("adu_all_types_scenario", "increment_vs_baseline", "five_year_total"),
                SB1346_LABEL + ": all ADU types, the bill's headline"),
}
LIKE_FOR_LIKE_LABEL = "detached ADUs only, to match the outside study"
WHAT_IF_LABEL = "no published extract; a what-if"


def lead_with_extracts(rows: list[dict]) -> list[dict]:
    """Idempotent: a row already led by its extract keeps its like-for-like line and refreshes the headline."""
    for r in rows:
        if r.get("bill") in EXTRACT_HEADLINE:
            name, path, label = EXTRACT_HEADLINE[r["bill"]]
            ex = json.loads((ROOT / f"docs/generated/runs/{name}.json").read_text())
            node = ex
            for k in path:
                node = node[k]
            if "like_for_like" not in r:
                lfl = dict(r["glassbox"])
                lfl["label"] = f"{r['bill']}, {LIKE_FOR_LIKE_LABEL}"
                r["like_for_like"] = lfl
            r["glassbox"] = {"label": label, "measure": r["glassbox"]["measure"], **_p(node), "run_id": canonical(ex["run_id"]),
                             "command": canonical_command(ex["run_id"], ex["reproduce"]["command"]), "source": f"docs/generated/runs/{name}.json"}
        elif r["id"] == "PA-HB2185statewide" and WHAT_IF_LABEL not in r["glassbox"]["label"]:
            r["glassbox"]["label"] += f"; {WHAT_IF_LABEL}"
    return rows


def _golden_key(headline: str) -> str:
    return {"baseline": "baseline_p50", "net_homes": "net_homes_p50"}.get(headline, f"{headline}_five_year_p50")


def _noproj(rid: str, state: str, headline: str, bill: str | None, glassbox: dict, searched: list[str],
            limit23: str | None, context: dict | None) -> dict:
    return {
        "id": rid, "state": state, "headline": headline, "bill": bill, "glassbox": glassbox, "comparisons": [],
        "no_comparable_published_projection": True,
        "gap_explanation": "No comparable published projection of this reform's effect in this state was found; nothing to compare.",
        "searched": list(searched), "limit_23": limit23, "context": context,
    }


def _fmt(x: float | None) -> str:
    return "n/a" if x is None else f"{x:,.0f}"


def render_table(doc: dict) -> str:
    lines = ["| Headline | Glassbox P50 (range), run | Published | Comparable 2027–31 | Ratio | Gap explained |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in doc["rows"]:
        g = r["glassbox"]
        state = "PA" if r["state"] == "42" else "NH"
        head = f"{state}: {g['label']}"
        gbtxt = f"{g['p50']:,} ({g['p10']:,}–{g['p90']:,}), `{g['run_id']}`"
        first = True
        if r["no_comparable_published_projection"]:
            ctx = r.get("context")
            extra = f" Context: {ctx['share_of_plan_gap']:.1%} of the Housing Action Plan's added production." if ctx else ""
            lines.append(f"| {head} | {gbtxt} | No comparable published projection (searched: see below) | n/a | n/a | {r['gap_explanation']}{extra}{' ' + r['limit_23'] if r['limit_23'] else ''} |")
            first = False
        for i, c in enumerate(r["comparisons"]):
            src = doc["sources"][c["source"]]
            ratio = "n/a" if c["ratio_glassbox_p50_to_published"] is None else f"{c['ratio_glassbox_p50_to_published']:.2f}"
            comp = _fmt(c["comparable_five_year"])
            if c["comparable_five_year_range"]:
                comp += f" ({c['comparable_five_year_range'][0]:,}–{c['comparable_five_year_range'][1]:,})"
            lead = first and i == 0
            note = c["gap_explanation"] + (f" {r['limit_23']}" if (r["limit_23"] and lead) else "")
            lines.append(f"| {head if lead else '″'} | {gbtxt if lead else '″'} | {src['publisher'].split(';')[0].split(' (')[0]}, {src['date']}: {c['published_figure']} | {comp} | {ratio} | {note} |")
        if r.get("like_for_like"):
            x = r["like_for_like"]
            lines.append(f"| {state}: {x['label']} (not the headline) | {x['p50']:,} ({x['p10']:,}–{x['p90']:,}), `{x['run_id']}` | Like-for-like line for studies that count detached ADUs only | n/a | n/a | Reproduce: `{x['command']}` |")
    return plain_dashes("\n".join(lines))  # D-366: no en or em dash in the document


def render_searched(doc: dict) -> str:
    out = []
    for state, name in (("42", "Pennsylvania"), ("33", "New Hampshire")):
        row = next(r for r in doc["rows"] if r["state"] == state and r["no_comparable_published_projection"])
        out.append(f"**Searched for {name} reform projections (nothing comparable found):**\n")
        out += [f"- {x}" for x in row["searched"]]
        out.append("")
    out.append("**Not used:**\n")
    out += [f"- {x}" for x in doc["not_used"]]
    return plain_dashes("\n".join(out))


BEGIN, END = "<!-- BEGIN TABLE (pipeline/external_benchmarks.py) -->", "<!-- END TABLE -->"
BEGIN_S, END_S = "<!-- BEGIN SEARCHED (pipeline/external_benchmarks.py) -->", "<!-- END SEARCHED -->"


def name_canonical_runs(node) -> None:
    """One run ID per figure (pipeline/run_ids.py): every Glassbox figure names the app's run, whose committed copy it was
    read from (same figures), with that run's command."""
    if isinstance(node, dict):
        if isinstance(node.get("run_id"), str):
            rid = node["run_id"]
            node["run_id"] = canonical(rid)
            if isinstance(node.get("command"), str):
                node["command"] = canonical_command(rid, node["command"])
        for v in node.values():
            name_canonical_runs(v)
    elif isinstance(node, list):
        for v in node:
            name_canonical_runs(v)


def main(argv: list[str] | None = None) -> None:
    import sys
    args = sys.argv[1:] if argv is None else argv
    if "--lead-with-extracts" in args:  # no model run: apply the ruling to the committed panel
        doc = json.loads(OUT_JSON.read_text())
        lead_with_extracts(doc["rows"])
    else:
        doc = build()
    name_canonical_runs(doc)
    OUT_JSON.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    md = OUT_MD.read_text()
    a, b = md.index(BEGIN) + len(BEGIN), md.index(END)
    md = md[:a] + "\n" + render_table(doc) + "\n" + md[b:]
    a, b = md.index(BEGIN_S) + len(BEGIN_S), md.index(END_S)
    OUT_MD.write_text(md[:a] + "\n" + render_searched(doc) + "\n" + md[b:])
    print(f"wrote {OUT_JSON.relative_to(ROOT)} ({len(doc['rows'])} rows) and the table in {OUT_MD.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
