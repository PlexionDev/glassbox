"""Fiscal effects of new homes, by level of government (W8a, N7; D-354): validation/fiscal/fiscal_<fips>.json.

What:   For each published run of a state (the current-law baseline, the benchmark scenarios and, for Pennsylvania, the
        HB 2186, SB 1346 and HB 2185 bill runs), the public revenue and service costs that the new homes bring, shown
        separately for the state, the county, the municipalities and the school districts, statewide and by county, as
        P10, P50 and P90 over seeded draws. Homes stay the headline; this is supporting insight.
Homes:  the published runs store quantiles of their 5,000 simulation draws, not the draws. This calculation draws the
        homes from those stored quantiles (straight lines between them, the outer segments extended, never below zero),
        so the homes' range is carried into the fiscal range. The homes draws are taken as independent of the fiscal
        inputs, which come from different data. Where a run's true draws are supplied in the same shape, they can be
        used instead (homes_from_draws()).
Amounts: two kinds, never added together:
          one-time over the five years, from building the homes: state sales and use tax on construction materials,
            state income tax on construction workers' wages, local sales tax where it applies, and permit, connection
            and impact fees;
          per year once the five years' homes are all lived in ("annual at build-out"): property tax (county,
            municipality, school district), realty transfer tax on resales (state and local), and the costs of the
            added residents and pupils (services per resident by level; school spending per pupil, split between the
            state and the school district by their shares of school revenue).
        Every formula is written out in plain words in the output ("formulas"), and every input is listed with its
        label (measured, estimated or assumed), its source and its range ("parameters").
Conservative by design: construction wages are direct construction labour only (construction workers' wages of the
        general contractors and, at the high end, of their trade subcontractors); no multiplier, no spending by those
        workers or by the new residents, no income or sales tax residents pay; permit valuation runs below full cost.
No double counting: fees are counted once, at the level the run itself uses (the run's fee per home by county). In
        the fee benchmark, the homes the cut adds pay the benchmark's fee after the cut, and the fees the cut gives
        up on the homes current law would bring anyway are a separate line; fees are never also counted as a cost.
        Each tax is assigned to exactly one level of government (tests/python/test_fiscal.py).
Deterministic: fixed seeds; the same inputs give byte-identical output.
State:  no state is named in the method. A state's inputs come from validation/fiscal/inputs_<fips>.json
        (pipeline/fiscal_inputs.py); any input it lacks is "not available" and the lines that need it are left out
        and listed, never filled in.
Run:    uv run --frozen python -m pipeline.fiscal --state 42 [--draws 2000]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from pathlib import Path

import yaml

from pipeline.fiscal_states import USPS as USPS_ALL
from pipeline.fiscal_states import check_not_sealed
from pipeline.run_ids import canonical  # one run ID per figure: the app's run, whose committed copy the homes are read from

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "validation" / "fiscal"
EXTRACTS = "docs/generated/runs"
DRAWS = 2000
SEED = 20261108
MIN_UNITS = 10  # a county-year's valuation per home is used only when it has at least this many permitted homes
LEVELS = ("state", "county", "municipality", "school_district")
QS = {"p05": 0.05, "p10": 0.10, "p50": 0.50, "p90": 0.90, "p95": 0.95}

# Home types: building size for value and cost, the PUMS group for residents and pupils, the Economic Census industry
# for the materials and wage shares, and whether the run's fee per home applies.
TYPES = {
    "sf": {"label": "single-family home", "cost": "bps_sf", "pums": "sf", "econ": "sf", "fee": True},
    "mm": {"label": "home in a building of 2 to 4 homes", "cost": "bps_mm", "pums": "mm", "econ": "mf", "fee": True},
    "mf": {"label": "home in a building of 5 or more homes", "cost": "bps_mf", "pums": "mf", "econ": "mf", "fee": True},
    "adu_detached": {"label": "detached ADU", "cost": "adu", "pums": "adu_proxy", "econ": "sf", "fee": False},
    "adu_attached": {"label": "attached addition ADU", "cost": "adu", "pums": "adu_proxy", "econ": "sf", "fee": False},
    "adu_garage": {"label": "garage conversion ADU", "cost": "adu", "pums": "adu_proxy", "econ": "remodel", "fee": False},
    "adu_interior": {"label": "interior conversion or junior ADU", "cost": "adu", "pums": "adu_proxy", "econ": "remodel", "fee": False},
}
ADU_RATIO = {"adu_attached": "adu_types_cost_ratio_attached", "adu_garage": "adu_types_cost_ratio_garage", "adu_interior": "adu_types_cost_ratio_interior"}
ADU_PARTS = {"detached": "adu_detached", "attached_addition": "adu_attached", "garage_conversion": "adu_garage",
             "interior_conversion_or_junior_adu": "adu_interior"}

CAUTIONS = [
    "Supporting insight: homes are the headline result; these amounts describe what the added homes would mean for public budgets under the stated inputs.",
    "Revenue and costs are shown separately for each level of government. A sum across levels is not a budget result: each level has its own budget.",
    "State: state revenue only. State costs are not counted (the school appropriation is fixed; highways and other services are paid by fuel taxes, registrations and residents' income and sales taxes, which are also left out), so no state net is shown.",
    "Default reading: residents and pupils of reform-added homes counted at an assumed share new to the county (net-new), average cost, aid not counted where the state treats it as fixed, full district cost per pupil. Current-law homes are counted gross. The gross reading (every resident new) is stored beside the default for every local level as the bound on costs.",
    "Aid: a new pupil brings no state aid in the default reading, so school districts bear the full cost per pupil (direction: school revenue lower than if aid grew with enrollment; the average-aid sensitivity shows that reading). County and municipal aid and the spending it pays for are both left out, so their nets do not depend on it.",
    "Average cost: county, municipal and school costs are average spending per resident or pupil. Where services and schools have room this overstates the added cost (direction: costs too high); the marginal-cost sensitivity, which keeps courts, corrections and human services, shows a lower reading.",
    "Residential share: county and municipal spending and other revenue are apportioned to homes by residents over residents plus jobs (private jobs only, so the share leans high: both sides lean high). School costs and revenue are not apportioned (share 1).",
    "Ranges: every P10 to P90 range of a dollar amount is a range under the stated assumptions. It spreads the measured, estimated and assumed inputs as labelled; it is not a tested interval, and no dollar amount has been checked against an observed change after a past reform.",
    "Sign of local nets: the default reading draws the share of residents new to the county over its assumed range; the gross reading sets it to one. A local net that is positive in the default reading can be negative in the gross reading, so its sign can turn on that assumed share. Nets at single shares inside the range are not stored, so the share at which a net crosses zero is not reported.",
    "Multi-home buildings and ADUs are valued at construction value (permit valuation, which runs below full cost): property and transfer tax lean low for them; the market-value sensitivity shows the higher reading. This default is the opposite of the supply model's own condition for building, under which homes are counted only where market value covers cost plus a required return, so it reads their value low by construction; the market-value reading is the one consistent with that condition. The school-district net can change sign between the two readings.",
    "Missing-middle scenarios: the home counts for missing-middle bills and benchmarks likely run high (the blind tests and the Portland past-reform check of this kind of reform ran high). Every amount takes the homes as given, so that lean passes straight into the dollars, and homes torn down to make way for new buildings are not netted out.",
    "Items that lean toward a higher local net (in the policy's favour): capital costs of new schools, roads and water or sewer capacity are not counted, and borrowing is taken out of the spending base, so capital paid for with debt is outside the costs; state costs are not counted, so the state line leans high; one-time sales and income tax from construction is counted as wholly new, with no allowance for construction work it displaces; and one share new to the county is applied at the municipal and school levels too, although a move between two municipalities or school districts inside a county is new to the one it moves into, so municipal and school costs lean low in the default reading. Items that lean toward a lower net: average cost, no aid for a new pupil, construction value and the revenue left out. These items are not sized against each other, so no overall direction can be stated.",
    "Persons and pupils per home are for occupied homes; the occupancy sensitivity applies the vacancy share. Transfer tax uses the owner turnover rate; the renter-turnover sensitivity is an upper bound.",
    "The closure figures are a consistency check of the average existing home, not validation: they cannot detect errors in aid, attribution or average versus marginal cost.",
    "Census of Governments figures: the U.S. Census Bureau is the source of the original data only; it has not sanctioned, conducted or reviewed this analysis.",
    "The Census Bureau has not reviewed the individual unit data as separate time series, so caution must be exercised in their use and interpretation.",
    "These data may contain high levels of non-sampling error (coverage, nonresponse, interpretation, recording and processing).",
]

FORMULAS = {
    "homes_by_type": "Homes of each type in an area = the area's homes added over five years (one draw from the run's stored range) times the type's share of the scenario's homes.",
    "construction_value": "Construction value per home = for single-family, 2 to 4 and 5 or more home buildings, the county's building permit valuation per home in one of the years 2020 to 2024 (drawn evenly between the lowest and highest year with enough homes; the state's when the county has too few); for a detached ADU, the model's California ADU cost per square foot times the benchmark's minimum ADU size times the county's single-family permit valuation per home divided by California's; other ADU types are the detached ADU cost times the model's cost ratio for the type.",
    "assessed_value": "Value on the tax roll = for a single-family home, the run's value of a new home in the county (ACS median value of homes built 2020 or later), drawn within its ACS margin; for other types, the construction value (the cost approach assessors use for new buildings).",
    "property_tax": "Property tax per year for a level = value times the county's effective property tax rate (the run's rate: ACS median taxes paid divided by median value, drawn within its ACS margins) times that level's share of the property tax collected in the county (2022 Census of Governments: county government; cities and townships; school districts).",
    "transfer_tax": "Realty transfer tax per year = value times the yearly share of homes that sell (ACS owner turnover) times the rate: the state rate to the state; the municipality's half of the local rate to the municipality. The school district's half is part of its other taxes and is counted in its other revenue per pupil, so it has no line of its own (no double counting).",
    "sales_tax_materials": "Sales and use tax on materials (one-time) = construction value times the materials share of construction value (Economic Census 2022, the general contractor's materials at the low end, plus its trade subcontractors' at the high end) times the state rate; a local rate where one applies, to its level.",
    "income_tax_wages": "Income tax on construction wages (one-time) = construction value times the construction workers' wage share of construction value (Economic Census 2022: the general contractor's own construction workers at the low end, plus its trade subcontractors' at the high end) times the state income tax rate. Direct construction labour only: no multiplier and no spending by the workers.",
    "fees": "Permit, connection and impact fees (one-time, municipality and its authorities) = the run's fee per new home in the county (the same figure the model uses), for single-family and multi-home buildings; no ADU fee sample is recorded, so ADU fees are left at zero.",
    "fee_benchmark": "Fee benchmark only: the homes the cut adds pay the benchmark's fee after the cut (the benchmark's fee per home times one minus the cut share), and the fees given up on current-law homes = the cut per home times the current-law homes (drawn at the same point of their range), shown as a negative one-time amount to the municipality. These replace the fee line above, so fees are counted once.",
    "service_costs": "Service costs per year for the county and the municipality = residents of the homes (ACS persons per home of the type, built 2010 or later; for ADUs, homes of one bedroom or fewer in buildings of 1 to 4 homes), counted at the assumed share new to the county for reform-added homes (all of them for current-law homes and in the gross reading), times that level's cost per resident: the residential share times general spending less net new borrowing less intergovernmental aid, divided by residents (2022 Census of Governments). Aid and the spending it pays for are both left out. The residential share is residents over residents plus jobs.",
    "school_costs": "School costs per year = public-school pupils of the homes (ACS pupils enrolled in public kindergarten to grade 12 per home of the type; the same new-resident rule) times the full district cost per pupil: general spending less net new borrowing, divided by pupils (Census of Governments spending; FY 2023 school finance pupils). No residential share is applied: every pupil lives in a home.",
    "other_revenue": "Other revenue per year for a local level = the same residents (or pupils) times that level's non-property revenue per resident (or pupil) without aid: general revenue less property tax, transfer tax and intergovernmental aid (non-property taxes such as earned income and local services taxes, charges and miscellaneous revenue); for the county and municipality times the residential share. A new pupil brings no aid, as the state line assumes; the average-aid sensitivity adds it back.",
    "state_line": "State: sales and use tax on materials, income tax on construction workers' wages and transfer tax on resales only. No yearly state cost: the school appropriation is fixed, so an added pupil costs the state almost nothing at the margin, and highways and other services are paid by fuel taxes, registrations and residents' income and sales taxes, which are left out together.",
    "net": "Net per year for a local level = its yearly revenue minus its yearly costs, level by level only. No state net is shown (state costs are not counted) and no net across levels is made; the stored sum across levels is labelled as not a budget result. One-time amounts are shown separately and are not added.",
    "state_total": "Statewide amounts = the state's homes added (one draw from the run's statewide range) times the average per-home amount across counties, each county weighted by its share of the scenario's median homes; county ranges come from each county's own homes range, so county ranges do not add up to the state range.",
}


# --------------------------------------------------------------------------------------------------------- helpers
def rng(*parts) -> random.Random:
    h = hashlib.sha256(("|".join(map(str, (SEED, *parts)))).encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def stratified(n: int, r: random.Random) -> list[float]:
    u = [(i + 0.5) / n for i in range(n)]
    r.shuffle(u)
    return u


def quantile_fn(q: dict):
    """Inverse distribution through the stored quantiles; straight lines between, the outer segments extended; >= 0."""
    pts = sorted((QS[k], float(v)) for k, v in q.items() if k in QS and v is not None)
    if not pts:
        raise ValueError("no quantiles")
    if len(pts) == 1:
        return lambda u: max(0.0, pts[0][1])

    def f(u: float) -> float:
        for (u0, x0), (u1, x1) in zip(pts, pts[1:]):
            if u <= u1:
                break
        return max(0.0, x0 + (x1 - x0) * (u - u0) / (u1 - u0))
    return f


def norm_ppf(u: float) -> float:
    """Inverse standard normal (Acklam's rational approximation; error below 1.2e-9)."""
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02, 1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02, 6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00, -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00, 3.754408661907416e00]
    lo = 0.02425
    if u < lo:
        q = math.sqrt(-2 * math.log(u))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if u > 1 - lo:
        return -norm_ppf(1 - u)
    q = u - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


def triangular(u: float, lo: float, mode: float, hi: float) -> float:
    if hi <= lo:
        return mode
    fc = (mode - lo) / (hi - lo)
    return lo + math.sqrt(u * (hi - lo) * (mode - lo)) if u < fc else hi - math.sqrt((1 - u) * (hi - lo) * (hi - mode))


def dist_draw(u: float, p: dict) -> float:
    d = p.get("distribution") or {}
    if d.get("type") == "triangular":
        return triangular(u, d["min"], d["mode"], d["max"])
    if d.get("type") == "uniform":
        return d["min"] + u * (d["max"] - d["min"])
    return float(p["value"])


def pct(xs: list[float]) -> dict:
    s = sorted(xs)
    n = len(s)

    def q(p):
        k = p * (n - 1)
        i = int(math.floor(k))
        j = min(i + 1, n - 1)
        return s[i] + (s[j] - s[i]) * (k - i)
    return {"p10": round(q(0.10)), "p50": round(q(0.50)), "p90": round(q(0.90))}


def pointer_get(doc, ptr: str):
    for tok in ptr.strip("/").split("/"):
        doc = doc[int(tok)] if isinstance(doc, list) else doc[tok.replace("~1", "/").replace("~0", "~")]
    return doc


# --------------------------------------------------------------------------------------------- scenarios and homes
USPS = dict(USPS_ALL)  # D-460 (fiscal states lane): every covered state; Montana is sealed and left out


def scenarios_not_available(fips: str, root: Path = ROOT) -> dict[str, str]:
    """Paul (2026-11-30): benchmarks the state's published run carries with no figure, and why (rail stop data missing)."""
    usps = USPS.get(fips)
    if not usps or not (root / EXTRACTS / f"{usps}.json").is_file():
        return {}
    base = json.loads((root / EXTRACTS / f"{usps}.json").read_text())
    out = {s["scenario"]: s["not_available"] for s in base.get("scenarios") or [] if isinstance(s.get("not_available"), str)}
    # D-545: a hero extract keeps only the baseline, so the reason is read from the inputs file's copy of the full run
    inp_p = root / OUT_DIR.relative_to(ROOT) / f"inputs_{fips}.json"
    if inp_p.is_file():
        for k, v in (json.loads(inp_p.read_text()).get("run_scenarios") or {}).items():
            if isinstance(v.get("not_available"), str):
                out.setdefault(k, v["not_available"])
    # D-545: no "yet" on screen (no promise of later figures); the reason itself is kept as the run states it
    return {k: v.replace("Not available yet: ", "Not available: ", 1) for k, v in out.items()}


def scenario_specs(fips: str, root: Path = ROOT, inputs: dict | None = None) -> list[dict]:
    """Every published run of the state the fiscal calculation reads: current law, the benchmarks in the state's run
    extract (or, where the extract keeps only the baseline, the benchmark homes copied from the verified full run into
    the inputs file) and, where they exist, bill runs (bills/definitions/<bill>.json; the extract
    docs/generated/runs/<usps>_<bill>.json holds the run)."""
    usps = USPS.get(fips)
    if not usps or not (root / EXTRACTS / f"{usps}.json").is_file():
        return []
    base = json.loads((root / EXTRACTS / f"{usps}.json").read_text())
    cl = f"{EXTRACTS}/{usps}.json"
    specs = [{"key": "current_law", "label": "Current law: every new home permitted over five years", "extract": cl, "current_law_extract": cl,
              "homes": "/baseline/five_year_total", "counties": None, "mix": "bps", "fee": "documented"}]
    mix_of = {"adu_benchmark": "adu_detached", "missing_middle_benchmark": "mm", "parking_benchmark": "bps", "tod_benchmark": "mf", "fee_benchmark": "bps"}
    labels = {"adu_benchmark": "ADU benchmark", "missing_middle_benchmark": "Missing-middle benchmark", "parking_benchmark": "Parking benchmark",
              "tod_benchmark": "Transit-oriented benchmark", "fee_benchmark": "Fee benchmark"}
    order = list(mix_of)
    # each benchmark from the extract where it keeps the county ranges; otherwise (the extract keeps only the baseline,
    # or its benchmarks without counties, as New Hampshire's: D-416) the benchmark homes copied into
    # the inputs file from the verified full run
    # Paul (2026-11-30): a benchmark the run publishes with no figure (rail stop data missing) gets no fiscal figures
    # (they would read its homes as 0); scenarios_not_available() gives the reason instead
    in_ext = {s["scenario"]: i for i, s in enumerate(base.get("scenarios") or []) if s["scenario"] in mix_of and "counties" in s and not s.get("not_available")}
    rs = {k: v for k, v in ((inputs or {}).get("run_scenarios") or {}).items() if k not in scenarios_not_available(fips, root)}
    found = [(k, f"/scenarios/{in_ext[k]}", cl) if k in in_ext else (k, f"/run_scenarios/{k}", f"validation/fiscal/inputs_{fips}.json")
             for k in order if k in in_ext or k in rs]
    if base.get("scenarios") and in_ext:  # keep the extract's own order where it supplies the benchmarks
        found.sort(key=lambda x: in_ext.get(x[0], len(order) + order.index(x[0])))
    for name, ptr, src in found:
        inc = "/increment_vs_baseline/five_year_total" if src == cl else "/five_year_total"
        specs.append({"key": name, "label": labels[name] + ": homes added relative to current law", "extract": src, "current_law_extract": cl,
                      "homes": ptr + inc, "counties": ptr + "/counties", "mix": mix_of[name], "fee": "benchmark_cut" if name == "fee_benchmark" else "documented",
                      "fee_saving_ptr": ptr + "/saving_per_home" if name == "fee_benchmark" else None})
    # item 5 (after D-396): the fee cut on documented local fees, its homes from the verified full run copied into the
    # inputs file (validation/fiscal/inputs_<fips>.json run_scenarios), fees cut by the same share at each county's level
    rs = (inputs or {}).get("run_scenarios") or {}
    if "fee_companion_documented_fees" in rs:
        k = "fee_companion_documented_fees"
        specs.append({"key": k, "label": "Fee cut on documented local fees: homes added relative to current law", "extract": f"validation/fiscal/inputs_{fips}.json", "current_law_extract": cl,
                      "homes": f"/run_scenarios/{k}/five_year_total", "counties": f"/run_scenarios/{k}/counties", "mix": "bps", "fee": "documented_cut"})
    for d in sorted((root / "bills/definitions").glob("*.json")):
        bill = json.loads(d.read_text())
        ext = root / EXTRACTS / f"{usps}_{d.stem}.json"
        if not ext.is_file():
            continue
        e = json.loads(ext.read_text())
        name = bill.get("bill", d.stem.upper())
        if "adu_all_types_scenario" in e:
            specs.append({"key": d.stem, "label": f"{name}: homes added relative to current law (all ADU types)", "extract": f"{EXTRACTS}/{ext.name}", "current_law_extract": cl,
                          "homes": "/adu_all_types_scenario/increment_vs_baseline/five_year_total", "counties": "/adu_all_types_scenario/counties",
                          "mix": "adu_parts", "parts": "/adu_all_types_scenario/parts_on_shared_lots", "fee": "documented", "bill_definition": f"bills/definitions/{d.name}"})
        else:
            i = next((i for i, s in enumerate(e.get("scenarios", [])) if s.get("scenario") == "missing_middle_benchmark" and "counties" in s), None)
            if i is not None:
                specs.append({"key": d.stem, "label": f"{name}: homes added relative to current law", "extract": f"{EXTRACTS}/{ext.name}", "current_law_extract": cl,
                              "homes": f"/scenarios/{i}/increment_vs_baseline/five_year_total", "counties": f"/scenarios/{i}/counties",
                              "mix": "mm", "fee": "documented", "bill_definition": f"bills/definitions/{d.name}"})
    return specs


def homes_from_draws(draws: list[float]):
    """A homes source from true run draws (when a run supplies them): the empirical inverse distribution."""
    s = sorted(draws)

    def f(u: float) -> float:
        return s[min(len(s) - 1, int(u * len(s)))]
    return f


# ---------------------------------------------------------------------------------------------- parameter draws
def _rel_se(acs: dict, key: str) -> float | None:
    a = acs.get(key)
    return a["se"] / a["est"] if a and a["est"] > 0 else None


def cost_years(bps: dict | None, kind: str) -> list[float]:
    out = []
    for y, row in sorted((bps or {}).items()):
        if kind == "bps_sf":
            u, v = row["sf"]
        elif kind == "bps_mm":
            u, v = row["u2"][0] + row["u34"][0], row["u2"][1] + row["u34"][1]
        else:
            u, v = row["u5"]
        if u >= MIN_UNITS:
            out.append(v / u)
    return out


def pooled_sf(bps: dict | None) -> float | None:
    u = sum(r["sf"][0] for r in (bps or {}).values())
    return sum(r["sf"][1] for r in (bps or {}).values()) / u if u else None


class Inputs:
    def __init__(self, data: dict):
        self.d = data
        st = data["state"]
        self.pums = st.get("pums")
        self.econ = st.get("econ_census")
        self.rates = (data.get("rates") or {}).get("rates") or {}
        self.local_sales = (data.get("rates") or {}).get("local_sales_tax") or {}
        self.rtt_split = (data.get("rates") or {}).get("local_transfer_tax_split")
        self.levies_none = (data.get("rates") or {}).get("levies_none") or {}  # D-416
        self.not_read = (data.get("rates") or {}).get("not_read") or {}
        self.state_cog = st.get("cog") or {}
        self.assumptions = load_assumptions()
        self.state_cost_years = {k: cost_years(st.get("bps"), k) for k in ("bps_sf", "bps_mm", "bps_mf")}
        self.ca_sf = pooled_sf(st.get("bps_california"))
        rels = [r for c in data["counties"].values() if (r := _rel_se(c["acs"], "b25107"))]
        self.value_rel_fallback = max(rels) if rels else None

    def rate(self, k: str) -> float | None:
        r = self.rates.get(k)
        return r["value"] if r else None

    def pit(self, g: str) -> float | None:
        """The income tax rate on construction wages in county g: the flat rate, or, for a tax with brackets (Kansas,
        after D-402), the effective rate of the county's median household: married couples filing jointly at the
        married-couple share, other households singly, standard deduction and exemption allowance, no dependents."""
        r = self.rates.get("personal_income_tax")
        if not r:
            return None
        if "brackets" not in r:
            return r["value"]
        c = ((self.d.get("income_basis") or {}).get("counties") or {}).get(g) or {}
        y, m = c.get("median_household_income"), c.get("married_couple_share")
        if not y or m is None:
            return None

        def eff(status: str) -> float:
            taxable = max(0.0, y - r["standard_deduction"][status] - r["exemption"][status])
            tax, lo = 0.0, 0.0
            for hi, rate in r["brackets"][status]:
                top = taxable if hi is None else min(taxable, hi)
                if top > lo:
                    tax += (top - lo) * rate
                lo = hi if hi is not None else lo
            return tax / y
        return m * eff("joint") + (1 - m) * eff("single")


def load_assumptions(root: Path = ROOT) -> dict:
    return yaml.safe_load((root / "pipeline/fiscal_assumptions.yaml").read_text())


def statewide_draws(inp: Inputs, n: int) -> list[list[float]]:
    """Uniform draws of the statewide inputs, one set per draw shared by every county so they do not average out: ADU
    cost per square foot and the three cost ratios, materials and wage shares, persons and pupils per home, turnover,
    the local and state new-resident shares, the marginal school share and the vacancy draw."""
    r = rng("statewide", inp.d["state_fips"])
    return [[r.random() for _ in range(14)] for _ in range(n)]


def residential_share(c: dict) -> float | None:
    """Residents over residents plus jobs (the per-capita-plus-employment apportionment of local spending)."""
    pop = (c.get("cog") or {}).get("population")
    jobs = c.get("jobs")
    return pop / (pop + jobs) if pop and jobs is not None else None


def per_unit_terms(c: dict) -> dict:
    """Per county and level, yearly amounts per resident (county, municipality) or per public-school pupil (school
    district). E general spending, B net new borrowing (long-term debt issued - retired: capital paid by borrowing is
    paid later, not by this year's revenue), NP non-property revenue (general revenue - property tax - transfer tax;
    property and transfer taxes are counted directly from the home's value), IG intergovernmental aid (federal, state
    and local), r the residential share (residents over residents plus jobs).
      County and municipality (aid fixed, D-356): aid is taken out of both sides, so neither the aid nor the spending
        it pays for is counted: cost = r x (E - B - IG) / residents; other revenue = r x (NP - IG) / residents.
        With aid at its average (sensitivity, and the closure check): cost = r x (E - B) / residents; other revenue =
        r x NP / residents. The net is the same either way.
      School district (r = 1: every pupil lives in a home; D-356): cost = (E - B) / pupils, the full district cost;
        other revenue with aid fixed = (NP - IG) / pupils (a new pupil brings no aid, as the state line assumes); with
        aid at its average (sensitivity) = NP / pupils.
      Marginal (sensitivity): county and municipal cost = r x current spending on corrections, fire, courts, health,
        highways, parks, police and public welfare x (1 - IG / E) / residents; school cost = the average cost times an
        assumed marginal share (applied in per_home)."""
    cg, sch = c.get("cog") or {}, c.get("school")
    res, pop = residential_share(c), cg.get("population")
    out = {}
    for lv in ("county", "municipality", "school_district"):
        E, R = cg.get(f"{lv}_general_spending", 0.0), cg.get(f"{lv}_general_revenue", 0.0)
        P = cg.get(f"{lv}_property_tax", 0.0)
        T = cg.get(f"{lv}_transfer_tax", 0.0) if lv == "municipality" else 0.0
        school = lv == "school_district"
        denom = (sch or {}).get("pupils") if school else pop
        r = 1.0 if school else res
        if r is None or not denom or E <= 0:
            out[lv] = None
            continue
        B = cg.get(f"{lv}_debt_issued", 0.0) - cg.get(f"{lv}_debt_retired", 0.0)
        NP = R - P - T
        IG = cg.get(f"{lv}_intergovernmental_revenue", 0.0)
        t = {"per": "pupil" if school else "resident", "residential_share": r,
             "cost_with_aid": r * (E - B) / denom, "other_revenue_with_aid": r * NP / denom,
             "other_revenue_aid_fixed": r * (NP - IG) / denom}
        if school:
            t["cost_aid_fixed"] = t["cost_with_aid"]
            t["cost_marginal"] = None
        else:
            t["cost_aid_fixed"] = r * (E - B - IG) / denom
            t["cost_marginal"] = r * cg.get(f"{lv}_variable_spending", 0.0) * (1 - IG / E) / denom
        out[lv] = t
    return out


def county_params(inp: Inputs, g: str, n: int, shared: list[list[float]] | None = None) -> list[dict]:
    """n draws of one county's per-home inputs, from fixed seeds (shared by every scenario, so scenarios are paired).
    County inputs (tax rate, new-home value, construction value per home, fees) are drawn per county; statewide inputs
    come from `shared`."""
    c = inp.d["counties"][g]
    r = rng("params", inp.d["state_fips"], g)
    shared = shared or statewide_draws(inp, n)
    adu = inp.d["adu_cost"]
    A = inp.assumptions["parameters"]
    rel_rate = None
    if c["acs"].get("b25103") and c["acs"].get("b25077"):
        rel_rate = math.hypot(_rel_se(c["acs"], "b25103"), _rel_se(c["acs"], "b25077"))
    rel_val = _rel_se(c["acs"], "b25107") or inp.value_rel_fallback
    costs = {k: cost_years(c["bps"], k) or inp.state_cost_years[k] for k in ("bps_sf", "bps_mm", "bps_mf")}
    sf_pooled = pooled_sf(c["bps"]) or pooled_sf(inp.d["state"]["bps"])
    scale = sf_pooled / inp.ca_sf if sf_pooled and inp.ca_sf else None
    market_to_cost = c["market_value_new_home"] / sf_pooled if sf_pooled else None
    cg = c.get("cog") or {}
    ptax = {lv: cg.get(f"{lv}_property_tax", 0) for lv in ("county", "municipality", "school_district")}
    ptot = sum(ptax.values())
    nc = per_unit_terms(c)
    fee_q = quantile_fn(c["fee_per_home"]) if c.get("fee_per_home") else None
    out = []
    for i in range(n):
        s = shared[i]
        u = [r.random() for _ in range(5)] + s[:4] + [r.random()] + s[4:]
        p: dict = {}
        p["rate"] = max(0.0, c["property_tax_rate"] * (1 + (rel_rate or 0) * norm_ppf(u[0])))
        p["value_sf"] = max(0.0, c["market_value_new_home"] * (1 + (rel_val or 0) * norm_ppf(u[1])))
        for j, k in enumerate(("bps_sf", "bps_mm", "bps_mf")):
            ys = costs[k]
            p[k] = min(ys) + u[2 + j] * (max(ys) - min(ys)) if ys else None
        det = (dist_draw(u[5], adu["adu_all_in_cost_per_sqft_ca"]) * adu["adu_min_size_sqft"]["value"] * scale) if scale else None
        p["adu"] = {"adu_detached": det}
        for j, (t, pid) in enumerate(ADU_RATIO.items()):
            p["adu"][t] = det * dist_draw(u[6 + j], adu[pid]) if det else None
        p["fee"] = fee_q(u[9]) if fee_q else None
        p["materials_u"], p["wage_u"], p["persons_z"], p["pupils_z"], p["turnover_z"] = u[10], u[11], norm_ppf(u[12]), norm_ppf(u[13]), norm_ppf(u[14])
        p["new_local"] = dist_draw(u[15], A["new_resident_share_local"])
        p["new_state"] = dist_draw(u[16], A["new_resident_share_state"])
        p["school_marginal"] = dist_draw(u[17], A["school_marginal_share"])
        p["vacancy_z"] = norm_ppf(u[18])
        p["share"] = {lv: v / ptot for lv, v in ptax.items()} if ptot else None
        p["terms"] = nc
        p["market_to_cost"] = market_to_cost
        out.append(p)
    return out


# ------------------------------------------------------------------------------------------------- the formulas
MAIN = {"attribution": "net_new", "cost_basis": "average", "value_basis": "cost", "occupancy": False, "rental_turnover": "owner", "aid": "fixed"}
SENSITIVITIES = {
    "gross_attribution": ({"attribution": "gross"}, "Every resident and pupil counted as new to the place (share 1): the bound on costs, shown beside the default."),
    "average_aid": ({"aid": "average"}, "Aid at its average per resident and per pupil: school districts receive their average aid per pupil for each new pupil (as if aid grew with enrollment); county and municipal nets are unchanged, because their aid and the spending it pays for move together."),
    "marginal_cost": ({"cost_basis": "marginal"}, "Marginal cost: county and municipal costs from current spending on corrections, fire, courts, health, highways, parks, police and public welfare less its aid-funded share (no capital, no central administration); school costs at an assumed marginal share of the full cost per pupil; aid not counted."),
    "gross_marginal": ({"attribution": "gross", "cost_basis": "marginal"}, "Gross attribution and marginal cost together."),
    "multi_home_at_market_value": ({"value_basis": "market"}, "Multi-home buildings and ADUs valued at the county's ratio of new-home market value to single-family permit valuation times their construction value, instead of construction value alone."),
    "occupancy": ({"occupancy": True}, "Persons and pupils per home reduced by the share of homes of the type that stand vacant (ACS PUMS)."),
    "renter_turnover": ({"rental_turnover": "renter"}, "Transfer tax on multi-home buildings at the renter move rate instead of the owner rate: an upper bound, since a tenant moving out is not a sale."),
}


def zero() -> dict:
    return {"one_time": {lv: {} for lv in LEVELS}, "annual_revenue": {lv: {} for lv in LEVELS}, "annual_costs": {lv: {} for lv in LEVELS}}


def add(d: dict, kind: str, lv: str, line: str, x: float | None) -> None:
    if x is None:
        return
    d[kind][lv][line] = d[kind][lv].get(line, 0.0) + x


def per_home(inp: Inputs, g: str, p: dict, mix: dict, fee_mode: str, fee_cut: dict | None, opts: dict | None = None) -> dict:
    """Amounts for one home of the scenario's mix in county g, for one parameter draw (dollars), under the reading opts
    (MAIN by default)."""
    o = {**MAIN, **(opts or {})}
    out = zero()
    pums, econ = inp.pums or {}, inp.econ or {}
    sales, pit = inp.rate("sales_use_tax_state"), inp.pit(g)
    rtt_s, rtt_l = inp.rate("realty_transfer_tax_state"), inp.rate("realty_transfer_tax_local")
    local = inp.local_sales.get(g)

    def turnover(kind):
        t = pums.get(f"{kind}_turnover_per_year")
        return max(0.0, t["est"] + t["se"] * p["turnover_z"]) if t else None
    q_owner = turnover("owner")
    new_local = 1.0 if o["attribution"] == "gross" else p["new_local"]
    for t, share in mix.items():
        if share <= 0:
            continue
        T = TYPES[t]
        cost = p["adu"][t] if T["cost"] == "adu" else p[T["cost"]]
        if t == "sf":
            value = p["value_sf"]
        elif o["value_basis"] == "market" and cost is not None and p["market_to_cost"]:
            value = cost * p["market_to_cost"]
        else:
            value = cost
        e = econ.get(T["econ"]) if econ else None
        if cost is not None and e:
            m = e["materials_share"]["low"] + p["materials_u"] * (e["materials_share"]["high"] - e["materials_share"]["low"])
            w = e["wage_share"]["low"] + p["wage_u"] * (e["wage_share"]["high"] - e["wage_share"]["low"])
            if sales is not None:
                add(out, "one_time", "state", "sales_use_tax_on_materials", share * cost * m * sales)
            if local:
                add(out, "one_time", local["level"], "local_sales_tax_on_materials", share * cost * m * local["value"])
            if pit is not None:
                add(out, "one_time", "state", "income_tax_on_construction_wages", share * cost * w * pit)
        if T["fee"] and p["fee"] is not None:
            if fee_mode == "documented":
                add(out, "one_time", "municipality", "permit_connection_and_impact_fees", share * p["fee"])
            elif fee_mode == "benchmark_cut":
                add(out, "one_time", "municipality", "fees_at_the_benchmark_level_after_the_cut", share * fee_cut["after"])
            elif fee_mode == "documented_cut":
                add(out, "one_time", "municipality", "fees_at_the_county_level_after_the_cut", share * p["fee"] * (1 - fee_cut["cut"]))
        if value is not None and p["share"]:
            for lv, s in p["share"].items():
                add(out, "annual_revenue", lv, "property_tax", share * value * p["rate"] * s)
        q = turnover("renter") if (o["rental_turnover"] == "renter" and t in ("mm", "mf")) else q_owner
        if value is not None and q is not None:
            if rtt_s is not None:
                add(out, "annual_revenue", "state", "realty_transfer_tax_on_resales", share * value * q * rtt_s)
            if rtt_l is not None and inp.rtt_split:
                add(out, "annual_revenue", "municipality", "realty_transfer_tax_on_resales", share * value * q * rtt_l * inp.rtt_split["municipality"])
        g_p = pums.get(T["pums"]) if pums else None
        if g_p:
            occ = 1.0
            if o["occupancy"] and g_p.get("vacant_share"):
                occ = 1.0 - min(1.0, max(0.0, g_p["vacant_share"]["est"] + g_p["vacant_share"]["se"] * p["vacancy_z"]))
            persons = occ * max(0.0, g_p["persons_per_home"]["est"] + g_p["persons_per_home"]["se"] * p["persons_z"])
            pupils = occ * max(0.0, g_p["pupils_per_home"]["est"] + g_p["pupils_per_home"]["se"] * p["pupils_z"])
            marg = o["cost_basis"] == "marginal"
            fixed = o["aid"] == "fixed"
            for lv in ("county", "municipality", "school_district"):
                tm = p["terms"].get(lv)
                if not tm:
                    continue
                k = (pupils if lv == "school_district" else persons) * new_local
                if lv == "school_district":
                    cost_u = tm["cost_aid_fixed"] * (p["school_marginal"] if marg else 1.0)
                elif marg:
                    cost_u = tm["cost_marginal"]
                else:
                    cost_u = tm["cost_aid_fixed"] if fixed else tm["cost_with_aid"]
                rev_u = tm["other_revenue_aid_fixed"] if (fixed or marg) else tm["other_revenue_with_aid"]
                add(out, "annual_costs", lv, "schools" if lv == "school_district" else "services_for_residents", share * k * cost_u)
                add(out, "annual_revenue", lv, "other_revenue_per_pupil" if lv == "school_district" else "other_revenue_per_resident", share * k * rev_u)
    return out


def scale_add(acc: dict, x: dict, k: float) -> None:
    for kind, lvs in x.items():
        for lv, lines in lvs.items():
            for line, v in lines.items():
                acc[kind][lv][line] = acc[kind][lv].get(line, 0.0) + v * k


SUM_LABEL = "sum_across_levels_not_a_budget_result"
LOCAL = ("county", "municipality", "school_district")


def summarise(draws: list[dict], homes: list[float], detail: bool) -> dict:
    """P10/P50/P90 of every line and level total, revenue and costs kept apart; the yearly net only level by level."""
    out: dict = {"homes_five_year": pct(homes)}
    lines = sorted({(kind, lv, line) for d in draws for kind, lvs in d.items() for lv, ls in lvs.items() for line in ls})
    for kind in ("one_time", "annual_revenue", "annual_costs"):
        blk = {}
        for lv in LEVELS:
            e = {"total": pct([sum(d[kind][lv].values()) for d in draws])}
            if detail:
                for line in [line for k2, l2, line in lines if k2 == kind and l2 == lv]:
                    e[line] = pct([d[kind][lv].get(line, 0.0) for d in draws])
            blk[lv] = e
        if detail:
            blk[SUM_LABEL] = pct([sum(sum(v.values()) for v in d[kind].values()) for d in draws])
        out[{"one_time": "one_time_five_year", "annual_revenue": "annual_revenue_at_build_out", "annual_costs": "annual_costs_at_build_out"}[kind]] = blk
    # D-356: no state net (state costs are not counted); local levels only
    out["annual_net_by_level_at_build_out"] = {lv: pct([sum(d["annual_revenue"][lv].values()) - sum(d["annual_costs"][lv].values()) for d in draws]) for lv in LOCAL}
    if detail:
        per = {lv: {"revenue": pct([sum(d["annual_revenue"][lv].values()) / h if h > 0 else 0.0 for d, h in zip(draws, homes)])} for lv in LEVELS}
        for lv in LOCAL:
            per[lv]["costs"] = pct([sum(d["annual_costs"][lv].values()) / h if h > 0 else 0.0 for d, h in zip(draws, homes)])
        per["state"]["note"] = "state revenue only: state costs are not counted"
        out["annual_per_home_by_level_at_build_out"] = per
    return out


def summarise_reading(draws: list[dict]) -> dict:
    return {kind: {lv: pct([sum(d[k][lv].values()) for d in draws]) for lv in LEVELS}
            for kind, k in (("annual_revenue_at_build_out", "annual_revenue"), ("annual_costs_at_build_out", "annual_costs"), ("one_time_five_year", "one_time"))}


def gross_net_by_level(draws: list[dict]) -> dict:
    """Yearly net of the gross reading, local levels only, from the same draws (revenue minus cost draw by draw, then the percentiles)."""
    return {lv: pct([sum(d["annual_revenue"][lv].values()) - sum(d["annual_costs"][lv].values()) for d in draws]) for lv in LOCAL}


def mix_for(spec: dict, inp: Inputs, g: str | None, ext: dict) -> dict:
    if spec["mix"] in TYPES:
        return {spec["mix"]: 1.0}
    if spec["mix"] == "adu_parts":
        parts = pointer_get(ext, spec["parts"])
        tot = sum(v["five_year_total"]["p50"] for v in parts.values())
        return {ADU_PARTS[k]: v["five_year_total"]["p50"] / tot for k, v in parts.items()}
    # the mix of homes permitted 2020-2024 (BPS), the county's or, statewide, the state's
    bps = (inp.d["counties"][g]["bps"] if g else inp.d["state"]["bps"]) or inp.d["state"]["bps"]
    u = {"sf": sum(r["sf"][0] for r in bps.values()), "mm": sum(r["u2"][0] + r["u34"][0] for r in bps.values()), "mf": sum(r["u5"][0] for r in bps.values())}
    tot = sum(u.values())
    return {k: v / tot for k, v in u.items()} if tot else {"sf": 1.0}


# D-402: district public budgets, draw by draw. Each published run's district parts (each district's five-year homes from
# each county part, per draw, from cli/run.ts GLASSBOX_DISTRICT_PART_DRAWS on the official lever runs, which reproduce
# the published runs byte for byte) times the county's per-home revenue and cost draws, paired by draw index (the first
# n run draws with the n fiscal draws); P10, P50 and P90 across draws, so each district's range is a joint one.
PART_RUN = {"current_law": ("official_current", "baseline_homes_permitted"), "adu_benchmark": ("official_current", "adu_benchmark"),
            "missing_middle_benchmark": ("official_current", "missing_middle_benchmark"), "parking_benchmark": ("official_current", "parking_benchmark"),
            "tod_benchmark": ("official_current", "tod_benchmark"), "fee_benchmark": ("official_current", "fee_benchmark"),
            "fee_companion_documented_fees": ("official_current", "fee_companion_documented_fees"),
            "hb2186": ("official_hb2186", "adu_all_types"), "sb1346": ("official_sb1346", "adu_all_types"), "hb2185": ("official_hb2185", "missing_middle_benchmark")}
DISTRICT_LABEL = "shared from the county by the district's share of added homes"
DISTRICT_MEDIANS_NOTE = ("District medians do not add up to the county median: each draw splits the county's homes among its districts at "
                         "random, so the parts add up draw by draw, but the middle of each part is not the middle of the whole.")


def split_districts(out: dict, fips: str, root: Path = ROOT) -> dict:
    """D-402: the district blocks go to their own files (validation/fiscal/districts_<fips>/<scenario>.json; the Rules
    Gate keeps every committed file under 5 MB); the scenario keeps the file, its SHA-256, the label, the note and the
    identity check's result."""
    d = root / OUT_DIR.relative_to(ROOT) / f"districts_{fips}"
    for key, sc in out["scenarios"].items():
        blk = sc.get("districts")
        if not blk or "file" in blk:
            continue
        d.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"scenario": key, "state_fips": fips, **blk}, indent=1, sort_keys=True) + "\n"
        p = d / f"{key}.json"
        p.write_text(text)
        sc["districts"] = {"file": str(p.relative_to(root)), "sha256": hashlib.sha256(text.encode()).hexdigest(), "label": blk["label"], "medians_note": blk["medians_note"],
                           "identity": {k: blk["identity"][k] for k in ("rule", "max_relative_gap", "pass")}}
    return out


def saving_of(fee_cut: dict, params: dict, g: str | None, i: int | None) -> float:
    """Fees given up per current-law home: the benchmark's fixed saving, or the cut share of the county's fee draw."""
    if not fee_cut.get("per_county"):
        return fee_cut["saving"]
    f = params[g][i]["fee"] if g is not None and i is not None else None
    return fee_cut["cut"] * f if f is not None else 0.0


def published_run_id(fips: str, root: Path = ROOT) -> str | None:
    """The run ID of the state's published current-law run (its extract), which the official_current parts must carry."""
    usps = USPS.get(fips)
    p = root / EXTRACTS / f"{usps}.json" if usps else None
    return json.loads(p.read_text()).get("run_id") if p and p.is_file() else None


def load_parts(parts_dir: Path, runs: tuple[str, ...], fips: str = "42", root: Path = ROOT) -> dict:
    """{run: {"index": ..., "sha256": ..., "parts": {(scenario, chamber, district, county): list[float]}}} from the part dumps
    (<parts_dir>/<run>/district_parts_<fips>.json and its .f32; f7 fiscal lane: any state, not Pennsylvania only). The
    official_current dump of a state other than Pennsylvania must come from the state's published run: its run ID must
    equal the extract's, or no district figures are made from it (ValueError)."""
    import array
    out = {}
    for r in runs:
        idx_p = parts_dir / r / f"district_parts_{fips}.json"
        if not idx_p.is_file():
            continue
        idx = json.loads(idx_p.read_text())
        # Pennsylvania's official_current is the lever grid's live run, checked against its own record (D-402,
        # validation/d387/grid_record.json); every other state's dump comes from its published run itself
        if r == "official_current" and fips != "42" and (want := published_run_id(fips, root)) is not None and idx["run_id"] != want:
            raise ValueError(f"district parts {idx_p}: run {idx['run_id']} is not the published run {want} ({EXTRACTS}/{USPS.get(fips)}.json)")
        raw = (parts_dir / r / idx["data"]).read_bytes()
        a = array.array("f"); a.frombytes(raw)
        n = idx["draws"]
        parts = {}
        for i, x in enumerate(idx["parts"]):
            parts[(x["scenario"], x["chamber"], x["district"], x["county"])] = a[i * n:(i + 1) * n]
        out[r] = {"run_id": idx["run_id"], "draws": n, "sha256": hashlib.sha256(raw).hexdigest(), "parts": parts}
    return out


def _per_home_table(inp: Inputs, g: str, p: list[dict], mix: dict, fee_mode: str, fee_cut: dict | None, readings: tuple, n: int) -> list:
    """Per reading: (lines in first-seen order, values n x lines as a flat float array, NaN where a draw has no such
    line, and each draw's own line order) for county g's per-home amounts over the first n draws."""
    import array
    out = []
    for opts in readings:
        keys: dict = {}
        rows, orders = [], []
        for i in range(n):
            x = per_home(inp, g, p[i], mix, fee_mode, fee_cut, opts)
            row, order = {}, []
            for kind, lvs in x.items():
                for lv, lines in lvs.items():
                    for line, v in lines.items():
                        j = keys.setdefault((kind, lv, line), len(keys))
                        row[j] = v
                        order.append(j)
            rows.append(row)
            orders.append(tuple(order))
        k = len(keys)
        vals = array.array("d", [math.nan]) * (n * k)
        for i, row in enumerate(rows):
            for j, v in row.items():
                vals[i * k + j] = v
        uniq: dict = {}
        out.append((list(keys), vals, [uniq.setdefault(o, o) for o in orders]))
    return out


def _scale_add_row(acc: dict, tab: tuple, i: int, k: float) -> None:
    """scale_add of draw i of a county's per-home table, in that draw's own line order (the same additions as before)."""
    keys, vals, orders = tab
    m = len(keys)
    for j in orders[i]:
        kind, lv, line = keys[j]
        acc[kind][lv][line] = acc[kind][lv].get(line, 0.0) + vals[i * m + j] * k


def district_block(inp: Inputs, spec: dict, params: dict, n: int, mixes: dict, fee_cut: dict | None, base: dict, parts: dict) -> dict | None:
    pr = PART_RUN.get(spec["key"])
    if not pr or pr[0] not in parts:
        return None
    run = parts[pr[0]]
    if run["draws"] < n:
        raise ValueError(f"district parts of {pr[0]}: {run['draws']} draws, fewer than the {n} fiscal draws")
    mine = {k: v for k, v in run["parts"].items() if k[0] == pr[1]}
    if not mine:
        raise ValueError(f"district parts of {pr[0]}: no scenario {pr[1]}")
    cl = {k[1:]: v for k, v in parts["official_current"]["parts"].items() if k[0] == "baseline_homes_permitted"} if fee_cut and "official_current" in parts else {}
    out: dict = {"label": DISTRICT_LABEL, "medians_note": DISTRICT_MEDIANS_NOTE,
                 "method": "each district's homes from each county part in each draw (the run's own split, E-181) times that county's per-home revenue and cost draws, paired by draw index (the first fiscal-draws run draws); P10, P50 and P90 across draws",
                 "parts_source": {"run": pr[0], "scenario": pr[1], "run_id": run["run_id"], "draws_file_sha256": run["sha256"], "draws_used": n},
                 "lower": {}, "upper": {}, "identity": {}}
    by_d: dict = {}
    for (_, ch, d, c), v in mine.items():
        by_d.setdefault((ch, d), []).append((c, v))
    # D-545: each county's per-home amounts in each draw do not depend on the district, so they are worked out once per
    # county and reading (not once per district part) and kept compactly; the sums below take them in the same order
    # as before, so every figure is the same to the last digit
    readings = (base, {"attribution": "gross"})
    homes_tab = {c: _per_home_table(inp, c, params[c], mixes[c], spec["fee"], fee_cut, readings, n)
                 for c in sorted({c for _, _, _, c in mine}) if c in params and c in mixes}
    for (ch, d), cs in sorted(by_d.items()):
        draws, gdraws, homes = [], [], []
        for i in range(n):
            accs = []
            h = 0.0
            for oi, opts in enumerate(readings):
                acc = zero()
                for c, v in cs:
                    if c not in params or c not in mixes:
                        continue
                    _scale_add_row(acc, homes_tab[c][oi], i, float(v[i]))
                    if fee_cut and (ch, d, c) in cl:
                        acc["one_time"]["municipality"]["fees_given_up_on_current_law_homes"] = acc["one_time"]["municipality"].get("fees_given_up_on_current_law_homes", 0.0) - saving_of(fee_cut, params, c, i) * float(cl[(ch, d, c)][i])
                accs.append(acc)
            h = sum(float(v[i]) for c, v in cs if c in params and c in mixes)
            draws.append(accs[0]); gdraws.append(accs[1]); homes.append(h)
        g_read = summarise_reading(gdraws)
        out[ch][d] = {**summarise(draws, homes, detail=False),
                      "gross_reading": {**{k: g_read[k] for k in ("annual_revenue_at_build_out", "annual_costs_at_build_out")}, "annual_net_at_build_out": gross_net_by_level(gdraws)}}
    # the pass condition: a county's parts add up to the same county draw in both chambers, draw by draw; the median sums
    # are reported beside it for information only
    county_sum: dict = {}
    for (_, ch, d, c), v in mine.items():
        s = county_sum.setdefault((ch, c), [0.0] * n)
        for i in range(n):
            s[i] += float(v[i])
    worst = 0.0
    med_sum: dict = {}
    for (ch, c), s in county_sum.items():
        o = county_sum.get(("upper" if ch == "lower" else "lower", c))
        if o:
            worst = max(worst, max(abs(a - b) / max(1.0, abs(a)) for a, b in zip(s, o)))
        parts_med = sum(sorted(float(v[i]) for i in range(n))[n // 2] for (_, ch2, d, c2), v in mine.items() if ch2 == ch and c2 == c)
        med_sum[f"{ch}:{c}"] = {"sum_of_part_medians": round(parts_med, 1), "median_of_county_draws": round(sorted(s)[n // 2], 1)}
    out["identity"] = {"rule": "per draw, each county's district parts add up to the same county draw in the House and the Senate split (the run splits the county draw itself)",
                       "max_relative_gap": worst, "pass": worst <= 1e-6, "median_sums_for_information": med_sum}
    if not out["identity"]["pass"]:
        raise ValueError(f"district parts of {pr[0]} {pr[1]}: the chambers' county sums differ by {worst}")
    return out


def run_scenario(inp: Inputs, spec: dict, params: dict, n: int, root: Path = ROOT, parts: dict | None = None) -> dict:
    ext = json.loads((root / spec["extract"]).read_text())
    fips = inp.d["state_fips"]
    fee_cut = None
    if spec["fee"] == "benchmark_cut":
        b = {p["id"]: p["value"] for p in yaml.safe_load((root / "assumptions/benchmarks.yaml").read_text())["parameters"]}
        saving = pointer_get(ext, spec["fee_saving_ptr"])
        before, cut = b["fee_baseline_per_unit_usd"], b["fee_cut_share"]
        if abs(before * cut - saving) > 0.5:
            raise ValueError(f"fee benchmark: the run's saving per home {saving} is not {before} x {cut}")
        fee_cut = {"before": before, "after": before * (1 - cut), "saving": saving}
    elif spec["fee"] == "documented_cut":
        b = {p["id"]: p["value"] for p in yaml.safe_load((root / "assumptions/benchmarks.yaml").read_text())["parameters"]}
        fee_cut = {"cut": b["fee_cut_share"], "per_county": True,
                   "rule": "each county's documented fee level (the fee parameter draw) cut by the benchmark's share; fees given up on current-law homes at the same per-home cut"}
    state_q = pointer_get(ext, spec["homes"])
    if spec["counties"]:
        county_q = {c["geoid"]: c["five_year_total"] for c in pointer_get(ext, spec["counties"])}
    else:
        county_q = {g: c["current_law_homes_five_year"] for g, c in inp.d["counties"].items() if c.get("current_law_homes_five_year")}
    base_ext = json.loads((root / spec["current_law_extract"]).read_text())
    current_law_state = base_ext["baseline"]["five_year_total"]
    counties = sorted(g for g in county_q if g in params)
    cl_med = {g: c["current_law_homes_five_year"]["p50"] for g, c in inp.d["counties"].items() if c.get("current_law_homes_five_year")}
    cl_w = {g: v / sum(cl_med.values()) for g, v in cl_med.items()} if cl_med else {}
    w_tot = sum(county_q[g]["p50"] for g in counties)
    # D-545: a scenario that adds no homes in any county (a state with no station-area homes, for the transit-oriented
    # benchmark) gets zero weights, so every figure is zero rather than an error
    weights = {g: county_q[g]["p50"] / w_tot for g in counties} if w_tot else {g: 0.0 for g in counties}
    weight_basis = "p50"
    if not w_tot and any(v for k, v in state_q.items() if k != "quantiles" and isinstance(v, (int, float))):
        # D-545: every county median is zero but the state's upper range is not (Vermont's transit-oriented benchmark:
        # a P90 of one home); the homes are shared by the counties' P90s instead, and the scenario says so
        w90 = sum(county_q[g]["p90"] for g in counties)
        if not w90:
            raise ValueError(f"{spec['key']}: the state adds homes but no county range does, so the homes cannot be shared by county")
        weights, weight_basis = {g: county_q[g]["p90"] / w90 for g in counties}, "p90"

    def fee_given_up(acc: dict, cl_homes: float, g: str | None = None, i: int | None = None) -> None:
        if fee_cut:
            acc["one_time"]["municipality"]["fees_given_up_on_current_law_homes"] = -saving_of(fee_cut, params, g, i) * cl_homes

    # statewide: the main reading and each sensitivity, on the same homes and parameter draws
    mixes = {g: mix_for(spec, inp, g, ext) for g in counties}
    reform = spec["key"] != "current_law"
    # D-356: the new-resident share applies to reform-added homes only (pipeline/fiscal_assumptions.yaml applies_to);
    # current-law homes are counted gross
    base = {} if reform else {"attribution": "gross"}
    readings = {"main": base, **{k: {**base, **v[0]} for k, v in SENSITIVITIES.items()}}
    u = stratified(n, rng("homes", fips, spec["key"], "state"))
    fq, clq = quantile_fn(state_q), quantile_fn(current_law_state)
    r_draws: dict = {k: [] for k in readings}
    s_homes = []
    for i in range(n):
        h = fq(u[i])
        for name, opts in readings.items():
            acc = zero()
            for g in counties:
                if weights[g] > 0:
                    scale_add(acc, per_home(inp, g, params[g][i], mixes[g], spec["fee"], fee_cut, opts), h * weights[g])
            if fee_cut and fee_cut.get("per_county"):  # current-law homes shared by the counties' current-law medians
                acc["one_time"]["municipality"]["fees_given_up_on_current_law_homes"] = -sum(saving_of(fee_cut, params, g, i) * clq(u[i]) * cl_w.get(g, 0.0) for g in counties)
            else:
                fee_given_up(acc, clq(u[i]))
            r_draws[name].append(acc)
        s_homes.append(h)
    s_draws = r_draws["main"]
    sens = {k: {"label": SENSITIVITIES[k][1], "changes": SENSITIVITIES[k][0], **summarise_reading(r_draws[k])} for k in SENSITIVITIES}
    by_attr = {"default": "net_new" if reform else "gross",
               "net_new": summarise_reading(r_draws["main"]) if reform else "not applied: current-law homes are not reform-added homes, so every resident is counted (gross)",
               "gross": {**summarise_reading(r_draws["gross_attribution"]), "annual_net_at_build_out": gross_net_by_level(r_draws["gross_attribution"])},
               "note": "the net-new reading counts the assumed share of residents and pupils new to the county; the gross reading counts all of them and bounds costs from above"}
    basis = {"default (net-new for reforms, gross for current law; average cost)": "main", "gross, average cost": "gross_attribution", "net-new, marginal cost": "marginal_cost", "gross, marginal cost": "gross_marginal"}
    rng_out = {}
    for lv in LEVELS:
        per = {lab: summarise_reading(r_draws[k])["annual_costs_at_build_out"][lv] for lab, k in basis.items()}
        rng_out[lv] = {"costs_by_reading": per, "lowest_p10": min(v["p10"] for v in per.values()), "highest_p90": max(v["p90"] for v in per.values()),
                       "revenue_note": "revenue depends on attribution and cost basis only through the per-resident other revenue, which moves with the same new residents"}
    out = {"key": spec["key"], "label": spec["label"], "homes_source": {"file": spec["extract"], "pointer": spec["homes"], "county_pointer": spec["counties"]
           or "validation/fiscal/inputs_<fips>.json /counties/<geoid>/current_law_homes_five_year", "run_id": canonical(ext.get("run_id") or ext["run"]["run_id"]),
           "note": "homes drawn from the run's stored quantiles (the published runs keep quantiles, not their draws)",
           **({"county_shares": "every county median is zero, so the homes are shared by the counties' P90s"} if weight_basis == "p90" else {})},
           "home_mix": {"rule": spec["mix"], "statewide": {k: round(v, 4) for k, v in mix_for(spec, inp, None, ext).items()}},
           "fee_treatment": spec["fee"], **({"fee_benchmark": fee_cut} if fee_cut else {}), **({"bill_definition": spec["bill_definition"]} if spec.get("bill_definition") else {}),
           "state": {**summarise(s_draws, s_homes, detail=True), "by_attribution": by_attr, "sensitivities": sens,
                     "costs_range_across_attribution_and_cost_basis": rng_out},
           "counties": {}}
    cl_county = {g: c["current_law_homes_five_year"] for g, c in inp.d["counties"].items() if c.get("current_law_homes_five_year")}
    for g in counties:
        u = stratified(n, rng("homes", fips, spec["key"], g))
        fq = quantile_fn(county_q[g])
        clq = quantile_fn(cl_county[g]) if g in cl_county else None
        mix = mixes[g]
        draws, gdraws, homes = [], [], []
        for i in range(n):
            h = fq(u[i])
            for opts, sink in ((base, draws), ({"attribution": "gross"}, gdraws)):
                acc = zero()
                scale_add(acc, per_home(inp, g, params[g][i], mix, spec["fee"], fee_cut, opts), h)
                if clq:
                    fee_given_up(acc, clq(u[i]), g, i)
                sink.append(acc)
            homes.append(h)
        g_read = summarise_reading(gdraws)
        out["counties"][g] = {"name": inp.d["counties"][g]["name"], **summarise(draws, homes, detail=False),
                              "gross_reading": {**{k: g_read[k] for k in ("annual_revenue_at_build_out", "annual_costs_at_build_out")},
                                                          "annual_net_at_build_out": gross_net_by_level(gdraws)}}
    if parts:
        db = district_block(inp, spec, params, n, mixes, fee_cut, base, parts)
        if db:
            out["districts"] = db
    return out


# ------------------------------------------------------------------------------------------------------ parameters
def parameter_table(inp: Inputs) -> list[dict]:
    d = inp.d
    rows = []
    for k, r in (inp.rates or {}).items():
        rows.append({"id": k, "label": r["label"], "value": r["value"] if r.get("value") is not None else {x: r[x] for x in ("brackets", "standard_deduction", "exemption") if x in r},
                     "source": r["source"], "citation": r.get("citation"), **({"note": r["note"]} if r.get("note") else {}),
                     **({"why": r["why_estimated"]} if r.get("why_estimated") else {}), **({"income_basis": r["income_basis"]} if r.get("income_basis") else {})})
    for k, r in inp.levies_none.items():  # D-416: a tax the state levies none of, from the statute text
        rows.append({"id": k, "label": "measured", "value": "levies none", "source": r["source"], "citation": r["citation"], "why": r["why"]})
    for g, r in inp.local_sales.items():
        rows.append({"id": f"local_sales_tax_{g}", "label": r["label"], "value": r["value"], "level": r["level"], "source": r["source"]})
    if inp.rtt_split:
        rows.append({"id": "local_transfer_tax_split", "label": inp.rtt_split["label"], "value": {k: inp.rtt_split[k] for k in ("municipality", "school_district")}, "why": inp.rtt_split["why"]})
    pums = inp.pums or {}
    for k in ("sf", "mm", "mf", "adu_proxy"):
        if k in pums:
            lab = "estimated" if k == "adu_proxy" else "measured"
            for f in ("persons_per_home", "pupils_per_home"):
                rows.append({"id": f"{f}_{k}", "label": lab, "range": "normal, estimate and replicate-weight standard error", **pums[k][f], "source": "fiscal_acs_pums",
                             **({"why": "ACS has no ADU code: homes of one bedroom or fewer in buildings of 1 to 4 homes stand in"} if k == "adu_proxy" else {})})
    if "owner_turnover_per_year" in pums:
        rows.append({"id": "owner_turnover_per_year", "label": "measured", **pums["owner_turnover_per_year"], "source": "fiscal_acs_pums",
                     "note": "share of owner homes whose householder moved in within 12 months; used for rental buildings too (assumed: no open sales-rate series for rental buildings)"})
    for k, e in (inp.econ or {}).items():
        if isinstance(e, dict):
            rows.append({"id": f"materials_share_{k}", "label": "measured", "range": e["materials_share"], "naics": e["naics"], "source": "census_econ_census_construction (2022 Economic Census)"})
            rows.append({"id": f"construction_wage_share_{k}", "label": "measured", "range": e["wage_share"], "naics": e["naics"], "source": "census_econ_census_construction (2022 Economic Census)"})
    for k, p in d["adu_cost"].items():
        rows.append({"id": k, "label": {"sourced": "measured", "derived": "estimated", "judgment": "assumed"}.get(p["evidence"], "assumed"), "value": p["value"],
                     "distribution": p["distribution"], "source": p["source"] + " (the model's own assumption, read unchanged)"})
    for k, a in inp.assumptions["parameters"].items():
        rows.append({"id": k, "label": a["label"], "distribution": a["distribution"], "applies_to": a["applies_to"], "why": " ".join(a["why"].split()),
                     "source": "pipeline/fiscal_assumptions.yaml"})
    if "movers_into_homes_built_2020_on_from_another_state" in pums:
        rows.append({"id": "movers_into_homes_built_2020_on_from_another_state", "label": "measured", **pums["movers_into_homes_built_2020_on_from_another_state"],
                     "source": "fiscal_acs_pums", "note": "reference point for new_resident_share_state (first link of the chain only)"})
    for k in ("sf", "mm", "mf", "adu_proxy"):
        if k in pums and "vacant_share" in pums[k]:
            rows.append({"id": f"vacant_share_{k}", "label": "measured", **pums[k]["vacant_share"], "source": "fiscal_acs_pums", "note": "occupancy sensitivity only"})
    if "renter_turnover_per_year" in pums:
        rows.append({"id": "renter_turnover_per_year", "label": "measured", **pums["renter_turnover_per_year"], "source": "fiscal_acs_pums", "note": "renter-turnover sensitivity only (an upper bound)"})
    # the per-resident and per-pupil terms actually used, residents-weighted across counties (each county's own are in the inputs file)
    used: dict = {}
    for g, c in d["counties"].items():
        t = per_unit_terms(c)
        w = (c.get("cog") or {}).get("population") or 0
        for lv, tm in t.items():
            if tm:
                for f in ("cost_aid_fixed", "other_revenue_aid_fixed", "cost_with_aid", "other_revenue_with_aid", "cost_marginal", "residential_share"):
                    if tm.get(f) is not None:
                        a = used.setdefault((lv, f), [0.0, 0.0])
                        a[0] += tm[f] * w
                        a[1] += w
    for (lv, f), (x, w) in sorted(used.items()):
        unit = "per pupil" if lv == "school_district" and f != "residential_share" else ("share" if f == "residential_share" else "per resident")
        rows.append({"id": f"{lv}_{f}", "label": "estimated", "value": round(x / w, 2) if w else None, "units": f"dollars {unit} per year" if unit != "share" else "share",
                     "basis": "residents-weighted average of the county values the calculation uses (pipeline/fiscal.py per_unit_terms)", "source": "fiscal_cog_finance_2022; fiscal_school_finance_2023; fiscal_cbp_jobs"})
    rows += [
        {"id": "county_effective_property_tax_rate", "label": "measured", "range": "normal, the run's rate with the ACS margins of B25103 and B25077", "source": "the run's value_gap/counties/*/property_tax_rate/pooled; fiscal_acs5_values"},
        {"id": "county_new_home_value", "label": "measured", "range": "normal, the run's value with the ACS margin of B25107_002" + (f"; counties without it use the widest relative margin in the state ({inp.value_rel_fallback:.4f}, estimated)" if inp.value_rel_fallback else ""),
         "source": "the run's value_gap/counties/*/market_value_new_home; fiscal_acs5_values"},
        {"id": "county_construction_value_per_home", "label": "measured", "range": f"uniform between the lowest and highest year 2020-2024 with at least {MIN_UNITS} homes; the state's years otherwise", "source": "fiscal_bps_valuation"},
        {"id": "county_fee_per_home", "label": "estimated", "range": "the run's P10, P50 and P90", "source": "the run's fee_companion_documented_fees/fee_level_by_county (E-101 pooled fee prior)"},
        {"id": "adu_fee_per_home", "label": "assumed", "value": 0, "why": "no Pennsylvania ADU fee sample; left at zero, so fee revenue leans low for ADU scenarios"},
        {"id": "county_property_tax_shares_by_level", "label": "measured", "source": "fiscal_cog_finance_2022 (item T01 by type of government)"},
        {"id": "state_yearly_costs", "label": "assumed", "value": 0, "why": "the state's school appropriation is fixed and its other services are paid by fuel taxes, registrations and residents' income and sales taxes, which are left out together (D-355)"},
        {"id": "homes_added", "label": "estimated", "source": "the published run (homes_source of each scenario)"},
    ]
    return rows


def not_available(inp: Inputs, has_parts: bool = False) -> list[str]:
    out = []
    if inp.not_read.get("_all"):
        out.append(f"State tax rates: {inp.not_read['_all']} Sales, income and transfer tax lines are left out.")
    elif not inp.rates:
        out.append("published tax rates (pipeline/fiscal_rates.yaml has no entry): sales, income and transfer tax lines left out")
    for k, r in inp.levies_none.items():
        out.append(f"{STATE_TAX_LINES[k][2]}: {r['why']}")
    for k, why in inp.not_read.items():
        if k in LOCAL_TAX_LINES:
            out.append(f"{LOCAL_TAX_LINES[k][2]}: {why}")
    if not inp.pums:
        out.append(inp.d["state"].get("pums_not_available") or "ACS PUMS: no residents, pupils or turnover figures for this state; service, school and transfer tax lines left out")
    if not inp.econ:
        out.append("Economic Census shares: materials and wage lines left out")
    no_school = sorted(g for g, c in inp.d["counties"].items() if not c.get("school"))
    if no_school:
        out.append(f"school finance missing for counties {', '.join(no_school)}: school costs left out there")
    no_cog = sorted(g for g, c in inp.d["counties"].items() if not c.get("cog"))
    if no_cog:
        out.append(f"Census of Governments missing for counties {', '.join(no_cog)}: property tax and service lines left out there")
    # D-416 (every state): a level with property tax but no recorded spending in the Census of
    # Governments has no per-resident terms, so its costs and other revenue are left out there; said so, not hidden
    for lv, name in (("county", "county government"), ("municipality", "municipal"), ("school_district", "school district")):
        gap = sorted(g for g, c in inp.d["counties"].items() if (c.get("cog") or {}).get(f"{lv}_general_spending", 0) <= 0 < (c.get("cog") or {}).get(f"{lv}_property_tax", 0))
        if gap:
            out.append(f"Census of Governments records {name} property tax but no {name} spending for counties {', '.join(gap)}: {name} costs and other revenue per resident are left out there, so that net leans high there")
    # D-545: where the Census of Governments records no school district government (schools run by the county, city or
    # state, as in Alaska, Hawaii, Maryland, Virginia and parts of New England), school spending is inside that
    # government's figures per resident, and the school district level reads zero; said so, not hidden
    dep = sorted(g for g, c in inp.d["counties"].items() if (c.get("cog") or {}) and (c["cog"].get("school_district_general_spending", 0) or 0) <= 0)
    if dep:
        where = "every county" if len(dep) == len(inp.d["counties"]) else f"counties {', '.join(dep)}"
        out.append(f"School districts: the Census of Governments records no school district government in {where} (schools there are run by the county, city or state), "
                   "so school costs and revenue are inside the county or municipal figures per resident (or not counted, where the state runs the schools) and the school district level reads zero")
    out += [
        "ADU fees: no open fee sample for ADUs (left at zero)",
        *(["Local realty transfer tax above 1 percent (home rule places): no rate by place is recorded; the 1 percent default is used. Local earned income and services taxes enter only at the county average per resident, not at each place's rate"] if inp.d.get("state_fips") == "42" else []),
        "Residents' state income, sales and fuel taxes and the state's yearly costs for them: left out together (D-355)",
        "First sale of a new home: its transfer tax is not counted (resales only)",
        "Capital costs of new school buildings, roads and water or sewer capacity beyond yearly spending: not counted",
        *([("Legislative district amounts: Washington, D.C. has no state legislature, so none are made" if inp.d.get("state_fips") == "11" else
            "Legislative district amounts: the published runs keep only the median homes per district, so no district range is made")] if not has_parts else []),
    ]
    if inp.rates and "realty_transfer_tax_state" not in inp.rates and "realty_transfer_tax_state" not in inp.levies_none:
        out.append(f"Real estate transfer tax: {inp.not_read['realty_transfer_tax_state']}" if "realty_transfer_tax_state" in inp.not_read
                   else "Real estate transfer tax: no rate is recorded for this state, so transfer tax on resales is not counted")
    return out


# D-416: the tax lines that read a published rate (rate key: level, output line, plain label)
STATE_TAX_LINES = {"sales_use_tax_state": ("state", "sales_use_tax_on_materials", "Sales and use tax on materials"),
                   "personal_income_tax": ("state", "income_tax_on_construction_wages", "Income tax on construction wages"),
                   "realty_transfer_tax_state": ("state", "realty_transfer_tax_on_resales", "Realty transfer tax on resales"),
                   "realty_transfer_tax_local": ("municipality", "realty_transfer_tax_on_resales", "Local realty transfer tax on resales"),
                   "local_income_tax": ("county", "local_income_tax_on_construction_wages", "County local income tax on construction wages"),
                   "local_sales_tax": ("county", "local_sales_tax_on_materials", "Local sales tax on materials"),
                   "local_sales_tax_city": ("municipality", "local_sales_tax_on_materials", "City sales tax on materials")}
LOCAL_TAX_LINES = {k: v for k, v in STATE_TAX_LINES.items() if v[0] != "state"}
ALSO_AT = {"local_sales_tax": ("municipality",)}  # a local sales tax line is shown for the county and the municipality


def state_tax_lines(inp: Inputs) -> dict:
    """For each tax line with no figure, keyed "<level>/<line>": "levies none" (the state levies no such tax, said so
    from a checked statute page) or "not worked out" (its rate is not read, every rate of the state when "_all"), with
    the one-line reason. Empty for a state with neither (Pennsylvania, Kansas)."""
    out = {}
    for k, (level, line, label) in STATE_TAX_LINES.items():
        if k in inp.rates or (k == "local_sales_tax" and inp.local_sales):
            continue
        for lv in (level, *ALSO_AT.get(k, ())):
            if k in inp.levies_none:
                r = inp.levies_none[k]
                out[f"{lv}/{line}"] = {"label": label, "level": lv, "status": "levies none", "why": r["why"], "source": r["source"], "citation": r["citation"]}
            elif k in inp.not_read or "_all" in inp.not_read:
                out[f"{lv}/{line}"] = {"label": label, "level": lv, "status": "not worked out", "why": inp.not_read.get(k) or inp.not_read["_all"]}
    return out


def build(fips: str, n: int = DRAWS, root: Path = ROOT, parts_dir: Path | None = None) -> dict:
    data = json.loads((root / OUT_DIR.relative_to(ROOT) / f"inputs_{fips}.json").read_text())
    inp = Inputs(data)
    specs = scenario_specs(fips, root, data)
    parts = (load_parts(parts_dir, tuple(sorted({r for r, _ in PART_RUN.values()})), fips, root) or None) if parts_dir else None
    shared = statewide_draws(inp, n)
    params = {g: county_params(inp, g, n, shared) for g in sorted(data["counties"])}
    return {
        "what": "Public revenue and service costs that the homes in each published run would bring, by level of government, statewide and by county, P10, P50 and P90 (dollars). Supporting insight: homes are the headline.",
        "decision": "D-354, revised by D-355 and D-356", "state_fips": fips, "state_name": data["state_name"], "draws": n, "seed": SEED,
        "built_by": f"uv run --frozen python -m pipeline.fiscal --state {fips}" + (f" --draws {n}" if n != DRAWS else "") + (f" --district-parts {parts_dir.relative_to(root) if parts_dir.is_relative_to(root) else parts_dir}" if parts else ""),
        "inputs": f"validation/fiscal/inputs_{fips}.json",
        "levels": {"state": "the state government", "county": "the county government", "municipality": "cities, boroughs and townships (and their authorities, for fees)",
                   "school_district": "the school districts"},
        "kinds": {"one_time_five_year": "one-time amounts over the five years, from building the homes",
                  "annual_revenue_at_build_out": "yearly revenue once the five years' homes are all lived in",
                  "annual_costs_at_build_out": "yearly costs once the five years' homes are all lived in",
                  "annual_net_by_level_at_build_out": "yearly revenue minus yearly costs, level by level; no net across levels is made",
                  "gross_reading_annual_net_at_build_out": "yearly revenue minus yearly costs in the every-occupant-counted reading, local levels only, from the same draws (by_attribution/gross for the state, gross_reading for each county); no state net, no net across levels",
                  "sum_across_levels_not_a_budget_result": "a sum across levels, stored for reference only: not a budget result",
                  "sensitivities": "statewide revenue and costs under each labelled alternative reading",
                  "costs_range_across_attribution_and_cost_basis": "statewide costs by level under gross and net-new attribution and average and marginal cost"},
        "formulas": FORMULAS, "parameters": parameter_table(inp), "not_available": not_available(inp, parts is not None), "cautions": CAUTIONS,
        **({"state_tax_lines": stl} if (stl := state_tax_lines(inp)) else {}),
        **({"tax_line_notes": tln} if (tln := {f"{STATE_TAX_LINES[k][0]}/{STATE_TAX_LINES[k][1]}": r["screen_note"] for k, r in inp.rates.items() if r.get("screen_note") and k in STATE_TAX_LINES}) else {}),
        "crosscheck_school_millage": crosscheck(data),
        "closure": closure(inp),
        "default_reading": "net-new for reform-added homes (gross for current-law homes), average cost, aid not counted where the state treats it as fixed, full district cost per pupil; the gross reading is stored beside it (by_attribution, and gross_reading for each county)",
        **({"district_parts": f"--district-parts (D-402): {DISTRICT_LABEL}"} if parts else {}),
        "scenarios": {s["key"]: run_scenario(inp, s, params, n, root, parts) for s in specs},
        **({"scenarios_not_available": na} if (na := scenarios_not_available(fips, root)) else {}),
    }


def closure(inp: Inputs) -> dict:
    """Consistency check, not validation: it confirms that revenue and costs are assembled on one basis for the average
    existing home, and it cannot detect errors in aid, in attribution (who is new) or in average versus marginal cost.
    For each county and local level, with aid at its average on both sides (existing homes do receive aid): revenue =
    ACS median real estate taxes (B25103) times the level's share of property tax (for the municipality, plus the
    transfer tax on the median value B25077 at the owner turnover rate), plus other revenue with aid per resident times
    persons per home (all homes; schools: per pupil times pupils per home); cost = cost with aid per resident (or per
    pupil, residential share 1) times the same persons (or pupils). Two forms: gap over all revenue (tested against the
    tolerance in pipeline/fiscal_assumptions.yaml) and gap over property tax (reported, no pass or fail). Statewide
    gaps are weighted by residents."""
    tol = inp.assumptions["closure"]["tolerance"]
    pums = inp.pums or {}
    allh = pums.get("all_homes")
    q = (pums.get("owner_turnover_per_year") or {}).get("est")
    rtt_l = inp.rate("realty_transfer_tax_local")
    out = {"what": "consistency check of the average existing home (not validation)", "method": " ".join(closure.__doc__.split()), "tolerance_all_revenue_form": tol, "levels": {}}
    if not allh:
        out["not_available"] = "ACS PUMS has no file for this state"
        return out
    rows: dict = {lv: [] for lv in LOCAL}
    for g, c in sorted(inp.d["counties"].items()):
        cg = c.get("cog") or {}
        tax = (c["acs"].get("b25103") or {}).get("est")
        ptot = sum(cg.get(f"{lv}_property_tax", 0) for lv in rows)
        nc = per_unit_terms(c)
        if not tax or not ptot:
            continue
        for lv in rows:
            if not nc.get(lv) or not cg.get(f"{lv}_general_spending"):
                continue
            prop = tax * cg.get(f"{lv}_property_tax", 0) / ptot
            if lv == "municipality" and rtt_l is not None and q is not None and inp.rtt_split and (c["acs"].get("b25077") or {}).get("est"):
                prop += c["acs"]["b25077"]["est"] * q * rtt_l * inp.rtt_split["municipality"]
            per = allh["pupils_per_home"]["est"] if lv == "school_district" else allh["persons_per_home"]["est"]
            rev = prop + nc[lv]["other_revenue_with_aid"] * per
            cost = nc[lv]["cost_with_aid"] * per
            if rev > 0 and prop > 0:
                rows[lv].append((g, (rev - cost) / rev, (rev - cost) / prop, cg.get("population") or 0, round(rev), round(prop), round(cost)))
    for lv, r in rows.items():
        if not r:
            out["levels"][lv] = None
            continue
        w = sum(x[3] for x in r)

        def stats(i):
            gs = sorted(x[i] for x in r)
            k = lambda p: gs[min(len(gs) - 1, int(p * (len(gs) - 1) + 0.5))]  # noqa: E731
            return {"statewide_gap_weighted_by_residents": round(sum(x[i] * x[3] for x in r) / w, 4), "county_gap_p10": round(k(0.1), 4),
                    "county_gap_p50": round(k(0.5), 4), "county_gap_p90": round(k(0.9), 4)}
        a_form, p_form = stats(1), stats(2)
        out["levels"][lv] = {"counties": len(r), "gap_over_all_revenue": {**a_form, "within_tolerance": abs(a_form["statewide_gap_weighted_by_residents"]) <= tol},
                             "gap_over_property_tax": {**p_form, "note": "reported only, no pass or fail"},
                             "by_county": {x[0]: {"gap_over_all_revenue": round(x[1], 4), "gap_over_property_tax": round(x[2], 4), "revenue_per_home": x[4],
                                                  "property_tax_per_home": x[5], "cost_per_home": x[6]} for x in r}}
    return out


def crosscheck(data: dict) -> dict | None:
    cc = data.get("crosscheck_school_millage")
    if not cc:
        return None
    rows = {}
    for g, c in cc["counties"].items():
        cty = data["counties"].get(g)
        cg = (cty or {}).get("cog") or {}
        tot = sum(cg.get(f"{lv}_property_tax", 0) for lv in ("county", "municipality", "school_district"))
        if not cty or not tot:
            continue
        used = cty["property_tax_rate"] * cg.get("school_district_property_tax", 0) / tot
        rows[g] = {"school_rate_used": round(used, 6), "school_rate_from_mills": c["median_school_rate_on_market_value"], "ratio_used_to_mills": round(used / c["median_school_rate_on_market_value"], 3)}
    ratios = sorted(r["ratio_used_to_mills"] for r in rows.values())
    return {"what": cc["what"], "counties": rows, "median_ratio": ratios[len(ratios) // 2] if ratios else None, "counties_compared": len(rows)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="42")
    ap.add_argument("--draws", type=int, default=DRAWS)
    ap.add_argument("--district-parts", type=Path, default=None, help="D-402: folder of <run>/district_parts_<fips>.json and .f32 (GLASSBOX_DISTRICT_PART_DRAWS; pipeline/fiscal_parts.py makes them for every state)")
    a = ap.parse_args()
    check_not_sealed(a.state)
    out = split_districts(build(a.state, a.draws, parts_dir=a.district_parts), a.state)
    if not out["scenarios"]:
        print(f"fiscal: no published runs for state {a.state}", file=sys.stderr)
        return 1
    p = OUT_DIR / f"fiscal_{a.state}.json"
    text = json.dumps(out, indent=1, sort_keys=True) + "\n"
    if len(text.encode()) > 4_900_000:  # D-545: the Rules Gate keeps committed files under 5 MB (Texas, 254 counties): same JSON, no indent
        text = json.dumps(out, separators=(",", ":"), sort_keys=True) + "\n"
    p.write_text(text)
    print(f"wrote {p.relative_to(ROOT)} ({p.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
