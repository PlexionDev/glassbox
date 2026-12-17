"""Evidence tables behind the reform figures (D-532): measured effects, pooled reform calibration, the baseline against
the naive rule and the headlines beside outside estimates.

What:   1. A measured-effects table for every reform lever the benchmarks and the Pennsylvania bills use (ADUs, missing
           middle, parking, fees, transit, the ADU approval deadline): each study's design, comparison group, measured
           effect and range, how it carries to a new place, and an evidence grade; beside it the model's current central
           value read from assumptions/scenarios.yaml, and plainly whether that value is a measured effect or a raw rate
           counted after a reform. Every study figure is copied from the committed evidence tables
           (validation/evidence/k*.json) by study id; nothing is typed here but the design, transfer and grade words.
        2. A pooled reform calibration table built only from results already scored and on record in the approved
           calibration card (validation/calibration_card.json): forecast, actual, actual over the middle estimate,
           inside the range or not, held out or not. The locked ADU set's single result is copied as recorded. No
           outcome is read, nothing is scored or rescored; the ratio is arithmetic on the two recorded figures.
        3. The no-reform baseline against the naive rule (the last three years' average times five), copied from the
           back-test records already on file (validation/baseline_benchmarks.json, validation/baseline_benchmarks_rolling.json,
           validation/humming.json, validation/accuracy/e188_result.json). No back-test is rerun.
        4. Each headline beside outside published estimates, from the outside-estimates panel (validation/external_benchmarks.json),
           and, for the reform figures that have no published projection, the model's implied rate per eligible lot
           beside the measured rates of places that made the same reform.
        The tables are evidence shown beside the current figures. They change no model value and no shipped figure.
Output: validation/effects/{measured_effects,reform_calibration,baseline_vs_naive,outside_estimates}.json,
        app/public/bundles/evidence.json (the Methods and evidence page and the test record page read it) and the
        generated tables in docs/EVIDENCE-EFFECTS.md.
Usage:  uv run --frozen python -m pipeline.evidence_tables          (write)
        uv run --frozen python -m pipeline.evidence_tables --check  (fail if any output differs from a fresh build)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "validation/effects"
BUNDLE = ROOT / "app/public/bundles/evidence.json"
DOC = ROOT / "docs/EVIDENCE-EFFECTS.md"

CARD = "validation/calibration_card.json"
SCENARIOS = "assumptions/scenarios.yaml"
CLOCKS = "assumptions/levers/approval_clocks.yaml"
BENCH = "validation/baseline_benchmarks.json"
ROLLING = "validation/baseline_benchmarks_rolling.json"
HUMMING = "validation/humming.json"
E188 = "validation/accuracy/e188_result.json"
EXTERNAL = "validation/external_benchmarks.json"
PA_ANSWERS = "app/public/bundles/pa/answers.json"

# Files this builder may read. Never a sealed path: the locked set, the sealed county-years, the retrocast and fresh ADU
# folders and data/asof are not read; the card is the approved record of their scored results.
SEALED_PREFIXES = ("validation/locked_test_set.json", "validation/sealed_county_years.json", "validation/retrocasts",
                   "validation/fresh_adu", "data/asof", "data/raw_asof", "data/partc_parcels", "docs/generated/runs")

DISPLAY_FIGURES = "app/public/bundles/display_figures.json"

GRADES = {
    "A": "A causal design with a comparison group, measuring the same quantity the model uses, in US places like the target.",
    "B": "A causal design with a comparison group, but a different quantity or a different kind of place, so carrying it to Pennsylvania needs a stated step.",
    "C": "Counts before and after a reform, or cost surveys, with no comparison group: they show what happened, not what the reform caused.",
    "D": "No measured figure: the value is the project's judgment, kept on the sensitivity panel.",
}

# --------------------------------------------------------------------------------------------- 1. measured effects
# Each study: (evidence file, study id, design, comparison group, how it carries to a new place, grade). The figures
# (estimate, units, range, place, years, authors, link) are copied from the evidence file by id.
LEVERS: list[dict] = [
    {
        "id": "adu", "name": "Accessory dwelling units (ADUs)", "bills": ["HB 2186", "SB 1346"],
        "params": [(SCENARIOS, "adu_transfer_factor_outside_ca"), (SCENARIOS, "adu_uptake_home_value_elasticity")],
        "central_kind": "raw_rate_mostly_effect",
        "central_plain": "The model starts from the ADU permits per eligible lot that California counties issued after the state's 2017 ADU laws, fitted county by county, adjusts them for local home values, rents and costs, and scales them to every other state by a judgment factor. That is a rate counted after a reform, not a measured effect. Before those laws California issued few ADUs, so most of the post-reform rate is the reform's doing; the project's own attempt to measure the effect against other states failed its checks.",
        "studies": [
            ("k04_adu_transfer", "marantz_elmendorf_kim_furman_adu_rate", "Permits matched to parcels in California cities after the state's ADU laws", "None for the level: a count after the reform", "The same kind of figure as the model's California level. The model carries it to other states through home values, rents and costs and then the judgment factor; this study does not test that step.", "C"),
            ("k04_adu_transfer", "seattle_opcd_adu_2024_nr", "City permit counts before and after a 2019 reform", "The same city before the reform (about 245 ADU permits in 2018); no comparison city", "Seattle allows two ADUs per lot and has far higher home values than Pennsylvania; the model's home-value step, not this rate, is what carries to a new place.", "C"),
            ("k04_adu_transfer", "portland_rip_year1_adu", "City permit counts in the first year after a reform", "None: one year after the reform", "Portland had waived ADU fees since about 2010, so this rate is not a first-reform rate.", "C"),
            ("k05_adu_home_value", "marantz_elmendorf_kim_2023_rent", "Parcel-level model within California cities, with city effects", "Parcels in lower-rent areas of the same cities", "A within-city effect of rent, a different quantity from the model's effect of home values across counties.", "B"),
        ],
        "own": [{"case": "ca_adu_2017", "text": "Measured in this project against other states (a difference in differences and a synthetic control): between 3,500 and 16,100 more ADU-type permits over 2018 and 2019, but both checks failed (California's path before the laws already differed from other states', and neither estimate stood out from fake reform dates), so it is not a usable measured effect.", "must_contain": ["3,500", "16,100"]}],
        "grade": "C",
        "grade_why": "Counts after reforms in California, Seattle and Portland, no comparison group; the one measured effect failed its checks.",
    },
    {
        "id": "missing_middle", "name": "Missing middle: two to four (or six) homes on single-family lots", "bills": ["HB 2185"],
        "params": [(SCENARIOS, "mm_portland_rate_per_1000"), (SCENARIOS, "mm_substitution_share")],
        "central_kind": "raw_rate",
        "central_plain": "The central value today is a raw rate counted after a reform: Portland's middle homes permitted per 1,000 eligible single-family lots a year after its 2021 reform. It is not a measured effect. It has no comparison group, and it counts every middle home permitted, including homes on lots that would otherwise have had a new house: Portland's first year had 271 middle homes on 81 lots. Portland's own count of homes in two to four unit buildings, measured in this project against a comparison series, points the other way, though that estimate failed its checks.",
        "studies": [
            ("k06_missing_middle", "portland_rip_year1_mh", "City permit counts in the first year after a reform", "None: one year after the reform", "Portland's rents and costs differ from Pennsylvania's; the model carries the rate through its own count of where such projects pay. Pennsylvania's single-family zones mostly ban these homes today, so little would be built there anyway.", "C"),
            ("k06_missing_middle", "portland_bps_middle_housing_2025_zone_avg", "City permit counts over 2018 to mid-2024, before and after the reform", "None: an average over years before and after", "As above; the averaging window mixes years before and after the reform.", "C"),
            ("k06_missing_middle", "portland_bps_middle_housing_2025_by_area_2023", "Permit counts in one part of the city, before and after", "The same area before the reform (0.47 to 0.70 per 1,000 lots a year)", "The densest, highest-demand part of Portland; an upper end, not a typical rate.", "C"),
            ("k10_tod_upzoning", "stacy2023_landuse_reforms", "Panel of US cities with city trends", "Cities that did not change their rules in the same years", "A citywide share of the housing stock for a mix of loosening reforms, not only two to four unit buildings, so it bounds rather than sets the rate.", "B"),
        ],
        "own": [
            {"case": "portland_rip_2020", "text": "Measured in this project for Portland against a comparison series: between 904 and 358 fewer homes in two to four unit buildings over 2021 to 2025 than the comparison, but the estimate failed its checks (the paths before the reform already differed), so it is not attributed to the reform.", "must_contain": ["904", "358"]},
            {"case": "mpls_2040_2019", "text": "Measured for Minneapolis: between 134 and 201 more homes in two to four unit buildings over 2020 to 2024 than the comparison, but the estimate failed its checks, so it is not attributed to the reform.", "must_contain": ["134", "201"]},
        ],
        "grade": "C",
        "grade_why": "One city's raw rate after its reform; the only causal panel covers a mix of reforms; the project's own estimates failed their checks.",
    },
    {
        "id": "parking", "name": "Parking minimums removed", "bills": ["HB 2155", "HB 2185 (its parking clause)"],
        "params": [(SCENARIOS, "parking_share_dropped"), (SCENARIOS, "parking_cost_per_space"), (SCENARIOS, "parking_spaces_required_per_unit")],
        "central_kind": "measured_share_derived_homes",
        "central_plain": "The share of required spaces builders skip once minimums go is measured (studies of Buffalo, Seattle, Champaign and London). No study measures the homes added. The model turns the skipped spaces into a cost saving per home and then into homes through its response of building to cost, which runs below published long-run estimates (see fees). The parking scenario has no past reform to test against.",
        "studies": [
            ("k03_parking_supply", "hess_rehler2021_aggregate", "Spaces built by each project compared with what the repealed code would have required", "The same projects under the old code", "Buffalo's single-use residential projects built more than the old minimum; suburban Pennsylvania may sit at the low end.", "B"),
            ("k03_parking_supply", "gabbe2020_seattle", "Spaces built compared with the earlier requirement for the same projects", "The same projects under the earlier requirement", "Seattle's transit areas; denser than most of Pennsylvania.", "B"),
            ("k03_parking_supply", "sohoni_lee2024_champaign", "Before and after comparison of spaces built over about seven years", "Projects before the reform", "Downtown and student housing; an upper end for Pennsylvania suburbs.", "B"),
            ("k03_parking_supply", "li_guo2014_london", "Matched pairs of neighboring developments", "Similar nearby developments before the reform", "London; a different market and a maximum as well as a minimum changed.", "B"),
            ("k02_parking_cost", "wgi2024_median", "Median of actual structured parking project costs", "None: a cost survey", "National median; Pittsburgh's location factor is listed in the source.", "C"),
            ("k02_parking_cost", "bae2024_portland_surface", "Prototype cost estimate", "None: a cost estimate", "A surface space; most new Pennsylvania small buildings park on the surface.", "C"),
        ],
        "own": [],
        "grade": "C",
        "grade_why": "Spaces skipped are measured with comparison groups (B); the homes added are not measured anywhere (D).",
    },
    {
        "id": "fees", "name": "Development fees cut", "bills": [],
        "params": [(SCENARIOS, "yield_dispersion"), (SCENARIOS, "share_penciling_now")],
        "derived": {"k": "k01_output_response", "group": "Flow elasticity of permits/starts to price, long run (US)", "label": "The literature check's own model figure, in % more homes per 1% lower cost (the response to a very small cost change at its two inputs' central values, then the 5th to 95th percentile over draws of those two inputs)",
                    "note": "This is a different quantity from the fee result's own response, which the Policy Scenario Comparison and the fee brief show: the Pennsylvania run's median over its finite cut of all four cost inputs, with its range.",
                    "own_run": True},
        "central_kind": "fitted_response",
        "central_plain": "The fee result rests on how strongly building responds to a lower cost, which the model sets from the spread of project returns fitted on California data. Its central response is below every long-run published estimate, which is why the fee scenario is labelled as failing its check against published studies. The model also gives builders the whole fee cut; published studies find that part of a fee falls on land prices, which would make the result smaller. The two gaps pull in opposite directions.",
        "studies": [
            ("k01_output_response", "aaa_2019_boom2", "Instrumental-variable panel of 254 metro areas", "Metro areas with different price shocks", "A price response, carried to a cost cut on the reasoning that a 1% lower cost raises a project's return as much as a 1% higher price.", "B"),
            ("k01_output_response", "aaa_2019_boom2_lr", "As above, long run", "As above", "As above.", "B"),
            ("k01_output_response", "topel_rosen_1988_lr", "National supply model with adjustment costs", "None across places: national time series", "A national long-run figure; Pennsylvania's tighter land use would sit lower.", "B"),
            ("k01_output_response", "paciorek_2013", "Dynamic model of housing investment across metro areas", "Metro areas with stricter and looser regulation", "Each step up in regulation lowers it; Pennsylvania's suburbs are moderately regulated.", "B"),
            ("k07_fees", "skidmore_peddle_1998", "Fixed-effects panel of municipalities", "Municipalities without the fee in the same years", "A change in permits from fees in one Illinois county; a different quantity from the model's.", "B"),
            ("k07_fees", "mathur_waddell_blanco_2004", "Home prices compared across cities with different fees", "Cities with lower fees", "Shows builders and buyers treat a fee as a full cost or more.", "B"),
            ("k07_fees", "burge_2014_wsif", "Panel of Florida counties", "Counties without the fee change", "The share of a fee that falls on land; a fee cut may raise land prices by a similar share.", "B"),
            ("k07_fees", "ihlanfeldt_shaughnessy_2004_land", "Monthly time series in one county", "None across places", "As above; an upper end of the land share.", "B"),
        ],
        "own": [],
        "grade": "B",
        "grade_why": "Published responses come from causal designs, but they measure price rather than cost, and the land share rests on few studies.",
    },
    {
        "id": "transit", "name": "More homes allowed near transit", "bills": [],
        "params": [(SCENARIOS, "tod_five_year_share_of_stock")],
        "central_kind": "measured_effect_other_reform",
        "central_plain": "The central value, the homes added in five years as a share of the station area's housing stock, comes from measured effects of general upzonings (New York, Zurich, Auckland). The one direct US study of a transit-area upzoning, in Chicago, found no effect, and a study of Los Angeles's transit-area density bonus found none either. The transit scenario has no past reform to test against.",
        "studies": [
            ("k10_tod_upzoning", "freemark2020_chicago", "Difference in differences on permits near stations", "Areas away from the stations", "The one direct US study of a transit-area upzoning.", "B"),
            ("k10_tod_upzoning", "kestelman2025_la_toc", "Border comparison around the half-mile eligibility line", "Parcels just outside the line", "A density bonus near transit rather than an upzoning.", "B"),
            ("k10_tod_upzoning", "liao2023_nyc", "Parcel-level border comparison and event study", "Parcels just outside the upzoned areas", "General upzonings in New York City, not tied to transit; a much stronger market than most Pennsylvania station areas.", "B"),
            ("k10_tod_upzoning", "peng2023_nyc", "Spatial comparison in rings around rezoned blocks", "Blocks just outside the rezoned areas", "As above.", "B"),
            ("k10_tod_upzoning", "buchler_lutz2024_zurich", "Staggered difference in differences on zoning plan changes", "Areas rezoned at other times", "A Swiss canton with high demand.", "B"),
            ("k10_tod_upzoning", "gmp2023_auckland", "Difference in differences with bounds on the comparison trend", "Areas not upzoned", "A citywide upzoning in a fast-growing city.", "B"),
        ],
        "own": [],
        "grade": "B",
        "grade_why": "Causal designs with comparison groups, but the two transit-area studies find nothing and the positive effects come from other kinds of upzoning.",
    },
    {
        "id": "approval_clock", "name": "Approval deadline for ADU permits (deemed approval)", "bills": ["SB 1346 (its 14-day clause)"],
        "params": [(CLOCKS, "ac_time_cut_deemed"), (CLOCKS, "ac_certainty_deemed"), (CLOCKS, "ac_permit_months_now")],
        "central_kind": "judgment",
        "central_plain": "How much waiting time a deemed-approval deadline removes, and how much builder risk it lifts, are the project's judgment. The current waiting time is taken from a published study of permit times. No study measures the homes added by a permit deadline.",
        "studies": [
            ("k01_output_response", "mayer_somerville_2000_rsue_delay", "Panel of 44 metro areas", "Metro areas with shorter delays", "A change in permits from longer regulatory delays in general, not from a deadline on one permit type.", "B"),
        ],
        "own": [],
        "grade": "D",
        "grade_why": "No measured effect of a deadline; the related study measures delay in general.",
    },
]

KIND_WORDS = {
    "raw_rate": "A raw rate counted after a reform, not a measured effect",
    "raw_rate_mostly_effect": "A rate counted after a reform; close to the effect because little was built before",
    "measured_share_derived_homes": "A measured share of spaces skipped; the homes are derived, not measured",
    "fitted_response": "A fitted response of building to cost, checked against published estimates",
    "measured_effect_other_reform": "A measured effect, but of other kinds of upzoning",
    "judgment": "Judgment",
}


def _read(rel: str):
    if rel.startswith(SEALED_PREFIXES):
        raise SystemExit(f"refusing to read a sealed path: {rel}")
    raw = (ROOT / rel).read_bytes()
    return raw, (yaml.safe_load(raw) if rel.endswith((".yaml", ".yml")) else json.loads(raw))


class Sources:
    def __init__(self) -> None:
        self.docs: dict[str, object] = {}
        self.sha: dict[str, str] = {}

    def get(self, rel: str):
        if rel not in self.docs:
            raw, doc = _read(rel)
            self.docs[rel], self.sha[rel] = doc, hashlib.sha256(raw).hexdigest()
        return self.docs[rel]


def fmt_num(x: float | int | None, dp: int | None = None) -> str:
    if x is None:
        return "not reported"
    if dp is None:
        if float(x).is_integer() and abs(x) >= 1:
            return f"{int(x):,}"
        dp = 2 if abs(x) < 10 else 1
    return f"{x:,.{dp}f}"


def study_row(src: Sources, k: str, sid: str, design: str, comp: str, transfer: str, grade: str) -> dict:
    rel = f"validation/evidence/{k}.json"
    doc = src.get(rel)
    hit = [s for s in doc["studies"] if s["id"] == sid]
    if len(hit) != 1:
        raise SystemExit(f"{rel}: study {sid} not found once")
    s = hit[0]
    lo, hi, se = s.get("ci_low"), s.get("ci_high"), s.get("se")
    if lo is not None and hi is not None:
        rng = f"{fmt_num(lo)} to {fmt_num(hi)}"
        rng_kind = "reported interval"
    elif se is not None and s.get("estimate") is not None:
        rng = f"{fmt_num(s['estimate'] - 1.96 * se)} to {fmt_num(s['estimate'] + 1.96 * se)}"
        rng_kind = "the estimate plus or minus 1.96 standard errors"
    else:
        rng, rng_kind = "not reported", None
    est = s.get("estimate")
    effect = "no effect found" if (est == 0 and "null" in str(s.get("units", ""))) else f"{fmt_num(est)} {clean_units(s.get('units'))}"
    return {
        "source_file": rel, "study_id": sid,
        "study": f"{s['authors']} ({s['year']})", "title": s.get("title"), "link": s.get("url"),
        "place": s.get("place"), "years": s.get("data_years"),
        "design": design, "comparison_group": comp,
        "estimate": est, "units": s.get("units"), "measured_effect": effect,
        "range": rng, "range_kind": rng_kind,
        "transfer": transfer, "grade": grade,
    }


def clean_units(u: str | None) -> str:
    u = (u or "").strip()
    u = re.sub(r"^null.*$", "", u)
    return u


def param_row(src: Sources, rel: str, pid: str) -> dict:
    doc = src.get(rel)
    hit = [p for p in doc["parameters"] if p["id"] == pid]
    if len(hit) != 1:
        raise SystemExit(f"{rel}: parameter {pid} not found once")
    p = hit[0]
    d = p.get("distribution") or {}
    lo, hi = d.get("min"), d.get("max")
    return {"file": rel, "id": pid, "label": p.get("label"), "central": p.get("value"), "low": lo, "high": hi,
            "units": p.get("units"), "evidence_kind": p.get("evidence")}


def build_effects(src: Sources) -> dict:
    card = src.get(CARD)
    retro = {r["case"]: r for r in card["retrocasts"]}
    levers = []
    for L in LEVERS:
        studies = [study_row(src, *t) for t in L["studies"]]
        own = []
        for o in L["own"]:
            ee = retro[o["case"]]["effect_estimation"]
            ee_text = ee if isinstance(ee, str) else json.dumps(ee)
            for frag in o["must_contain"]:
                if frag.replace(",", "") not in ee_text.replace(",", "").replace("−", "-"):
                    raise SystemExit(f"{o['case']}: {frag} not in the card's effect estimate")
            idx = card["retrocasts"].index(retro[o["case"]])
            own.append({"case": o["case"], "text": o["text"], "source": f"{CARD}#/retrocasts/{idx}/effect_estimation"})
        row = {
            "id": L["id"], "name": L["name"], "bills": L["bills"],
            "model_parameters": [param_row(src, rel, pid) for rel, pid in L["params"]],
            "central_kind": L["central_kind"], "central_kind_plain": KIND_WORDS[L["central_kind"]],
            "central_is_raw_post_reform_rate": L["central_kind"] in ("raw_rate", "raw_rate_mostly_effect"),
            "central_plain": L["central_plain"],
            "studies": studies, "own_estimates": own,
            "grade": L["grade"], "grade_why": L["grade_why"],
        }
        if "derived" in L:
            kdoc = src.get(f"validation/evidence/{L['derived']['k']}.json")
            syn = [y for y in kdoc["syntheses"] if y["group"] == L["derived"]["group"]][0]
            gb, lit = syn["glassbox_range"], syn["result"]
            row["model_vs_published"] = {
                "model_label": L["derived"]["label"], "model_central": round(gb["central"], 2),
                "model_low": round(gb["min"], 2), "model_high": round(gb["max"], 2),
                "published_group": syn["group"], "published_n": lit["n"], "published_median": lit["median"],
                "published_low": lit["min"], "published_high": lit["max"],
                "source": f"validation/evidence/{L['derived']['k']}.json",
                **({"note": L["derived"]["note"]} if "note" in L["derived"] else {}),
            }
            if L["derived"].get("own_run"):
                # The run's own response beside the check's figure, so the page shows both numbers (D-552 follow-up).
                # Read from app/public/bundles/display_figures.json, whose fee_response_* entries the Rules Gate checks
                # against the Pennsylvania run; this module never opens the run files themselves.
                f = src.get(DISPLAY_FIGURES)["figures"]
                p50, p10, p90 = (f[f"fee_response_{q}"]["text"] for q in ("p50", "p10", "p90"))
                row["model_vs_published"]["note"] += f" In the Pennsylvania run that response is a median of {p50} ({p10} to {p90})."
                row["model_vs_published"]["run_source"] = DISPLAY_FIGURES
        levers.append(row)
    return {
        "about": "Measured effects behind each reform lever: every study's design, comparison group, measured effect and range, how it carries to a new place, and an evidence grade; beside it the model's current central value and what kind of figure that value is. Evidence shown beside the current figures; no model value or shipped figure was changed (pipeline/evidence_tables.py).",
        "decision": "D-532",
        "grades": GRADES,
        "levers": levers,
    }


# ------------------------------------------------------------------------------------------- 2. reform calibration
CASES = {
    "ca_adu_2017": ("California ADU laws, 2017", "ADU"),
    "mpls_2040_2019": ("Minneapolis three-unit and parking rules, 2019", "Missing middle"),
    "nh_adu_2017": ("New Hampshire ADU law, 2017 (two towns)", "ADU"),
    "portland_rip_2020": ("Portland Residential Infill Project, 2020", "Missing middle"),
    "houston_lot_size_2013": ("Houston minimum lot size, 2013", "Lot size"),
    "austin_home_2023": ("Austin HOME, 2023", "Missing middle"),
    "dc_zr16_adu_2016": ("Washington, DC ADU rules, 2016", "ADU"),
    "vt_act179_2020": ("Vermont ADU law, 2020", "ADU"),
    "ut_hb82_2021": ("Utah ADU law, 2021", "ADU"),
    "tucson_casitas_2022": ("Tucson casitas, 2022", "ADU"),
    "saint_paul_parking_2021": ("Saint Paul parking minimums removed, 2021", "Parking"),
    "fl_impact_fee_caps_2021": ("Florida impact fee caps, 2021", "Fees"),
    "raleigh_missing_middle_2021": ("Raleigh missing middle, 2021", "Missing middle"),
    "grand_rapids_housing_now_2018": ("Grand Rapids Housing NOW, 2018", "Missing middle"),
    "spokane_boca_2022": ("Spokane two to four unit homes, 2022", "Missing middle"),
}
ROLES = {
    "tuning": "Tuning case: its outcome was seen while the method was set, so it is not an independent test",
    "held_out": "Held out of all tuning and scored once against the frozen model",
    "blind": "Blind test: forecast fixed before the outcome was read, scored once",
    "tuning_scored_once": "Tuning case kept back and scored once as registered; not blind evidence",
}


def _ratio(actual, p50):
    return round(actual / p50, 3) if p50 else None


def build_calibration(src: Sources) -> dict:
    card = src.get(CARD)
    rows = []
    for i, r in enumerate(card["retrocasts"]):
        nr = r.get("no_reform_comparator") or {}
        nr_is = (nr.get("baseline_distribution") or {}).get("interval_score_80", nr.get("interval_score_80_baseline_distribution"))
        rows.append(dict(case=r["case"], role="tuning", years=f"{r['scored_years'][0]} to {r['scored_years'][-1]}",
                         quantity=r["quantity"], forecast=r["forecast_80pct"], actual=r["actual"],
                         inside_80=r["inside_80pct"], inside_50=None,
                         range_score=(r.get("proper_scores") or {}).get("interval_score_80"),
                         no_reform_range_score=nr_is if r["case"] not in ("ca_adu_2017", "nh_adu_2017") else None,
                         settings="override settings, not production",
                         source=f"{CARD}#/retrocasts/{i}"))
    ep = card["register_v2_episodes"]["episodes"]
    acc = {x["id"]: x for x in card["accuracy_record"]["rows"]}
    for k, e in ep.items():
        a = acc[k]
        rows.append(dict(case=k, role="held_out", years=f"{a['scored_first']} to {a['scored_last']}",
                         quantity="all homes permitted in the reform's area (most would have been built without it)",
                         forecast=e["forecast_80pct"], actual=e["actual"], inside_80=e["inside_80pct"], inside_50=None,
                         range_score=a["interval_score_80"], no_reform_range_score=a["naive_benchmark"]["interval_score_80"],
                         settings=e["settings"], source=f"{CARD}#/register_v2_episodes/episodes/{k}"))
    for i, c in enumerate(card["fresh_cases"]["cases"]):
        rows.append(dict(case=c["case"], role="blind", years=f"{c['scored_years'][0]} to {c['scored_years'][-1]}",
                         quantity="homes in two to four unit buildings permitted in the city",
                         forecast=c["forecast_80pct"], actual=c["actual"], inside_80=c["inside_80pct"], inside_50=c["inside_50pct"],
                         range_score=c["proper_scores"]["interval_score_80"],
                         no_reform_range_score=c["benchmark_interval_scores_80"]["no_reform_baseline_distribution"],
                         settings="frozen model", verdict=c["verdict"].split(" ")[0].capitalize(),
                         source=f"{CARD}#/fresh_cases/cases/{i}"))
    t = card["tuning_case_scored_once"]
    rows.append(dict(case=t["case"], role="tuning_scored_once", years="2023 to 2025",
                     quantity="homes in two to four unit buildings permitted in the city (three of five forecast years)",
                     forecast=t["forecast_80pct"], actual=t["actual"], inside_80=t["inside_80pct"], inside_50=t["inside_50pct"],
                     range_score=t["interval_score_80"], no_reform_range_score=t["no_reform_range_interval_score_80"],
                     settings="frozen model", verdict=t["verdict"].capitalize(), source=f"{CARD}#/tuning_case_scored_once"))
    for r in rows:
        name, fam = CASES[r["case"]]
        r["name"], r["family"], r["role_plain"] = name, fam, ROLES[r["role"]]
        r["ratio_actual_to_middle"] = _ratio(r["actual"], r["forecast"]["p50"])
        r["held_out"] = r["role"] in ("held_out", "blind")
        nr = r.get("no_reform_range_score")
        r["reform_range_beat_no_reform_range"] = (r["range_score"] < nr) if nr is not None else None

    def summary(sel: list[dict], label: str) -> dict:
        ratios = [x["ratio_actual_to_middle"] for x in sel]
        beat = [x["reform_range_beat_no_reform_range"] for x in sel if x["reform_range_beat_no_reform_range"] is not None]
        return {"label": label, "cases": len(sel), "median_ratio": round(statistics.median(ratios), 2),
                "inside_80": sum(1 for x in sel if x["inside_80"]),
                "within_factor_1_5": sum(1 for x in ratios if 1 / 1.5 <= x <= 1.5),
                "beat_no_reform_range": sum(beat), "compared_with_no_reform_range": len(beat)}

    groups = [summary(rows, "Every reform forecast on record"),
              summary([x for x in rows if x["held_out"]], "Held out or blind only (not used in tuning)"),
              summary([x for x in rows if not x["held_out"]], "Tuning cases only")]
    fams = []
    for fam in ["ADU", "Missing middle", "Parking", "Fees", "Lot size"]:
        sel = [x for x in rows if x["family"] == fam]
        if sel:
            fams.append(summary(sel, fam))
    lk = card["locked_test_set"]["adu_uptake"]
    m = re.search(r"observed ÷ estimated ([0-9.]+)", lk["result"])
    locked = {"name": "ADU permits held back from all tuning (the locked ADU set), scored once",
              "result_as_recorded": lk["result"], "rule_as_recorded": lk["rule"],
              "actual_over_estimate": float(m.group(1)) if m else None,
              "source": f"{CARD}#/locked_test_set/adu_uptake",
              "note": "Copied as recorded; never recomputed. It is a pooled ratio over many county-years, so it has no single forecast range."}
    # The ADU rows beside the ADU result's "likely high" label (Paul, 2026-12-10): same direction of ratio, different quantity
    adu = [x for x in rows if x["family"] == "ADU"]
    adu_g = next(g for g in fams if g["label"] == "ADU")
    permits = [x for x in adu if "ADU permits" in x["quantity"]]
    held_all = [x for x in adu if x["held_out"] and x["quantity"].startswith("all homes permitted")]
    if not (all(not x["held_out"] for x in permits) and len(permits) + len(held_all) == len(adu) and locked["actual_over_estimate"]):
        raise SystemExit("the ADU reading no longer matches the ADU rows; rewrite it")
    adu_reading = (
        f"How the ADU rows read beside the ADU result's \"likely high\" label: both are actual divided by the estimate, so "
        f"below one means the model ran high. The ADU rows' middle ratio, {adu_g['median_ratio']:.2f}, is above one, but none of them "
        f"tests ADU permits on evidence kept out of tuning: the {len(permits)} that count ADU permits "
        f"({', '.join(x['name'].split(' ADU')[0] for x in permits)}) are tuning cases, and the {len(held_all)} held out count all "
        f"homes permitted in the area, so they mostly test the no-reform baseline. The label rests on the held-back ADU test, the "
        f"only one that counts ADU permits on evidence kept out of all tuning: actual over estimate {locked['actual_over_estimate']:.2f}, "
        f"so the model ran high.")
    return {
        "adu_reading": adu_reading,
        "about": "Every reform forecast already scored and on record, pooled in one table: the forecast range, the actual count, the actual divided by the middle estimate, whether the actual fell inside the range, and whether the case was held out of tuning. Copied from the approved calibration card; nothing was scored, rescored or read anew (pipeline/evidence_tables.py).",
        "decision": "D-532",
        "ratio_rule": "actual divided by the forecast's middle estimate (above 1: the model ran low; below 1: it ran high); arithmetic on the two recorded figures",
        "range_rule": "the forecast range is where the outcome falls in four of every five of the model's simulated futures",
        "important": "Most of these cases score all homes permitted in the area, most of which would have been built without the reform, so a hit mostly tests the no-reform baseline. The column comparing the reform range with the model's own no-reform range shows whether the reform part added anything.",
        "rows": rows, "groups": groups, "families": fams, "locked_adu": locked,
    }


# ---------------------------------------------------------------------------------------- 3. baseline vs naive rule
def build_baseline(src: Sources) -> dict:
    b, r, h, e = src.get(BENCH), src.get(ROLLING), src.get(HUMMING), src.get(E188)
    rows = []

    def add(level, window, n, model, naive, metric, verdict, source, note=""):
        rows.append({"level": level, "window": window, "forecasts": n, "metric": metric,
                     "model": round(model, 3), "naive": round(naive, 3), "gain": round(naive - model, 3),
                     "verdict": verdict, "source": source, "note": note})

    def v(x):
        return {"beats": "model better", "ties": "tie", "loses": "naive rule better"}.get(x, x)

    for doc, rel, win in ((b, BENCH, "start years 2010 to 2014, 2016, 2018, 2019 (revised history)"),
                          (r, ROLLING, "start years 2016, 2018, 2019, ranges set only from earlier outcomes")):
        a = doc["all"]
        vm = a["vs_model"]["last3"]
        add("County", win, a["counties"], a["forecasters"]["model"]["mean_abs_log_error"], a["forecasters"]["last3"]["mean_abs_log_error"],
            "typical miss of the middle estimate (mean absolute log error)", v(vm["mean_abs_log_error"]["verdict"]), f"{rel}#/all")
        add("County", win, a["counties"], a["forecasters"]["model"]["interval_score_80"], a["forecasters"]["last3"]["interval_score_80"],
            "range score (lower is better)", v(vm["interval_score_80"]["verdict"]), f"{rel}#/all")
    sk = [c for c in h["criteria"] if c["name"] == "Skill"][0]["parts"][0]
    l3 = sk["every_benchmark"]["last3"]
    add("State", "start years 2016, 2018, 2019", sk["n_state_origins"], sk["model"], l3["mean_abs_log_error"],
        "typical miss of the state total (mean absolute log error)",
        "model better" if -l3["model_minus_benchmark"] > 1.96 * l3["se"] else "tie", f"{HUMMING}#/criteria/2/parts/0/every_benchmark/last3")
    st = b["statewide"]
    add("State", "start years 2010 to 2014, 2016, 2018, 2019 (revised history)", st["states"], st["median_abs_log_error"]["model"],
        st["median_abs_log_error"]["last3"], "middle miss of the state total (median absolute log error)", "model better", f"{BENCH}#/statewide",
        note="no standard error recorded for this comparison")
    for w, lab in (("y1_5", "years one to five"), ("y2_6", "years two to six")):
        hc = e["humming_criteria"][w]["freeze3"]
        sk3 = hc["3_skill"]["county"]
        add("County", f"start years 1995 to 2004, {lab}, scored once as a confirmation test", hc["2_sharpness"]["freeze3"]["rows"],
            sk3["mae"], sk3["mae_benchmark"], "typical miss of the middle estimate (mean absolute log error)",
            "model better" if sk3["met"] and sk3["benchmark_minus_model"] > 1.96 * sk3["se_state_cluster"] else "tie", f"{E188}#/humming_criteria/{w}/freeze3/3_skill/county")
        sh = hc["2_sharpness"]
        add("County", f"start years 1995 to 2004, {lab}, scored once as a confirmation test", sh["freeze3"]["rows"],
            sh["freeze3"]["wis"], sh["last3"]["wis"], "range score, weighted (lower is better)",
            "naive rule better" if sh["last3"]["wis"] < sh["freeze3"]["wis"] else "model better", f"{E188}#/humming_criteria/{w}/freeze3/2_sharpness")
    ext = src.get(EXTERNAL)
    pa = [x for x in ext["rows"] if x["id"] == "PA-baseline"][0]
    gap = pa["comparisons"][0]["gap_explanation"]
    m = re.search(r"recent ([0-9,]+) permits a year, with its median about (\d+)% above", gap)
    headline = {
        "state": "Pennsylvania", "p50": pa["glassbox"]["p50"], "run_id": pa["glassbox"]["run_id"],
        "recent_per_year": int(m.group(1).replace(",", "")) if m else None, "above_recent_pct": int(m.group(2)) if m else None,
        "plain": "Pennsylvania's no-reform middle estimate sits about 10% above five times its recent yearly permits. Each county's middle is set on its own recent level; the state figure is the middle of the summed county futures, and because each county's futures lean upward, the middle of the sum sits above the sum of the recent levels.",
        "source": f"{EXTERNAL}#/rows/0/comparisons/0/gap_explanation",
    }
    return {
        "about": "The no-reform baseline against the naive rule (the last three years' average times five), copied from back-test results already on file; no back-test was rerun (pipeline/evidence_tables.py).",
        "decision": "D-532",
        "naive_rule": "the county's (or state's) average yearly permits over the last three years before the start year, times five",
        "rows": rows, "headline_check": headline,
        "reading": "At the county level the model ties the naive rule: its typical miss is smaller by about 0.002, far below the 0.02 a judge would call a real gain, and on the older confirmation start years the naive rule's ranges scored slightly better. At the state level the model's middle estimate beats the naive rule clearly on the later start years. The no-reform baseline is mostly the recent level carried forward.",
    }


# ------------------------------------------------------------------------------------------ 4. outside estimates
LOT_RE = re.compile(r"([0-9,]+) across \d+ counties")


def build_outside(src: Sources) -> dict:
    ext = src.get(EXTERNAL)
    head = []
    for i, r in enumerate(ext["rows"]):
        g = r["glassbox"]
        scen = SCENARIO_LABELS.get(r.get("headline"))
        if not r["comparisons"]:
            head.append({
                "headline": f"{'Pennsylvania' if r['state'] == '42' else 'New Hampshire'}: {g['label']}", "scenario_label": scen,
                "glassbox_p10": g["p10"], "glassbox_p50": g["p50"], "glassbox_p90": g["p90"], "run_id": g["run_id"],
                "published_by": None, "published_date": None, "published_link": None,
                "published": "No comparable published projection was found", "comparable_five_year": None, "ratio": None,
                "gap_kind": "none found",
                "gap_explained": r.get("gap_explanation", "") + " Searched: " + "; ".join(r.get("searched") or []) + ".",
                "source": f"{EXTERNAL}#/rows/{i}",
            })
        for j, c in enumerate(r["comparisons"]):
            srcmeta = ext["sources"].get(c.get("source")) or {}
            head.append({
                "headline": f"{'Pennsylvania' if r['state'] == '42' else 'New Hampshire'}: {g['label']}", "scenario_label": scen,
                "glassbox_p10": g["p10"], "glassbox_p50": g["p50"], "glassbox_p90": g["p90"], "run_id": g["run_id"],
                "published_by": srcmeta.get("publisher"), "published_date": srcmeta.get("date"), "published_link": srcmeta.get("url"),
                "published": c.get("published_figure"), "comparable_five_year": c.get("comparable_five_year"),
                "ratio": c.get("ratio_glassbox_p50_to_published"), "gap_kind": c.get("gap_kind"),
                "gap_explained": c.get("gap_explanation"), "source": f"{EXTERNAL}#/rows/{i}/comparisons/{j}",
            })
        if r.get("like_for_like"):  # the detached-only line kept beside an extract-led bill headline, never the headline
            x = r["like_for_like"]
            head.append({
                "headline": f"Pennsylvania: {x['label']}, not the headline", "scenario_label": scen,
                "glassbox_p10": x["p10"], "glassbox_p50": x["p50"], "glassbox_p90": x["p90"], "run_id": x["run_id"],
                "published_by": None, "published_date": None, "published_link": None,
                "published": "Like-for-like line for studies that count detached ADUs only", "comparable_five_year": None, "ratio": None,
                "gap_kind": "like for like",
                "gap_explained": f"Rebuild this line with: {x['command']}",
                "source": f"{EXTERNAL}#/rows/{i}/like_for_like",
            })
    # The reform figures with no published projection: the model's implied rate per eligible lot beside places that
    # made the same reform (copied rates from the evidence tables).
    ans = src.get(PA_ANSWERS)
    rates = []
    lit = {
        "adu": [("k04_adu_transfer", "marantz_elmendorf_kim_furman_adu_rate"), ("k04_adu_transfer", "portland_rip_year1_adu"), ("k04_adu_transfer", "seattle_opcd_adu_2024_nr")],
        "missing_middle": [("k06_missing_middle", "portland_rip_year1_mh"), ("k06_missing_middle", "portland_bps_middle_housing_2025_zone_avg")],
    }
    for c in ans["choices"]:
        if c["mechanism"] not in lit or c["id"] == "fees_documented":
            continue
        lots_step = [s for s in c["math"]["steps"] if s["label"].startswith("Eligible single-family lots")]
        m = LOT_RE.search(lots_step[0]["value"]) if lots_step else None
        if not m:
            continue
        lots = int(m.group(1).replace(",", ""))
        ty = c["conditions"]["typical"]["five_year"]
        last = c["by_year"][-1]["p50"]
        per = round(last / lots * 1000, 2)
        outs = []
        for k, sid in lit[c["mechanism"]]:
            s = study_row(src, k, sid, "", "", "", "")
            outs.append({"study": s["study"], "place": s["place"], "years": s["years"], "rate": s["estimate"], "units": s["units"], "source": s["source_file"] + "#" + sid})
        rates.append({
            "choice": c["id"], "label": c["label"], "run": c["run"], "five_year_p50": ty["p50"], "final_year_p50": last,
            "eligible_lots": lots, "model_rate_final_year": per,
            "rate_units": "homes per 1,000 eligible single-family lots a year, in the fifth forecast year (the ramp is over by then)",
            "outside": outs,
            "gap_explained": GAP_RATE[c["mechanism"]],
            "source": f"{PA_ANSWERS} choices[{c['id']}] by_year and the eligible-lots math step",
        })
    return {
        "about": "Each headline beside outside published estimates, with the gap explained (pipeline/evidence_tables.py). The first table is the outside-estimates panel (validation/external_benchmarks.json, built by pipeline/external_benchmarks.py, retrieved on the date it states). No published projection of any of these reforms' effect in Pennsylvania or New Hampshire exists, so the second table puts the model's implied yearly rate per eligible lot beside the measured rates of places that made the same reform.",
        "decision": "D-532",
        "panel_retrieved": ext.get("retrieved"),
        "headlines": head, "reform_rates": rates,
    }


# Paul's scenario labels, shown first wherever a scenario figure appears (LANE-RULES).
SCENARIO_LABELS = {
    "missing_middle_benchmark": "Scenario only. Tests show the model runs high for this kind of reform. Treat the figure as an upper end; the real effect is likely lower.",
    "fee_benchmark": "Scenario only: fails its check against published studies.",
    "fee_companion_documented_fees": "Scenario only: fails its check against published studies.",
    "parking_benchmark": "Scenario only: no past reform to test against.",
    "tod_benchmark": "Scenario only: no past reform to test against; the one direct US study found no effect.",
    "adu_benchmark": "Likely high: on ADU permits held back from all tuning, actual permits came in at about 0.69 times the estimate.",
}

GAP_RATE = {
    "adu": "The model's Pennsylvania rate is a fraction of the rates counted after reforms in California, Portland and Seattle. Pennsylvania's home values and rents are lower, so fewer backyard homes pay for themselves; the model also scales uptake outside California by a judgment factor. The locked ADU check found the model's estimates still ran about 45% high, so the true Pennsylvania rate is likely lower than shown here.",
    "missing_middle": "The model's Pennsylvania rate is well below Portland's rate after its reform, because fewer two to four unit projects pay off at Pennsylvania's rents and costs. Tests on Raleigh, Grand Rapids, Portland and Austin ran high, so the label says to treat the figure as an upper end.",
}


# ------------------------------------------------------------------------------------------------------- output
BANNED = [re.compile(p, re.I) for p in (r"\bAI[- ]powered\b", r"\balgorithm\w*", r"\bengine\w*", r"\bblack[- ]box\w*", r"\bproprietary\b",
                                          r"predict\w*", r"\bguarantee\w*", r"\bmagic\w*", r"\bsmart\w*", r"\bcompetitor\w*", r"\boutreach\w*")]
CODE = re.compile(r"\b[DE]-\d{2,4}[a-z]?\b")


def text_problems(doc, where: str = "") -> list[str]:
    probs: list[str] = []
    if isinstance(doc, dict):
        for k, v in doc.items():
            if k in ("source", "source_file", "link", "published_link", "decision", "study_id", "file", "id", "case", "title", "published", "gap_explained", "result_as_recorded", "rule_as_recorded"):
                continue
            probs += text_problems(v, f"{where}/{k}")
    elif isinstance(doc, list):
        for i, v in enumerate(doc):
            probs += text_problems(v, f"{where}/{i}")
    elif isinstance(doc, str):
        if re.search(r"[–—]", doc):
            probs.append(f"{where}: dash in {doc!r}")
        if CODE.search(doc):
            probs.append(f"{where}: code in {doc!r}")
        if any(rx.search(doc) for rx in BANNED):
            probs.append(f"{where}: banned word in {doc!r}")
    return probs


def no_dash(s: str) -> str:
    s = re.sub(r"(\d)\s*[–—]\s*(\d)", r"\1 to \2", s)
    s = re.sub(r"([A-Za-z])[–—](?=[A-Za-z])", r"\1-", s)
    return re.sub(r"\s*[–—]\s*", ", ", s)


def plain_codes(s: str) -> str:
    """Record codes out of copied text shown on screen (the panel's gap notes cite limits and experiments by code)."""
    s = re.sub(r"\s*\((?:[^()]*\b[DE]-\d{2,4}[a-z]?\b[^()]*)\)", "", s)
    s = re.sub(r"\bsince [DE]-\d{2,4}[a-z]? ", "since an earlier change ", s)
    s = CODE.sub("an earlier record", s)
    return s


def sanitize_copied(doc):
    if isinstance(doc, dict):
        return {k: (sanitize_copied(v) if k not in ("source", "source_file", "link", "published_link", "decision") else v) for k, v in doc.items()}
    if isinstance(doc, list):
        return [sanitize_copied(v) for v in doc]
    if isinstance(doc, str):
        return plain_codes(no_dash(doc))
    return doc


def build_all() -> tuple[dict[str, str], Sources]:
    src = Sources()
    eff = build_effects(src)
    cal = build_calibration(src)
    base = build_baseline(src)
    out = sanitize_copied(build_outside(src))
    eff = sanitize_copied(eff)
    cal = sanitize_copied(cal)
    probs = []
    for name, d in (("effects", eff), ("calibration", cal), ("baseline", base), ("outside", out)):
        probs += [f"{name}{p}" for p in text_problems(d)]
    if probs:
        raise SystemExit("copy problems:\n" + "\n".join(probs[:40]))
    files = {
        "validation/effects/measured_effects.json": eff,
        "validation/effects/reform_calibration.json": cal,
        "validation/effects/baseline_vs_naive.json": base,
        "validation/effects/outside_estimates.json": out,
    }
    bundle = {"schema_version": "0.1", "decision": "D-532",
              "about": "Evidence behind the reform figures (pipeline/evidence_tables.py): measured effects by lever, the pooled reform calibration, the baseline against the naive rule, and the headlines beside outside estimates. Shown beside the current figures; it changes none of them.",
              "sources": {rel: src.sha[rel] for rel in sorted(src.sha)},
              "effects": eff, "calibration": cal, "baseline": base, "outside": out}
    texts = {rel: json.dumps(d, indent=1, ensure_ascii=False) + "\n" for rel, d in files.items()}
    texts["app/public/bundles/evidence.json"] = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")) + "\n"
    texts["docs/EVIDENCE-EFFECTS.md"] = render_doc(DOC.read_text() if DOC.is_file() else "", eff, cal, base, out)
    return texts, src


# ------------------------------------------------------------------------------------------------- the document
def _md(s) -> str:
    return " ".join(str(s if s is not None else "").split()).replace("|", "\\|")


def range_text(f: dict) -> str:
    return f"{f['p10']:,} to {f['p90']:,} ({f['p50']:,})"


def render_tables(eff: dict, cal: dict, base: dict, out: dict) -> str:
    L: list[str] = []
    L.append("### 1. Measured effects, by lever\n")
    L.append("Grades: " + " ".join(f"**{k}**: {v}" for k, v in eff["grades"].items()) + "\n")
    for lv in eff["levers"]:
        L.append(f"#### {lv['name']}\n")
        if lv["bills"]:
            L.append(f"Bills that use it: {', '.join(lv['bills'])}.\n")
        params = "; ".join(f"`{p['id']}` {p['central']} (range {p['low']} to {p['high']}, {p['evidence_kind']})" for p in lv["model_parameters"])
        L.append(f"**Model's current central value** ({lv['central_kind_plain']}): {params}. {lv['central_plain']}\n")
        if "model_vs_published" in lv:
            mv = lv["model_vs_published"]
            L.append(f"**Model against published estimates.** {mv['model_label']}: {mv['model_central']} ({mv['model_low']} to {mv['model_high']}); published long-run estimates ({mv['published_n']} studies): middle {mv['published_median']}, {mv['published_low']} to {mv['published_high']}.{' ' + mv['note'] if mv.get('note') else ''}\n")
        L.append("| Study | Place, years | Design | Comparison group | Measured effect | Range | How it carries to a new place | Grade |")
        L.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for s in lv["studies"]:
            L.append(f"| [{_md(s['study'])}]({s['link']}) | {_md(s['place'])}; {_md(s['years'])} | {_md(s['design'])} | {_md(s['comparison_group'])} | {_md(s['measured_effect'])} | {_md(s['range'])} | {_md(s['transfer'])} | {s['grade']} |")
        L.append("")
        for o in lv["own_estimates"]:
            L.append(f"- This project's own estimate: {o['text']} ({o['source']})")
        L.append(f"\n**Evidence grade for the lever: {lv['grade']}.** {lv['grade_why']}\n")
    L.append("### 2. Pooled reform calibration (results already scored)\n")
    L.append(f"{cal['important']} Ratio: {cal['ratio_rule']}.\n")
    L.append("| Case | Kind | Held out | Years | Forecast range (middle) | Actual | Actual over middle | Inside the range | Reform range beat the no-reform range |")
    L.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in cal["rows"]:
        beat = {True: "yes", False: "no", None: "not recorded"}[r["reform_range_beat_no_reform_range"]]
        L.append(f"| {_md(r['name'])} | {r['family']} | {'yes' if r['held_out'] else 'no'} ({_md(r['role_plain'])}) | {r['years']} | {range_text(r['forecast'])} | {r['actual']:,} | {r['ratio_actual_to_middle']:.2f} | {'yes' if r['inside_80'] else 'no'} | {beat} |")
    L.append("")
    L.append("| Group | Cases | Middle ratio | Inside the range | Within a factor of 1.5 | Reform range beat the no-reform range |")
    L.append("| --- | --- | --- | --- | --- | --- |")
    for g in cal["groups"] + cal["families"]:
        L.append(f"| {g['label']} | {g['cases']} | {g['median_ratio']:.2f} | {g['inside_80']} of {g['cases']} | {g['within_factor_1_5']} of {g['cases']} | {g['beat_no_reform_range']} of {g['compared_with_no_reform_range']} |")
    lk = cal["locked_adu"]
    L.append(f"\n**{lk['name']}**, as recorded: {lk['result_as_recorded']}. {lk['note']}\n")
    L.append(f"{cal['adu_reading']}\n")
    L.append("### 3. The no-reform baseline against the naive rule\n")
    L.append(f"Naive rule: {base['naive_rule']}.\n")
    L.append("| Level | Start years | Forecasts | Measure | Model | Naive rule | Naive minus model | Reading |")
    L.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for r in base["rows"]:
        L.append(f"| {r['level']} | {_md(r['window'])} | {r['forecasts']:,} | {_md(r['metric'])} | {r['model']:.3f} | {r['naive']:.3f} | {r['gain']:+.3f} | {r['verdict']} |")
    hc = base["headline_check"]
    L.append(f"\n{base['reading']} {hc['plain']}\n")
    L.append("### 4. Headlines beside outside estimates\n")
    L.append(f"Panel retrieved {out['panel_retrieved']}.\n")
    L.append("| Headline | Model middle (range), run | Published | Comparable over five years | Ratio | Gap explained |")
    L.append("| --- | --- | --- | --- | --- | --- |")
    for h in out["headlines"]:
        comp = f"{h['comparable_five_year']:,}" if isinstance(h["comparable_five_year"], (int, float)) else "not convertible"
        ratio = f"{h['ratio']:.2f}" if isinstance(h["ratio"], (int, float)) else "none"
        lab = f" ({_md(h['scenario_label'])})" if h.get("scenario_label") else ""
        L.append(f"| {_md(h['headline'])}{lab} | {h['glassbox_p50']:,} ({h['glassbox_p10']:,} to {h['glassbox_p90']:,}), `{h['run_id']}` | {_md(h['published_by'] or 'No comparable published projection')}: {_md(h['published'])} | {comp} | {ratio} | {_md(h['gap_explained'])} |")
    L.append("\n| Reform figure | Model rate in year five | Outside measured rates | Gap explained |")
    L.append("| --- | --- | --- | --- |")
    for r in out["reform_rates"]:
        o = "; ".join(f"{_md(x['place'])} ({_md(x['study'])}): {x['rate']}" for x in r["outside"])
        L.append(f"| {_md(r['label'])} | {r['model_rate_final_year']} per 1,000 eligible lots a year | {o} | {_md(r['gap_explained'])} |")
    return "\n".join(L) + "\n"


BEGIN, END = "<!-- BEGIN TABLES (pipeline/evidence_tables.py) -->", "<!-- END TABLES -->"


def render_doc(current: str, eff, cal, base, out) -> str:
    tables = render_tables(eff, cal, base, out)
    if BEGIN in current and END in current:
        pre, rest = current.split(BEGIN, 1)
        post = rest.split(END, 1)[1]
        return pre + BEGIN + "\n" + tables + END + post
    return f"# Evidence behind the reform figures\n\n{BEGIN}\n{tables}{END}\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    texts, _ = build_all()
    bad = []
    for rel, t in texts.items():
        p = ROOT / rel
        if a.check:
            if not p.is_file() or p.read_text() != t:
                bad.append(rel)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(t)
    if bad:
        print("out of date (run uv run --frozen python -m pipeline.evidence_tables):\n  " + "\n  ".join(bad))
        return 1
    print("evidence tables " + ("current" if a.check else "written") + f": {len(texts)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
