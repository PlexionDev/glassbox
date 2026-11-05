"""docs/COST-GAP-2-4.md, generated (D-314): the 2-4 unit cost gap by Pennsylvania county. DISCLOSED ANALYSIS, NOT A
VALIDATED FORECAST; ILLUSTRATIVE.

What:   Writes the whole document from validation/builder_econ/cost_gap_pa.json (tools/cost_gap_pa.ts),
        validation/builder_econ/cost_gap_benchmarks.json (pipeline/cost_gap_benchmarks.py) and
        validation/builder_econ/g0_after_r3_d311.json. Every number is an R14 anchor (tools/brief_check.py); template text
        holds no digit. Neutral wording: the closing figures are illustrative arithmetic, not recommendations.
Usage:  uv run --frozen python -m pipeline.cost_gap_doc            # write the document
        uv run --frozen python -m pipeline.cost_gap_doc --check    # exit 1 if it is out of date (tested)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pipeline.briefs import Ctx, Lit, Src, inline_md

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs/COST-GAP-2-4.md"
SOURCES = {"cg": "validation/builder_econ/cost_gap_pa.json", "bm": "validation/builder_econ/cost_gap_benchmarks.json",
           "g0": "validation/builder_econ/g0_after_r3_d311.json"}
LABEL = "Disclosed analysis, not a validated forecast; illustrative."


def md(segs, cell: bool = False) -> str:
    return inline_md(segs, "cost_gap_doc", cell)


def render() -> str:
    c = Ctx({k: Src(k, v, json.loads((ROOT / v).read_text())) for k, v in SOURCES.items()})
    cg = c.s["cg"].data
    M = "/median_county/"
    n = lambda p, rule="int", **k: c.n("cg", p, rule, **k)  # noqa: E731
    pct = lambda p, dp=1: c.n("cg", p, "pct", dp=dp)  # noqa: E731
    usd = lambda p: ["$", n(p)]  # noqa: E731
    out = [f"<!-- glassbox-sources: {json.dumps(SOURCES)} -->",
           "# COST-GAP-2-4.md: what a new 2 to 4 unit building costs, earns and needs, by Pennsylvania county", "",
           f"**{LABEL}** " + md(["Status and rulings: ", Lit("ref", "D-314"), " (Paul, verbatim, in docs/DECISIONS.md). The figures come from the "
                                "next-version builder layer as it stands after ", Lit("ref", "D-311"), ", unchanged. That layer failed its pre-registered reality "
                                "check (Model and Assumptions ", Lit("ref", "limit 69"), "), so nothing here is a validated forecast; ", Lit("ref", "model-freeze-3"),
                                " and the published results do not read it."]), "",
           "## Bottom line", "",
           "- " + md(["In the median covered county, a new fourplex built for rent by a professional developer costs about $", n(M + "fourplex_cost_per_home"), " per home (", Lit("quantile", "P10"), " $",
                      n(M + "fourplex_cost_p10"), " to ", Lit("quantile", "P90"), " $", n(M + "fourplex_cost_p90"), "), earns a new-unit rent of about $",
                      n(M + "rent"), " a month per home ($", n(M + "rent_p10"), " to $", n(M + "rent_p90"), "), and yields ", pct(M + "noi_yield_on_cost"),
                      " on cost against a required ", pct(M + "required_yield"), " (", pct(M + "required_yield_low"), " to ", pct(M + "required_yield_high"), ")."]),
           "- " + md(["The gap: rents would need to be about ", n(M + "gap_rent_multiple", "dp2", dp=2), " times the county's median gross rent (",
                      n(M + "gap_rent_multiple_low_yield", "dp2", dp=2), " to ", n(M + "gap_rent_multiple_high_yield", "dp2", dp=2),
                      " across the required-yield range), or about $", n(M + "shortfall"), " per home up front ($", n(M + "shortfall_low_yield"), " to $",
                      n(M + "shortfall_high_yield"), "). Other builder types need less (the reality check's best type per county is in Model and Assumptions ",
                      Lit("ref", "limit 69"), ")."]),
           "- " + md(["For-sale and self-performing builders carry most feasible cases in the reality check: condominium sales alone clear in ",
                      c.n("g0", "/g0/pa_built_clearing_when_one_input_moves/sales_only", "int"), " of the counties with ", Lit("lim", "2-4"),
                      " unit permits, rentals alone in ", c.n("g0", "/g0/pa_built_clearing_when_one_input_moves/rentals_only", "int"),
                      "; self-performing builders clear in ", c.n("g0", "/g0/pa_cleared_by_type/self_performing", "int"), "."]),
           "- " + md(["Illustrative closing arithmetic for the median county: a full fee waiver closes about ", pct(M + "share_fee_waiver", 0),
                      " of the per-home gap, a ten-year full property-tax abatement about ", pct(M + "share_10y_abatement", 0), " and a thirty-year one about ",
                      pct(M + "share_30y_abatement", 0), "; the remainder would need an up-front amount per home of the size above."]), "",
           "## Coverage", "",
           md(["Covered: ", n("/counties_covered"), " of Pennsylvania's ", n("/counties_in_state"), " counties. Left out: the locked demand counties, held out of "
               "all tuning (", Lit("ref", "D-057"), "): "]) + ", ".join(md([c.text("cg", f"/locked_demand_left_out/{i}/county")]) for i in range(len(cg["locked_demand_left_out"])))
           + md([". Counties with no derived new-unit inputs: "]) + (", ".join(md([c.text("cg", f"/missing_inputs/{i}/geoid")]) for i in range(len(cg["missing_inputs"]))) or "none") + ".", "",
           "## What is compared", "",
           "- " + md(["Product: ", c.text("cg", "/measure"), ". The duplex is in validation/builder_econ/cost_gap_pa.json beside it."]),
           "- " + md(["Cost per home: BPS permit valuation per home by structure type (county, the three latest years, shrunk to the state), times a hard-cost "
                      "factor of ", n("/terms_central/hard_cost_vs_valuation/low", "dp2", dp=2), " to ", n("/terms_central/hard_cost_vs_valuation/high", "dp2", dp=2),
                      "; soft cost ", pct("/terms_central/soft_cost_share"), " of hard cost; ", n("/terms_central/parking_spaces_per_home", "dp1"),
                      " parking spaces per home at $", n("/terms_central/parking_cost_per_space"), " a space (BAE Urban Economics for the Portland Housing Bureau, and the parking evidence review ", Lit("ref", "validation/evidence/k02_parking_cost.json"),
                      "); the pooled county fee (", Lit("ref", "E-101"),
                      "); FHFA land value, with ", pct("/terms_central/land_surplus_share", 0), " of the multi-unit land surplus."]),
           "- " + md(["Rent and value: ACS ", Lit("ref", "B25111"), " and ", Lit("ref", "B25107"), " new-construction premiums on the county median, aged along the state's year-built gradient (",
                      n("/terms_central/rent_age_gradient", "sig2"), " a year in logs; ", Lit("ref", "D-311"), "); condominium units at the county's new "
                      "single-family value-to-valuation ratio (judgment)."]),
           "- " + md(["Required yield: the approved hurdle, the ten-year Treasury (", pct("/treasury_10y", 2), ") plus the ", Lit("lim", "2-4"), " premium of ",
                      pct("/terms_central/premium_2_4/central", 2), " (judgment range ", pct("/terms_central/premium_2_4/low", 2), " to ",
                      pct("/terms_central/premium_2_4/high", 2), "; ", Lit("ref", "docs/TURBO-T1-RANGES.md"), "). Operating cost and vacancy take ",
                      pct("/terms_central/opex_vacancy_share", 0), " of rent."]),
           "- " + md(["The gap as a rent multiple: the multiple of the county's median gross rent at which the developer's return reaches the hurdle. As dollars: "
                      "the amount per home, paid at the start, that brings the net present value at the hurdle to zero."]), "",
           "## Where the benchmarks agree and disagree", "",
           "- " + md(["Operating cost: the Rental Housing Finance Survey (", c.n("bm", "/rhfs_2021_2_4_units/properties", "int"), " small rental properties, "
                      "national) puts operating cost excluding property tax at a median of ", c.n("bm", "/rhfs_2021_2_4_units/opex_excl_tax_share_of_rent", "pct", dp=0),
                      " of rent; the layer's ", pct("/terms_central/opex_vacancy_share", 0), " also covers vacancy and the reference property tax, so they are "
                      "consistent rather than in conflict."]),
           "- " + md(["Required yield: the same survey's income before property tax over market value has a median of ",
                      c.n("bm", "/rhfs_2021_2_4_units/income_before_tax_over_market_value", "pct", dp=1),
                      ", an existing-stock figure; the development hurdle above it adds construction and lease-up risk (weak evidence either way)."]),
           "- " + md(["Cost: BPS valuation per square foot in Allegheny is ", c.n("bm", "/bps_vs_soc_northeast/allegheny/at_2265_sqft_vs_median", "dp2", dp=2),
                      " of the Survey of Construction's Northeast median contract price, and in York ", c.n("bm", "/bps_vs_soc_northeast/york/at_2569_sqft_vs_average", "dp2", dp=2),
                      " to ", c.n("bm", "/bps_vs_soc_northeast/york/at_2265_sqft_vs_median", "dp2", dp=2), " (validation/cost_floor_check.json), so costs taken from "
                      "valuations, if anything, run low: the gap would be wider, not narrower."]),
           "- " + md(["Owner-occupant financing: HMDA shows a median loan-to-value of ", c.n("bm", "/hmda_pa_owner_occupied_2_4/years/2024/median_cltv", "dp1"),
                      " percent on Pennsylvania owner-occupied ", Lit("lim", "2-4"), " unit purchase loans in the latest year, consistent with the FHA minimum cash "
                      "investment the layer applies."]), "",
           "## Two disclosed corrections, as sensitivities only", "",
           md([LABEL.split(";")[0], ". Neither is in the central figures (", Lit("ref", "D-314"), ")."]), "",
           "- " + md(["No rent aging on the yield basis: the median rent multiple falls to ", n(M + "rule1_gap_rent_multiple", "dp2", dp=2), " and the per-home "
                      "amount to $", n(M + "rule1_shortfall"), "."]),
           "- " + md(["Owner-occupant share by buildings, with no second qualifying factor: the median owner-occupant share would be ",
                      n(M + "rule2_owner_share_by_buildings", "dp2", dp=2), " instead of ", n(M + "rule2_owner_share_as_run", "dp2", dp=2),
                      " (about ", n("/units_per_2_4_building_pa_recent", "dp1"), " homes per ", Lit("lim", "2-4"), " unit building, recent Pennsylvania permits)."]), "",
           "## Closing the gap (illustrative)", "",
           md(["How the gap could anchor the options shown to increase likely homes. These are illustrative arithmetic on the reference product, not "
               "recommendations and not validated effects: each figure is the share of the per-home gap that one measure, on its own, would close at the "
               "central values. A full property-tax abatement closes the whole gap within thirty years in ",
               n("/counties_closed_by_full_abatement_within_30_years"), " covered county; in the others, an up-front amount per home of the size shown "
               "would be needed on top of any abatement or fee change."]), "",
           "| County | Cost per home | Range | New rent a month | Required yield | Rent multiple | Range | Gap per home | Range | Fee waiver closes | Ten-year abatement closes |",
           "|---|---|---|---|---|---|---|---|---|---|---|"]
    for i in range(len(cg["counties"])):
        b = f"/counties/{i}/fourplex"
        cell = lambda segs: md(segs, cell=True)  # noqa: E731
        rm = cg["counties"][i]["fourplex"]["gap_rent_multiple"]
        row = [cell([c.text("cg", f"/counties/{i}/county")]),
               cell(["$", n(b + "/cost_per_home_central/total")]),
               cell(["$", n(b + "/cost_per_home_range/p10"), " to $", n(b + "/cost_per_home_range/p90")]),
               cell(["$", n(b + "/rent_per_home_month/central")]),
               cell([pct(b + "/required_yield/central")]),
               cell([n(b + "/gap_rent_multiple/central", "dp2", dp=2)] if rm["central"] is not None else ["none found"]),
               cell([n(b + "/gap_rent_multiple/at_low_yield", "dp2", dp=2), " to ", n(b + "/gap_rent_multiple/at_high_yield", "dp2", dp=2)]
                    if rm["at_low_yield"] is not None and rm["at_high_yield"] is not None else ["not found"]),
               cell(["$", n(b + "/gap_value_shortfall_per_home/central")]),
               cell(["$", n(b + "/gap_value_shortfall_per_home/at_low_yield"), " to $", n(b + "/gap_value_shortfall_per_home/at_high_yield")]),
               cell([c.n("cg", b + "/closing_illustrative/share_closed_by_full_fee_waiver", "pct", dp=0)]
                    if cg["counties"][i]["fourplex"]["closing_illustrative"]["share_closed_by_full_fee_waiver"] is not None else ["no gap"]),
               cell([c.n("cg", b + "/closing_illustrative/share_closed_by_10_year_full_abatement", "pct", dp=0)]
                    if cg["counties"][i]["fourplex"]["closing_illustrative"]["share_closed_by_10_year_full_abatement"] is not None else ["no gap"])]
        out.append("| " + " | ".join(row) + " |")
    out += ["", "## How the place and economic studies would show it (proposal, specification only)", "",
            "- " + md(["Place study (docs/GENERATORS-SPEC.md): one panel per county, titled as illustrative, showing the cost stack per home, the new-unit rent, the "
                       "required yield and the gap, each with its range, and beside it the share of the gap a fee change, a property-tax abatement or an "
                       "up-front amount per home would close. It carries the label above and a link to Model and Assumptions ", Lit("ref", "limit 69"), "."]),
            "- " + md(["Economic study: the same figures summed over a reform's reached lots would be shown as an illustrative cost of closing the gap, never "
                       "as homes added, and never inside a forecast or a baseline. No generator code is written now (", Lit("ref", "D-314"), ")."]),
            "- " + md(["Any future use of the builder layer for estimates needs a re-specified test registered fresh (", Lit("ref", "D-314"), ")."]), ""]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = render()
    if a.check:
        if DOC.read_text() != text:
            print("docs/COST-GAP-2-4.md is out of date: run uv run --frozen python -m pipeline.cost_gap_doc")
            return 1
        return 0
    DOC.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
