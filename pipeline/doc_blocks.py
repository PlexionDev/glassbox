"""Generated blocks in the hand-written deliverables (D-228): every number an R14 anchor into a committed record.

What:   Rewrites the blocks between `<!-- gen:<name> start -->` and `<!-- gen:<name> end -->` in
        docs/MODEL_ASSUMPTIONS_OVERVIEW.md and docs/MODEL_AND_ASSUMPTIONS.md:
          overview_humming   section 7.5: the eight humming criteria and their status (validation/humming.json);
          overview_range     the range-honesty bullet: origin-safe county and state 80% coverage, and the groups that
                             fall short (counties with under 20 homes, urban counties; D-207 breakdowns);
          overview_read      the "how to read the ranges" sentence's coverage figure;
          overview_sobol     the parking and fee Sobol table (validation/sensitivity_sobol.json), naming its
                             configuration and flagging a panel whose total-order index exceeds 1 (not converged);
          overview_run_id_*  each run ID the Overview quotes (pa, nh, the three bills, levers), from its run file (D-234);
          overview_run_figures (a pass, not a marked block; D-270): every number the Overview anchors to a published run
                             file (pa, nh, the three bills, levers), rewritten from that run with its anchor's own rule,
                             so a figure typed by hand cannot go stale when the runs are remade;
          ma_retrocasts      the retrocast summary (validation/calibration_card.json): every scored case, inside or
                             outside its 80% range, and the ratio of the central estimate to the outcome;
          ma_builder_g0      limit 69 (D-312): the builder-economics rebuild's failed reality check (E-184 gate G0), the
                             withdrawn earlier result and why (D-311), the hidden builder view, E-184 and E-186 held
                             (validation/builder_econ/g0_after_r3_d311.json, g0_after_r3.json);
          e188_*             D-332: the E-188 (freeze-4) confirmation result, scored once (FAIL; production stays at freeze-3),
                             every figure read from validation/accuracy/e188_result.json: ma_e188 (limit 71 in
                             docs/MODEL_AND_ASSUMPTIONS.md), e188_registration (docs/FREEZE-4-REGISTRATION.md section 9),
                             e188_implementation (docs/FREEZE-4-IMPLEMENTATION.md section 10), e188_disclosures
                             (docs/DISCLOSURES.md), e188_weakness (docs/WEAKNESSES.md W10);
          ma_terms_limit     limit 67 (D-302, D-334): the Pennsylvania truth rows whose terms never cleared, removed by
                             D-334: each row's terms (paraphrased), its freeze-3 role, any Part C ruling on its county
                             (D-304, from validation/accuracy/partC_coverage_audit.json) and the removal's effect on the fit
                             (validation/accuracy/truth_terms_review.json);
          parta_terms        the same limitation in docs/ACCURACY-PARTA-REGISTRATION.md;
          v2_truth_terms     the truth-set item in docs/MODEL-V2-SPEC.md (Status and future work), applied by D-334: the
                             rows removed and the validation flag;
          card_known_terms   (a JSON record, not a marked block) validation/calibration_card.json known_terms_problems,
                             written from the same review file.
Why:    Red-team triage of freeze candidate 1: typed figures in these documents had gone stale. Generated text cannot.
Usage:  uv run --frozen python -m pipeline.doc_blocks          # rewrite the blocks
        uv run --frozen python -m pipeline.doc_blocks --check  # exit 1 if any block is out of date (make test runs it)
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

from pipeline.briefs import Ctx, Lit, Src, inline_md, mm_sensitivity

ROOT = Path(__file__).resolve().parent.parent
OVERVIEW = ROOT / "docs/MODEL_ASSUMPTIONS_OVERVIEW.md"
MA = ROOT / "docs/MODEL_AND_ASSUMPTIONS.md"
PARTA = ROOT / "docs/ACCURACY-PARTA-REGISTRATION.md"
V2SPEC = ROOT / "docs/MODEL-V2-SPEC.md"
F4REG = ROOT / "docs/FREEZE-4-REGISTRATION.md"
F4IMP = ROOT / "docs/FREEZE-4-IMPLEMENTATION.md"
DISCLOSURES = ROOT / "docs/DISCLOSURES.md"
WEAKNESSES = ROOT / "docs/WEAKNESSES.md"
CARD = ROOT / "validation/calibration_card.json"
SOURCES = {"hum": "validation/humming.json", "card": "validation/calibration_card.json", "sobol": "validation/sensitivity_sobol.json",
           # D-234: the published runs whose IDs the Overview quotes (remade by make freeze-regenerate)
           "run": "docs/generated/runs/pa.json", "nh": "docs/generated/runs/nh.json", "hb2186": "docs/generated/runs/pa_hb2186.json",
           "sb1346": "docs/generated/runs/pa_sb1346.json", "hb2185": "docs/generated/runs/pa_hb2185.json", "levers": "docs/generated/runs/pa_levers.json",
           "rev1": "validation/revision1/sensitivity.json",  # D-287: the Census-basis sensitivity note
           "terms": "validation/accuracy/truth_terms_review.json",  # D-302: the known terms limitation (limit 67)
           # D-312: the builder-economics reality check (limit 69): the G0 rerun under D-311 and the withdrawn D-309 run
           "g0": "validation/builder_econ/g0_after_r3_d311.json", "g0old": "validation/builder_econ/g0_after_r3.json",
           "diag": "validation/builder_econ/diagnosis_ranking.json",  # D-314: finding (c), diagnostic, development data, not a test
           "e188": "validation/accuracy/e188_result.json",
           "d336": "validation/d336/diagnostic.json"}  # D-336: the ranges-only arm on the spent E-188 rows (diagnostic, not a test)  # D-332: the E-188 confirmation result, scored once (never edited)
CASE_NAMES = {"ca_adu_2017": "California ADU laws", "mpls_2040_2019": "Minneapolis's citywide plan (three homes and parking)",
              "nh_adu_2017": "New Hampshire ADU law", "portland_rip_2020": "Portland Residential Infill Project",
              "houston_lot_size_2013": "Houston minimum lot size", "austin_home_2023": "Austin HOME"}
SOBOL_LABELS = {"yield_dispersion": "spread of project returns", "parking_cost_per_space": "cost per parking space",
                "parking_spaces_required_per_unit": "spaces required today", "parking_share_dropped": "share of spaces dropped",
                "share_penciling_now": "share of projects that pay today", "land_share_of_cost": "land share of cost",
                "soft_cost_share": "soft-cost share", "yield_dispersion_shape": "shape of σ's range", "baseline_future": "baseline future"}


def ctx() -> Ctx:
    return Ctx({k: Src(k, v, json.loads((ROOT / v).read_text())) for k, v in SOURCES.items()})


def md(segs, cell: bool = False) -> str:
    return inline_md(segs, "doc_blocks", cell)


def pct(c: Ctx, src: str, p: str) -> list:
    return [c.n(src, p, "pct", dp=1)]


def crit(c: Ctx, cid: int) -> str:
    """Pointer to humming criterion `cid`, looked up by id (not by position)."""
    return f"/criteria/{next(j for j, x in enumerate(c.s['hum'].v('/criteria')) if x['id'] == cid)}"


def overview_humming(c: Ctx) -> str:
    crits = c.s["hum"].v("/criteria")
    head = md(["The project's eight \"humming\" criteria, generated by ", Lit("ref", "make humming"), " from committed outputs "
               "(docs/HUMMING.md; validation/humming.json): ", c.n("hum", "/summary/met", "int"), " met, ",
               c.n("hum", "/summary/not met", "int"), " not met, ", c.n("hum", "/summary/not yet measurable", "int"),
               " not yet measurable."])
    rows = ["| Criterion | Status | Figure |", "| --- | --- | --- |"]
    for j, cr in enumerate(crits):
        fig: list = []
        if cr["id"] == 1:
            ci, si, _, _ = coverage_rows(c)
            k1 = crit(c, 1)
            fig = ["county ", *pct(c, "hum", f"{k1}/rows/{ci}/coverage_80"), ", state ", *pct(c, "hum", f"{k1}/rows/{si}/coverage_80"),
                   " inside the ", Lit("interval", "80%"), " range (origin-safe start years, revised historical data)"]
        elif cr["id"] == 4:
            k4 = crit(c, 4)
            p0 = next(i for i, x in enumerate(c.s["hum"].v(f"{k4}/parts")) if "median_signed_log_error" in x)
            fig = ["overall median signed log error ", c.n("hum", f"{k4}/parts/{p0}/median_signed_log_error", "dp2"), " (+ means the model ran low)"]
        rows.append("| " + " | ".join([md([c.text("hum", f"/criteria/{j}/name")], True), md([c.text("hum", f"/criteria/{j}/status")], True),
                                         md(fig, True) if fig else "see docs/HUMMING.md"]) + " |")
    return head + "\n\n" + "\n".join(rows)


def coverage_rows(c: Ctx) -> tuple[int, int, int, int]:
    assert crit(c, 1) == "/criteria/0", "humming criterion one moved; update the /criteria/0 pointers"
    r = c.s["hum"].v("/criteria/0/rows")
    ci = next(i for i, x in enumerate(r) if x["level"] == "county" and x["horizon"] == "five-year total" and x["breakdown"] == "all" and x["gating"])
    si = next(i for i, x in enumerate(r) if x["level"] == "state" and x["horizon"] == "five-year total" and x["breakdown"] == "all" and x["gating"])
    eb = c.s["hum"].v("/criteria/0/eval_breakdowns/rows")
    small = next(i for i, x in enumerate(eb) if x["breakdown"].startswith("county size") and x["bin"] == "under 20")
    urban = next(i for i, x in enumerate(eb) if x["breakdown"] == "county type" and x["bin"] == "urban")
    return ci, si, small, urban


def overview_range(c: Ctx) -> str:
    ci, si, small, urban = coverage_rows(c)
    o = "/criteria/0/leak_free_origins/origins"
    return md(["- **Range honesty**: on the origin-safe start years (", c.n("hum", o + "/0", "str"), ", ", c.n("hum", o + "/1", "str"), " and ",
               c.n("hum", o + "/2", "str"), "), ", *pct(c, "hum", f"/criteria/0/rows/{ci}/coverage_80"), " of county outcomes and ",
               *pct(c, "hum", f"/criteria/0/rows/{si}/coverage_80"), " of statewide outcomes fell inside the ", Lit("interval", "80%"),
               " range (docs/HUMMING.md). These are back-tested on revised historical data: some inputs are later releases than those public at each start or reform date, and parameters were tuned in this project (vintage audit, ", Lit("ref", "D-245"), "). The state figure rests on three start years whose errors move together, so it is a small "
               "sample (", Lit("ref", "D-220"), "). Some groups fall short (back-test rows by group, ", Lit("ref", "D-207"), "): counties "
               "with fewer than twenty homes permitted in the five years before the start ", *pct(c, "hum", f"/criteria/0/eval_breakdowns/rows/{small}/coverage_80"),
               ", urban counties ", *pct(c, "hum", f"/criteria/0/eval_breakdowns/rows/{urban}/coverage_80"), "."])


def overview_read(c: Ctx) -> str:
    ci, _, _, _ = coverage_rows(c)
    return md(["Baseline ranges come from the tool's own errors on past years (", *pct(c, "hum", f"/criteria/0/rows/{ci}/coverage_80"),
               " of county outcomes inside on the origin-safe start years, back-tested on revised historical data)."])


def overview_mm_sensitivity(c: Ctx) -> str:
    """D-287 (Paul, 2026-10-24): the Census-basis sensitivity note beside the missing-middle and HB 2185 results."""
    return md(["**Missing middle and ", Lit("ref", "HB 2185"), ".** ", *mm_sensitivity(c)])


def overview_sobol(c: Ctx) -> str:
    out = [md(["**Parking and fees (global sensitivity, Sobol indices; validation/sensitivity_sobol.json, ", Lit("ref", "E-061"), ", ", Lit("ref", "D-086"), ").** The "
               "total-order index is the share of a result's variance an input is involved in. The table shows configuration A for "
               "Pennsylvania: production structural choices and the baseline future fixed at its median draw."]), "",
           "| Scenario | Top inputs (total-order share of variance, configuration A, Pennsylvania) |", "| --- | --- |"]
    for scen, n, name in (("parking", 4, "Parking"), ("fees", 3, "Fees")):
        b = f"/states/42/scenarios/{scen}/configurations/A/indices"
        segs: list = []
        for i in range(n):
            iid = c.s["sobol"].v(f"{b}/{i}/id")
            segs += (["; "] if i else []) + [SOBOL_LABELS.get(iid, iid.replace("_", " ")), " ", c.n("sobol", f"{b}/{i}/ST", "dp2")]
        out.append(f"| {name} | {md(segs, True)} |")
    notes: list = []
    for scen in ("parking", "fees"):
        for st in ("42", "33"):
            for cfg in ("A", "B", "C"):
                p = f"/states/{st}/scenarios/{scen}/configurations/{cfg}"
                top = c.s["sobol"].v(p + "/indices/0/ST")
                if top > 1:
                    notes.append(([" and " if notes else ""] + [f"{'Pennsylvania' if st == '42' else 'New Hampshire'} {scen} configuration {cfg} (top index ",
                                  c.n("sobol", p + "/indices/0/ST", "dp2"), ")"]))
    b = "/states/42/scenarios/parking/configurations/A/indices"
    ix = c.s["sobol"].v(b)
    k = next(i for i, x in enumerate(ix) if x["id"] == "parking_spaces_required_per_unit")
    where = (["; for parking, spaces required today ranks ", ORDINALS[k], " (", c.n("sobol", f"{b}/{k}/ST", "dp2"), "), just below the inputs shown"]
             if k >= 4 else ["; for parking, spaces required today (", c.n("sobol", f"{b}/{k}/ST", "dp2"), ")"])
    judgment = md(["Several top inputs are judgment values (share of projects that pay today; land share of cost", *where,
                   "), so the parking and fee results lean on judgment."])
    tail = ["Configuration C adds the baseline future, drawn across all simulated futures. "]
    if notes:
        tail += ["A total-order index above one cannot hold for a converged estimate, so these panels are not converged and are shown "
                 "for the size of the baseline future's role only: ", *[s for n_ in notes for s in n_], "."]
    out += ["", md(tail), "", judgment]
    return "\n".join(out)


def ma_retrocasts(c: Ctx) -> str:
    cases = c.s["card"].v("/retrocasts")
    ci, _, _, _ = coverage_rows(c)
    inside = sum(1 for r in cases if r.get("inside_80pct"))
    segs: list = ["Ranges are ", Lit("interval", "80%"), " ranges: by design, about one real outcome in five falls outside them. Baseline "
                  "ranges are set from the tool's own errors on past years, back-tested on revised historical data; on the origin-safe start years ",
                  *pct(c, "hum", f"/criteria/0/rows/{ci}/coverage_80"), " of county outcomes fell inside. The track record for reforms "
                  "is small: every scored past reform was used during tuning, so none is an independent test (validation/calibration_card.json). "
                  f"Of the {_w(len(cases))} scored cases, the outcome fell inside the ", Lit("interval", "80%"), f" range in {_w(inside)}. "]
    for j, r in enumerate(cases):
        p = f"/retrocasts/{j}"
        segs += [CASE_NAMES.get(r["case"], r["case"]), ": central estimate ", c.n("card", p + "/forecast_80pct/p50", "int"),
                 ", outcome ", c.n("card", p + "/actual", "int"), " (the model ran ", "low" if r["log_error"] > 0 else "high"]
        if r["log_error"] < 0 and math.exp(-r["log_error"]) >= 5:
            segs += [", about ", c.n("card", p + "/log_error", "ratio_exp_neg"), "×"]
        segs += ["; ", "inside" if r.get("inside_80pct") else "outside", " its range)", "; " if j < len(cases) - 1 else ". "]
    segs += ["Fresh cases, chosen without looking at their outcomes (", Lit("ref", "D-078"), "), were scored once on the frozen model: "
             "Raleigh and Grand Rapids both fail, running high, and both effect estimates are inconclusive (", Lit("ref", "D-281"), ")."]
    return md(segs)


# --------------------------------------------------------------------------- D-302: the known terms limitation

TERMS_FIG = "/after/c_next_version"  # removal set (c), applied by D-334; its figures are quoted as "after"
F3 = Lit("ref", "model-freeze-3")


def role_parts(f: dict) -> list[list]:
    """What one row did at model-freeze-3, from the review's role flags: phrases, digit-free (the freeze label is a literal)."""
    k = f["density_class"]
    fits = []
    if f["lot_count_fit"]:
        fits += [f"the {k} lot-count fit (eligible_k_{k})", "the between-state variance"]
    if f["lot_room_fit"]:
        fits += [f"the {k} lot-room fit", "the lot-size cap bins"]
    parts: list[list] = []
    if f["own_eligible_lots_from_truth"]:
        parts.append(["set the county's own eligible lots" + (" and lot room" if f["own_lot_room_from_truth"] else "")])
    if fits:
        parts.append(["entered " + (", ".join(fits[:-1]) + " and " + fits[-1] if len(fits) > 1 else fits[0])])
    if f["locked_lot_count_scored_freeze3"]:
        parts.append(["was a locked lot-count unit scored once at ", F3])
    if f["locked_lot_room_scored_freeze3"]:
        parts.append(["was a locked lot-room unit scored once at ", F3])
    if f["single_unit_check"]:
        parts.append(["entered only the single-unit check, which is reported and not used by the model"])
    if f["locked_single_unit_unscored"]:
        parts.append(["was a locked single-unit unit that was never scored"])
    return parts or [["had no effect (the row holds no usable count)"]]


def terms_role(c: Ctx, i: int) -> list:
    parts = role_parts(c.s["terms"].v(f"/known_terms_limitation/items/{i}/freeze3"))
    out: list = []
    for j, x in enumerate(parts):
        out += ([", and " if j == len(parts) - 1 else ", "] if j else []) + x
    return out


PARTC_AUDIT = ROOT / "validation/accuracy/partC_coverage_audit.json"  # D-304: Part C rulings on truth-row counties


def partc_d304() -> set[str]:
    """Counties ruled not allowed for Part C by D-304 (sold under signed terms), from the coverage audit."""
    return set(json.loads(PARTC_AUDIT.read_text())["not_allowed_d304"]["counties"])


def terms_rows(c: Ctx) -> list:
    """Each row's terms (paraphrased) and what it did at model-freeze-3, before D-334 removed it."""
    items = c.s["terms"].v("/known_terms_limitation/items")
    d304 = partc_d304()
    segs: list = []
    for i, r in enumerate(items):
        p = f"/known_terms_limitation/items/{i}"
        segs += [c.text("terms", p + "/county"), " (", c.text("terms", p + "/terms_class"),
                 *([", unchecked at the first review"] if r["class_at_first_review"] == "unchecked" else []), "): ",
                 c.text("terms", p + "/terms_say"), "; ", *(["kept, as its terms clear; at "] if r["in_next_version"] else ["removed; at "]),
                 F3, " it ", *terms_role(c, i),
                 *(["; Part C ruling: not allowed, as the county sells its data under signed terms (", Lit("ref", "D-304"), ")"]
                   if r["county"] in d304 else []), ". "]
    return segs


def terms_effect(c: Ctx) -> list:
    """The removal's effect (D-334): the committed freeze-3 figures against the refit without the removed rows (set c of
    the D-302 review, which the refit reproduces exactly; tests/python/test_truth_terms_review.py)."""
    a = TERMS_FIG
    nv = c.s["terms"].v("/next_version")
    kept = [i for i, x in enumerate(c.s["terms"].v("/known_terms_limitation/items")) if x["in_next_version"]]

    def pair(label, path, rule="pct"):
        if rule == "pct":
            return [label, " ", c.n("terms", "/before" + path, "pct", dp=2), " to ", c.n("terms", a + path, "pct", dp=2)]
        return [label, " ", c.n("terms", "/before" + path, rule), " to ", c.n("terms", a + path, rule)]
    segs: list = ["The eligible-lot validation, the eligible_k values and the lot-size cap bins are refitted without the removed rows (",
                  c.n("terms", "/next_version/removed", "int"), " of the ", c.n("terms", "/known_terms_limitation/rows", "int")]
    if kept:
        segs += ["; "]
        for j, i in enumerate(kept):
            segs += ([" and "] if j else []) + [c.text("terms", f"/known_terms_limitation/items/{i}/county")]
        segs += [" stays" + (" and holds no counts, so the figures equal those without all of them" if nv["same_figures_as_all_16"] else "")]
    segs += ["), from ", F3, " to now: "]
    segs += pair("hide-one-county typical error", "/hide_one_county_typical_abs/all") + ["; suburban "]
    segs += [c.n("terms", "/before/hide_one_county_typical_abs/suburban", "pct", dp=2), " to ", c.n("terms", a + "/hide_one_county_typical_abs/suburban", "pct", dp=2), "; urban ",
             c.n("terms", "/before/hide_one_county_typical_abs/urban", "pct", dp=2), " to ", c.n("terms", a + "/hide_one_county_typical_abs/urban", "pct", dp=2), "; "]
    segs += pair("hiding a whole state", "/hide_one_state_typical_abs/all") + ["; urban "]
    segs += [c.n("terms", "/before/hide_one_state_typical_abs/urban", "pct", dp=2), " to ", c.n("terms", a + "/hide_one_state_typical_abs/urban", "pct", dp=2), "; "]
    segs += pair("eligible_k_suburban", "/eligible_k_suburban", "exact") + ["; "] + pair("eligible_k_urban", "/eligible_k_urban", "exact") + ["; "]
    segs += pair("between-state variance", "/between_state_variance", "exact") + ["; "]
    segs += pair("lot-count tuning counties", "/lot_count_tuning_counties", "int") + ["; "]
    segs += pair("lot-room counties with acreage", "/lot_room_n_with_acreage", "int") + [". "]
    for k in ("rural", "suburban", "urban"):
        if c.s["terms"].v(f"{a}/smallest_hide_one_state_pool_by_class/{k}") == c.s["terms"].v("/minimum_class_pool/value"):
            segs += [f"Validation flag: the {k} lot-count class now sits at the minimum pool of ",
                     c.n("terms", "/minimum_class_pool/value", "int"), " when a state is held out (",
                     c.text("terms", "/next_version/flag_rows/" + str([x["class"] for x in nv["flag_rows"]].index(k)) + "/held_out_state"),
                     "; ", c.n("terms", f"/before/smallest_hide_one_state_pool_by_class/{k}", "int"), " at ", F3, "). "]
    return segs


SCORED_ONCE = ("The scores made once at ", F3, " (the locked set, where York was a scored lot-room unit; the blind tests; the retrocasts; "
               "the calibration card) were computed with these rows and stay as records: rescoring would reopen the locked and sealed "
               "sets, so they are not rescored. ")


def ma_terms_limit(c: Ctx) -> str:
    segs: list = ["Under ", Lit("ref", "D-334"), ", Paul's ruling, every input whose access terms never cleared is dropped. ",
                  c.n("terms", "/next_version/removed", "int"), " Pennsylvania rows of the ", Lit("ref", "D-042"),
                  " lot-count truth set (validation/eligible_lots_truth.json) are removed from the file and from every fit; they had been "
                  "disclosed together with one row that later cleared as one known terms limitation of ",
                  c.n("terms", "/known_terms_limitation/rows", "int"), " rows (", Lit("ref", "D-302"), "). "]
    segs += terms_rows(c)
    segs += ["Allegheny's row was read through WPRDC (", Lit("ref", "limit 68"), "). "]
    segs += terms_effect(c)
    segs += list(SCORED_ONCE)
    segs += ["Every published run, brief and bundle is remade from the refitted model."]
    return md(segs)


def ma_builder_g0(c: Ctx) -> str:
    g = c.s["g0"]
    if g.v("/g0/pass"):
        raise SystemExit("validation/builder_econ/g0_after_r3_d311.json records a G0 pass: limit 69 (D-312) states a failure; rewrite it")
    both = g.v("/g0/mpls_2018_clears") and g.v("/g0/austin_2022_clears")
    segs: list = ["The builder-economics rebuild, a separate next version that ", F3, " does not read (docs/BUILDER-ECONOMICS-REBUILD.md), failed its "
                  "pre-registered reality check, gate ", Lit("ref", "G0"), " of ", Lit("ref", "E-184"), " (threshold approved in ", Lit("ref", "D-295"),
                  "): at the central draw, at least one realistic builder type earned its required return on at least one kind of lot in ",
                  c.n("g0", "/g0/pa_cleared_central", "int"), " of the ", c.n("g0", "/g0/pa_counties_with_2_4_permits", "int"),
                  " Pennsylvania counties that issued ", Lit("lim", "2-4"), " unit permits in the latest three years, against ",
                  c.n("g0", "/g0/threshold", "int"), " required. ",
                  "The two retrocast origins, Minneapolis and Austin, " + ("both cleared" if both else "did not both clear") + "; the clearing share was ",
                  c.n("g0", "/g0/clearing_share_without", "pct", dp=1), " in counties without such permits and ",
                  c.n("g0", "/g0/clearing_share_with", "pct", dp=1), " in counties with them. An earlier result of ",
                  c.n("g0old", "/g0/pa_cleared_central", "int"), " of ", c.n("g0old", "/g0/pa_counties_with_2_4_permits", "int"),
                  " counties was withdrawn: the patient long-term holder counted rent growth twice, once inside its yield-basis hurdle and again "
                  "in its return (", Lit("ref", "D-311"), "). The builder view stays hidden and shared lots keep the neutral allocation rule; ",
                  Lit("ref", "E-184"), " and ", Lit("ref", "E-186"), " are held unscored (", Lit("ref", "D-312"), "). ",
                  "Two corrections are recorded as future work and not applied: on the yield basis the hurdle already prices a building's age, so "
                  "the new-unit rent would not be aged again; and the owner-occupant share would count buildings, not units, with no second "
                  "qualifying factor on top of the mortgage rules. Two other possible corrections (the developer fee inside soft cost and "
                  "structured-rate parking for small buildings) are not pursued now. On development data, the layer's ranking adds nothing "
                  "measurable beyond county size (diagnostic, not a test): the best margin separates counties that built ",
                  Lit("lim", "2-4"), " unit buildings from those that did not with an area under the curve of ",
                  c.n("diag", "/auc_best_margin", "dp2", dp=2), ", against ", c.n("diag", "/auc_log_housing_units", "dp2", dp=2),
                  " for county size alone, and adding it to size gives a likelihood-ratio p of ", c.n("diag", "/lr_p_value", "dp2", dp=2),
                  ". Any future builder layer needs a re-specified test registered fresh (", Lit("ref", "D-314"), ")."]
    return md(segs)


def parta_terms(c: Ctx) -> str:
    segs: list = ["Under ", Lit("ref", "D-334"), ", the ", c.n("terms", "/next_version/removed", "int"), " Pennsylvania rows of the ", Lit("ref", "D-042"),
                  " lot-count truth set whose terms never cleared are removed (Model and Assumptions ", Lit("ref", "limit 67"), "); before that they were "
                  "disclosed as one known terms limitation (", Lit("ref", "D-302"), "). The Part A universe (its first funnel stage) reads the refitted truth set. "]
    segs += terms_effect(c)
    segs += list(SCORED_ONCE)
    return md(segs).rstrip()


def v2_truth_terms(c: Ctx) -> str:
    items = c.s["terms"].v("/known_terms_limitation/items")
    segs: list = ["Applied by ", Lit("ref", "D-334"), " (Paul's ruling), no longer future work: the truth set keeps only rows of the ", Lit("ref", "D-042"),
                  " truth set with clear terms. It removes ", c.n("terms", "/next_version/removed", "int"), " Pennsylvania rows: "]
    groups = [(k, [i for i, x in enumerate(items) if not x["in_next_version"] and x["terms_class"] == k]) for k in ("restricted", "needs ruling", "not reachable")]
    groups = [(k, g) for k, g in groups if g]
    for gi, (k, g) in enumerate(groups):
        segs += [k, " ("]
        for j, i in enumerate(g):
            segs += ([", "] if j else []) + [c.text("terms", f"/known_terms_limitation/items/{i}/county")]
        segs += [")", "; " if gi < len(groups) - 1 else ". "]
    kept = [i for i, x in enumerate(items) if x["in_next_version"]]
    segs += ["Of the six rows first left unchecked, read through the source guard (", Lit("ref", "D-302"), "; pipeline/access_extra.yaml, rows PA-truth-*), "]
    if kept:
        for j, i in enumerate(kept):
            segs += ([" and "] if j else []) + [c.text("terms", f"/known_terms_limitation/items/{i}/county")]
        segs += [" clears and is kept" if len(kept) == 1 else " clear and are kept"]
    else:
        segs += ["none clears"]
    segs += ["; anything else is excluded. The eligible-lot validation, the eligible_k values and the lot-size cap bins are refitted, and the "
             "published runs remade (Model and Assumptions ", Lit("ref", "limit 67"), "; calibration card known_terms_problems). "
             "Effect sizes: validation/accuracy/truth_terms_review.json, removal set (c). "]
    for j, r in enumerate(c.s["terms"].v("/next_version/flag_rows")):
        segs += ["**Validation flag:** the ", c.text("terms", f"/next_version/flag_rows/{j}/class"),
                 " lot-count class sits at the minimum pool of ", c.n("terms", f"/next_version/flag_rows/{j}/pool", "int"),
                 " when a state is held out (", c.text("terms", f"/next_version/flag_rows/{j}/held_out_state"), "). "]
    return md(segs).rstrip()


def terms_role_text(f: dict) -> str:
    """The same role words as terms_role, as plain text for the calibration card."""
    parts = ["".join(x if isinstance(x, str) else x.text for x in p) for p in role_parts(f)]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + ", and " + parts[-1]


CARD_FIGS = (("lot_count_tuning_counties",), ("hide_one_county_typical_abs", "all"), ("hide_one_county_typical_abs", "suburban"),
             ("hide_one_county_typical_abs", "urban"), ("hide_one_state_typical_abs", "all"), ("hide_one_state_typical_abs", "urban"),
             ("eligible_k_suburban",), ("eligible_k_urban",), ("between_state_variance",), ("lot_room_n_with_acreage",),
             ("smallest_hide_one_state_pool_by_class", "urban"))


def card_known_terms(t: dict) -> dict:
    """validation/calibration_card.json known_terms_problems (D-299, D-302), from validation/accuracy/truth_terms_review.json."""
    def figs(d: dict) -> dict:
        out = {}
        for path in CARD_FIGS:
            v = d
            for k in path:
                v = v[k]
            out["_".join(path)] = v
        return out
    nv = t["next_version"]
    return {
        "description": "Inputs whose source terms our data rules do not clear, or did not when first reviewed: kept at model-freeze-3 and disclosed together as one known terms limitation (Paul, 2026-10-25, D-299; 2026-10-26, D-302), then removed from the model with every input whose terms never cleared (Paul, 2026-11-07, D-334), and the inputs the D-340 terms hunt did not clear (D-342). The scores on this card were made once at model-freeze-3 with these rows and are not rescored.",
        "items": [{
            "input": f"{t['known_terms_limitation']['rows']} Pennsylvania rows of the D-042 lot-count truth set (validation/eligible_lots_truth.json)",
            "rows": [{"geoid": x["geoid"], "county": x["county"], "terms_class": x["terms_class"], "class_at_first_review": x["class_at_first_review"],
                      "terms_say": x["terms_say"], "freeze3_effect": terms_role_text(x["freeze3"]), "in_next_version": x["in_next_version"]}
                     for x in t["known_terms_limitation"]["items"]],
            "freeze3_records": "the scores made once at model-freeze-3 (locked set, blind tests, retrocasts, this card) used these rows and stay as records; not rescored",
            "removal_effect": {
                "source": "validation/accuracy/truth_terms_review.json",
                "before": figs(t["before"]),
                "after_without_restricted": figs(t["after"]["a_restricted"]),
                "after_without_all_16": figs(t["after"]["b_restricted_needs_ruling_unchecked"]),
                "after_next_version_applied_d334": figs(t["after"]["c_next_version"]),
                "york_alone": "validation/accuracy/york_removal_diagnostic.json (equal to the restricted-rows figures: York is the only restricted row in a fit)",
            },
            "removed_d334": f"the {nv['removed']} rows that do not clear are removed from the D-042 truth set and every fit (D-334); the published runs are remade",
            "validation_flags": nv["validation_flags"],
            "decisions": "D-297, D-299, D-302, D-334",
            "limit": "docs/MODEL_AND_ASSUMPTIONS.md limit 67",
        }, D342_ITEM],
    }


# D-342 (2026-11-07): the inputs removed on the D-340 terms hunt's verdicts; plain text, no figure from the removed data.
D342_ITEM = {
    "input": "City of Philadelphia data, New Hampshire town zoning layers with no stated licence, and the ADU transfer cells",
    "rows": [
        {"input": "Philadelphia truth row 42101 (validation/eligible_lots_truth.json)", "terms_class": "restricted",
         "terms_say": "the City of Philadelphia License incorporates the City's Terms of Use, which prohibit commercial use without the City's prior written permission",
         "freeze3_effect": "a rowhouse special case only: no lot-count fit used it"},
        {"input": "Philadelphia zoning sibling 42101 (validation/zoning_siblings.json)", "terms_class": "restricted", "terms_say": "as above",
         "freeze3_effect": "Philadelphia's own zoning share and one of Pennsylvania's reliable anchors for borrowed zoning"},
        {"input": "Part C county row PA-parcels-philadelphia-opendataphilly", "terms_class": "restricted", "terms_say": "as above",
         "freeze3_effect": "none (Part C feeds E-185, deferred and unscored)"},
        {"input": "Center City Philadelphia office aggregates (validation/office_stock.json, E-092)", "terms_class": "restricted", "terms_say": "as above",
         "freeze3_effect": "the office-conversion lever's Philadelphia stock and acquisition price; that market is no longer estimated"},
        {"input": "Keene and Peterborough zoning siblings (New Hampshire)", "terms_class": "needs ruling",
         "terms_say": "no licence or terms stated; no stated licence is not clearly open (D-334 principle); the regional swap cannot be fetched under the guard",
         "freeze3_effect": "New Hampshire's two reliable zoning anchors; New Hampshire now borrows with wider, labelled ranges"},
        {"input": "Concord zoning row (New Hampshire)", "terms_class": "needs ruling", "terms_say": "no licence or terms stated; the service is gone",
         "freeze3_effect": "none (stored, not used)"},
        {"input": "ADU transfer cells, Oregon and New Hampshire (validation/adu_transfer.json, limit 65)", "terms_class": "not reachable",
         "terms_say": "no source URL was recorded, so the documents behind them cannot be named or their terms read",
         "freeze3_effect": "pooled the ADU transfer factor; every non-California state now uses the flat prior"},
    ],
    "freeze3_records": "the scores made once at model-freeze-3 used these inputs and stay as records; not rescored",
    "removed_d342": "removed from every fit and output (D-342); the published runs are remade",
    "decisions": "D-340, D-342",
    "limit": "docs/MODEL_AND_ASSUMPTIONS.md limits 65, 67 and 73",
}


def render_card(c: Ctx) -> str:
    card = json.loads(CARD.read_text())
    card["known_terms_problems"] = card_known_terms(c.s["terms"].data)
    d = c.s["d336"].data  # D-336: the published ranges since the ruling, and what this card's figures score
    card["production_ranges"] = {
        "decision": "D-336", "label": D336_LABEL,
        "statement": ("The coverage figures on this card score freeze-3's ranges (retrocasts and back-tests, which run as of past dates with "
                      "freeze-3's range layer). Production now publishes D-336 county ranges (freeze-3's medians with the E-188 range layer); state ranges stay freeze-3's (D-341). "
                      "Their only readings are on the spent E-188 rows, a diagnostic chosen after the confirmation result, not a test; "
                      "the 2026 year-to-date check (E-189) scores them on permits not yet seen."),
        "diagnostic": {"source": "validation/d336/diagnostic.json", "label": d["label"],
                       "coverage_80": {m: {w: {lv: {"d336": d[m][w][lv]["d336"]["coverage_80"], "freeze3": d[m][w][lv]["freeze3"]["coverage_80"]}
                                                for lv in ("county", "state")} for w in ("y1_5", "y2_6")} for m in ("confirmation", "development")}},
    }
    return json.dumps(card, indent=1, ensure_ascii=False) + "\n"


ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"]


# D-234: each run ID the Overview quotes is generated from its run file (typed IDs went stale at the freeze). One block
# per ID, so the bill names around them stay in the hand-written text.
RUN_ID_BLOCKS = {"overview_run_id_pa": "run", "overview_run_id_nh": "nh", "overview_run_id_hb2186": "hb2186",
                 "overview_run_id_sb1346": "sb1346", "overview_run_id_hb2185": "hb2185", "overview_run_id_levers": "levers"}


def run_id_block(src: str):
    def block(c: Ctx) -> str:
        return md([c.n(src, "/run_id", "str", code=True)])
    return block


def _w(n: int) -> str:
    return ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"][n] if n <= 10 else str(n)


# ------------------------------------------------------------------------------------------- E-188 result (D-332)

E188_FILE = "validation/accuracy/e188_result.json"
E188_W = {"y1_5": "years 1 to 5", "y2_6": "years 2 to 6"}
F3W, F4W = Lit("e188", "freeze-3"), Lit("e188", "freeze-4")


def _ck(name: str) -> Lit:
    return Lit("check", name)


def _checks_text(failed: list[str]) -> list:
    """Failed check ids (N2_y1_5, ...) as "N2 in both windows" or "N7 for years 1 to 5", in registration order."""
    by: dict[str, list[str]] = {}
    for f in failed:
        k, w = f.split("_", 1)
        by.setdefault(k, []).append(w)
    out: list = []
    for i, k in enumerate(sorted(by, key=lambda x: int(x[1:]))):
        if i:
            out.append(" and " if i == len(by) - 1 else ", ")
        ws = by[k]
        out += [_ck(k), " in both windows"] if len(ws) == 2 else [_ck(k), " for ", Lit("e188", E188_W[ws[0]])]
    return out


def _e188_checks_ok(c: Ctx) -> dict:
    """The facts the D-332 text states in words; any change in the result file stops the generator (rewrite the text)."""
    r = c.s["e188"]
    g = "/gate_result"
    if r.v("/verdict") != "FAIL" or r.v(f"{g}/verdict") != "FAIL" or r.v("/mode") != "confirmation":
        raise SystemExit("validation/accuracy/e188_result.json does not record a confirmation FAIL: the D-332 text states one; rewrite it")
    failed = r.v(f"{g}/failed_checks")
    if failed != ["N2_y1_5", "N7_y1_5", "N11_y1_5", "N2_y2_6", "N11_y2_6"]:
        raise SystemExit(f"E-188 failed checks {failed} differ from the D-332 text; rewrite it")
    if not (r.v(f"{g}/G1/y1_5/pass") and not r.v(f"{g}/G1/y2_6/pass")):
        raise SystemExit("E-188 G1 pass pattern differs from the D-332 text; rewrite it")
    for w in E188_W:  # the candidate ran high in the bust, further than freeze-3
        if not r.v(f"{g}/checks/N2_{w}/candidate") < r.v(f"{g}/checks/N2_{w}/freeze3") < 0:
            raise SystemExit("E-188 bust bias signs differ from the D-332 text; rewrite it")
    ab = r.v("/ablations")
    others = [k for k in ab if k != "no_C4"]
    if not (ab["no_C4"]["G1"]["y1_5"]["pass"] and ab["no_C4"]["G1"]["y2_6"]["pass"]
            and not any(f.startswith("N2_") for f in ab["no_C4"]["failed_checks"])
            and all(any(f.startswith("N2_") for f in ab[k]["failed_checks"]) for k in others)):
        raise SystemExit("E-188 ablation pattern differs from the D-332 text; rewrite it")
    vb = r.v("/verdict_beside")
    if vb["county_only"]["reading"] != "FAIL" or vb["state_only"]["reading"] != "FAIL" or "not blind" not in vb["state_only"]["checks"]:
        raise SystemExit("E-188 readings beside the verdict differ from the D-332 text; rewrite it")
    if any(r.v(f"/inputs/{w}/origins") != list(range(1995, 2005)) for w in E188_W):
        raise SystemExit("E-188 confirmation origins differ from the D-332 text (1995 to 2004); rewrite it")
    if r.v("/run/recovery/decision") != "D-335":
        raise SystemExit("E-188 recovery record differs from the D-332 text; rewrite it")
    for who in ("freeze3", "champion"):
        if r.v(f"/humming_criteria/y1_5/{who}/1_calibration/state/d211_band_80_70_90") != (who == "champion"):
            raise SystemExit("E-188 state coverage band reading differs from the D-332 text; rewrite it")
    return {"no_C4_failed": ab["no_C4"]["failed_checks"]}


def _cov(c: Ctx, w: str, who: str, level: str) -> object:
    return c.n("e188", f"/humming_criteria/{w}/{who}/1_calibration/{level}/coverage_80", "pct", dp=1)


def e188_core(c: Ctx) -> list:
    """Verdict, G1 and the failed checks, with why."""
    g = "/gate_result"
    ck = lambda k, w, f: c.n("e188", f"{g}/checks/{k}_{w}/{f}", "sig3")  # noqa: E731
    return [Lit("ref", "E-188"), " scored the ", F4W, " baseline candidate once against ", F3W, " on county origins ", Lit("e188", "1995 to 2004"),
            ", the confirmation set held out until the score. Under its registration the result is FAIL: ", F4W,
            " is not adopted and production stays at ", F3W, " (", Lit("ref", "D-332"), "). The primary gain (", _ck("G1"),
            "), the drop in county WIS against ", F3W, ", passed for ", Lit("e188", "years 1 to 5"), " (",
            c.n("e188", f"{g}/G1/y1_5/gain", "pct", dp=1), ", one-sided lower bound ", c.n("e188", f"{g}/G1/y1_5/lower95", "pct", dp=1),
            ") and failed for ", Lit("e188", "years 2 to 6"), " (", c.n("e188", f"{g}/G1/y2_6/gain", "pct", dp=1), ", lower bound ",
            c.n("e188", f"{g}/G1/y2_6/lower95", "pct", dp=1), "). These no-worse checks failed: ", *_checks_text(c.s["e188"].v(f"{g}/failed_checks")),
            ". ", _ck("N2"), " is county bias in the bust phase: the candidate ran high, with a median log error of ",
            ck("N2", "y1_5", "candidate"), " and ", ck("N2", "y2_6", "candidate"), " against ", ck("N2", "y1_5", "freeze3"), " and ",
            ck("N2", "y2_6", "freeze3"), " for ", F3W, ", because the state-pooled momentum term (", _ck("C4"),
            ") carried the preceding boom into the onset of the bust. ", _ck("N7"), " and ", _ck("N11"),
            " are state point accuracy: state WIS for ", Lit("e188", "years 1 to 5"), " was ", ck("N7", "y1_5", "candidate"), " against ",
            ck("N7", "y1_5", "freeze3"), ", and the state mean absolute log error was ", ck("N11", "y1_5", "candidate"), " against ",
            ck("N11", "y1_5", "freeze3"), " and ", ck("N11", "y2_6", "candidate"), " against ", ck("N11", "y2_6", "freeze3"), ". "]


def e188_improved(c: Ctx) -> list:
    return ["Some measures improved. County WIS for ", Lit("e188", "years 1 to 5"), " was ", c.n("e188", "/gate_result/G1/y1_5/gain", "pct", dp=0),
            " lower. County ", Lit("interval", "80%"), " ranges held ", _cov(c, "y1_5", "champion", "county"), " and ",
            _cov(c, "y2_6", "champion", "county"), " of outcomes (", F3W, ": ", _cov(c, "y1_5", "freeze3", "county"), " and ",
            _cov(c, "y2_6", "freeze3", "county"), "), and state ", Lit("interval", "80%"), " ranges held ", _cov(c, "y1_5", "champion", "state"),
            " and ", _cov(c, "y2_6", "champion", "state"), " (", F3W, ": ", _cov(c, "y1_5", "freeze3", "state"), " and ",
            _cov(c, "y2_6", "freeze3", "state"), "), for ", Lit("e188", "years 1 to 5"), " and ", Lit("e188", "years 2 to 6"),
            ". The wider state ranges, which failed the state coverage check on the development origins, were right in this bust-onset period. "]


def e188_ablations(c: Ctx, facts: dict) -> list:
    a = "/ablations/no_C4/G1"
    return ["Ablations are reported and never adopted: without ", _ck("C4"), " the candidate passes ", _ck("G1"), " in both windows (",
            c.n("e188", f"{a}/y1_5/gain", "pct", dp=1), " and ", c.n("e188", f"{a}/y2_6/gain", "pct", dp=1), ") but fails ",
            *_checks_text(facts["no_C4_failed"]), " (expansion and rural bias); every other ablation fails ", _ck("N2"), ". "]


def e188_readings(c: Ctx) -> list:
    return ["Beside the verdict, never deciding it: the county-only reading is FAIL, on ", *_checks_text(c.s["e188"].v("/verdict_beside/county_only/failed_checks")),
            ", and the state-only reading is FAIL and is not blind, because state-total errors at these origins had been computed in an "
            "earlier internal review. Two starts were aborted before anything was computed, and both are disclosed in the result: a "
            "secret-scan false positive (", Lit("ref", "D-333"), ") and a failed push (", Lit("ref", "D-335"), "). "]


def e188_production(c: Ctx) -> list:
    return ["New evidence about the published model: on county origins ", Lit("e188", "1995 to 2004"), ", ", F3W, "'s ", Lit("interval", "80%"), " ranges held ",
            _cov(c, "y1_5", "freeze3", "county"), " of county outcomes and ", _cov(c, "y1_5", "freeze3", "state"), " of state outcomes for ",
            Lit("e188", "years 1 to 5"), ", and ", _cov(c, "y2_6", "freeze3", "county"), " and ", _cov(c, "y2_6", "freeze3", "state"),
            " for ", Lit("e188", "years 2 to 6"), ". At state level that is below the ", Lit("e188", "70 to 90%"),
            " band: in a period that runs into a bust, ", F3W, "'s state ranges are too narrow. This is a limit of the ", F3W, " ranges; on the later origins of docs/HUMMING.md "
            "(criterion one) the same state ranges hold more than the band. Since ", Lit("ref", "D-336"), " the published medians are still ", F3W,
            "'s and the published ranges are the ", Lit("ref", "D-336"), " ranges (", Lit("ref", "limit 72"), ")."]


def ma_e188(c: Ctx) -> str:
    f = _e188_checks_ok(c)
    return md(e188_core(c) + e188_improved(c) + e188_ablations(c, f) + e188_readings(c) + e188_production(c))


e188_registration = e188_disclosures = ma_e188


def e188_implementation(c: Ctx) -> str:
    _e188_checks_ok(c)
    return md(e188_core(c) + ["The full result, with the improvements, the ablations and the readings beside the verdict, is in ",
                              Lit("ref", "docs/FREEZE-4-REGISTRATION.md"), " section nine and ", Lit("ref", E188_FILE), "."])


def e188_weakness(c: Ctx) -> str:
    _e188_checks_ok(c)
    return md(e188_production(c) + [" Source: ", Lit("ref", E188_FILE), " (", Lit("ref", "E-188"), ", ", Lit("ref", "D-332"),
                                    "). The ", F4W, " candidate widened the state ranges, which held ",
                                    _cov(c, "y1_5", "champion", "state"), " and ", _cov(c, "y2_6", "champion", "state"),
                                    ", but it failed its pre-registered confirmation on bust-phase county bias and state point accuracy, "
                                    "so it is not adopted."])


# ------------------------------------------------------------------------------------------- D-336 ranges

D336_LABEL = "County ranges: D-336 (adopted after the E-188 result, not independently confirmed; being tested on 2026 county permits, E-189). State ranges: freeze-3."
D336_DIAG = "chosen after the confirmation result; diagnostic, not a test"


def _d336_ok(c: Ctx) -> None:
    """The facts the D-336 text states in words; a change in the diagnostic file stops the generator (rewrite the text)."""
    d = c.s["d336"]
    if d.v("/decision") != "D-336" or d.v("/label") != D336_DIAG:
        raise SystemExit("validation/d336/diagnostic.json is not the D-336 diagnostic: rewrite the D-336 text")
    for m in ("confirmation", "development"):
        for w in ("y1_5", "y2_6"):
            x = d.v(f"/{m}/{w}")
            if not x["county"]["d336"]["wis"] < x["county"]["freeze3"]["wis"]:
                raise SystemExit("D-336 county WIS is not below freeze-3's on every reading: rewrite the D-336 text")
            if not x["state"]["d336"]["coverage_80"] > 0.85:
                raise SystemExit("D-336 state 80% coverage is not above 85% on every reading: rewrite the D-336 text")
    worse = sum(d.v(f"/{m}/{w}/state/d336/wis") > d.v(f"/{m}/{w}/state/freeze3/wis") for m in ("confirmation", "development") for w in ("y1_5", "y2_6"))
    if worse != 3:
        raise SystemExit(f"D-336 state WIS is worse than freeze-3's on {worse} of 4 readings, not 3: rewrite the D-336 text")


def _dc(c: Ctx, m: str, w: str, level: str, arm: str) -> object:
    return c.n("d336", f"/{m}/{w}/{level}/{arm}/coverage_80", "pct", dp=1)


def d336_ranges(c: Ctx) -> str:
    _d336_ok(c)
    y15, y26 = Lit("e188", "years 1 to 5"), Lit("e188", "years 2 to 6")
    segs = [Lit("d336", D336_LABEL), " Under ", Lit("ref", "D-336"), " and ", Lit("ref", "D-341"), " production keeps ", F3W, "'s medians, byte for byte, "
            "everywhere, and county ranges alone take the range layer of the ", Lit("ref", "E-188"), " candidate; the state's ranges, and the districts', "
            "stay ", F3W, "'s, byte for byte. County ranges therefore no longer add up to the state range: they come from different range models. "
            "The county layer maps ranges on ", Lit("d336", "log(x + 1)"), " (", _ck("C1"), ") and builds them from a county residual by county type "
            "and as-of size band plus one state shock per state and draw, shared by the state's counties (", _ck("C2"), "), every pool made of ",
            F3W, "'s own errors (", Lit("ref", "pipeline/d336_ranges.py"), "). There is no momentum (", _ck("C4"), "), which caused every ", Lit("ref", "E-188"),
            " failure. The homes a reform adds keep ", F3W, "'s draws. ",
            "Readings on the spent ", Lit("ref", "E-188"), " rows (", Lit("d336", D336_DIAG), "; nothing was chosen from them): on the confirmation rows, county ",
            Lit("interval", "80%"), " ranges held ", _dc(c, "confirmation", "y1_5", "county", "d336"), " and ", _dc(c, "confirmation", "y2_6", "county", "d336"),
            " of outcomes for ", y15, " and ", y26, " (", F3W, ": ", _dc(c, "confirmation", "y1_5", "county", "freeze3"), " and ",
            _dc(c, "confirmation", "y2_6", "county", "freeze3"), "), with county WIS ", c.n("d336", "/confirmation/y1_5/county_wis_gain_vs_freeze3", "pct", dp=1),
            " and ", c.n("d336", "/confirmation/y2_6/county_wis_gain_vs_freeze3", "pct", dp=1), " lower; state ranges held ",
            _dc(c, "confirmation", "y1_5", "state", "d336"), " and ", _dc(c, "confirmation", "y2_6", "state", "d336"), " (", F3W, ": ",
            _dc(c, "confirmation", "y1_5", "state", "freeze3"), " and ", _dc(c, "confirmation", "y2_6", "state", "freeze3"), "). On the development rows "
            "(origins seen before), county ranges held ", _dc(c, "development", "y1_5", "county", "d336"), " and ", _dc(c, "development", "y2_6", "county", "d336"),
            " and state ranges ", _dc(c, "development", "y1_5", "state", "d336"), " and ", _dc(c, "development", "y2_6", "state", "d336"), " (", F3W, ": ",
            _dc(c, "development", "y1_5", "state", "freeze3"), " and ", _dc(c, "development", "y2_6", "state", "freeze3"), "). The state ranges are too wide "
            "for an ", Lit("interval", "80%"), " range: they held well over the target in every reading, and their state WIS is worse than ", F3W,
            "'s in three of the four readings. ", Lit("ref", "D-341"), " (Paul, verbatim: \"Yes counties only\") therefore keeps ", F3W,
            "'s state ranges: the county evidence agrees on both row sets and the state evidence is mixed. That choice was made after "
            "these readings. Source: ", Lit("ref", "validation/d336/diagnostic.json"), "."]
    return md(segs)


d336_disclosures = d336_weakness = d336_ranges


BLOCKS = {OVERVIEW: {**{name: run_id_block(src) for name, src in RUN_ID_BLOCKS.items()}, "overview_humming": overview_humming, "overview_range": overview_range, "overview_read": overview_read,
                     "overview_sobol": overview_sobol, "overview_mm_sensitivity": overview_mm_sensitivity},
          MA: {"ma_retrocasts": ma_retrocasts, "ma_terms_limit": ma_terms_limit, "ma_builder_g0": ma_builder_g0, "ma_e188": ma_e188, "ma_d336": d336_ranges},
          PARTA: {"parta_terms": parta_terms},
          V2SPEC: {"v2_truth_terms": v2_truth_terms},
          F4REG: {"e188_registration": e188_registration}, F4IMP: {"e188_implementation": e188_implementation},
          DISCLOSURES: {"e188_disclosures": e188_disclosures, "d336_disclosures": d336_disclosures},
          WEAKNESSES: {"e188_weakness": e188_weakness, "d336_weakness": d336_weakness}}


RUN_SOURCES = ("run", "nh", "hb2186", "sb1346", "hb2185", "levers")
ANCHOR = re.compile(r'<span class="n" data-src="(?P<src>[a-z0-9_]+)" data-path="(?P<path>[^"]*)" data-rule="(?P<rule>[a-z0-9_]+)"'
                    r'(?: data-path2="(?P<path2>[^"]*)")?(?: data-dp="(?P<dp>\d+)")?>(?P<text>[^<]*)</span>')


def overview_run_figures(text: str, c: Ctx) -> str:
    """D-270: every Overview anchor into a published run file, its text regenerated from the run (same rule, same dp)."""
    import html as _html

    def one(m: re.Match) -> str:
        if m["src"] not in RUN_SOURCES:
            return m.group(0)
        num = c.n(m["src"], _html.unescape(m["path"]), m["rule"], path2=_html.unescape(m["path2"]) if m["path2"] else None,
                  dp=int(m["dp"]) if m["dp"] else 0)
        cell = "&#124;" in m["text"]
        return md([num], cell=cell).removeprefix("<code>").removesuffix("</code>") if not num.code else md([num], cell=cell)
    return ANCHOR.sub(one, text)


def render(path: Path, c: Ctx) -> str:
    text = path.read_text()
    for name, fn in BLOCKS[path].items():
        pat = re.compile(rf"(<!-- gen:{name} start -->\n)(.*?)(\n<!-- gen:{name} end -->)", re.S)
        if not pat.search(text):
            raise SystemExit(f"{path.name}: block {name} not found")
        body = fn(c)
        text = pat.sub(lambda m: m.group(1) + body + m.group(3), text)
    if path == OVERVIEW:
        text = overview_run_figures(text, c)
    return text


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    c = ctx()
    stale = []
    for path in BLOCKS:
        new = render(path, c)
        if a.check:
            if new != path.read_text():
                stale.append(path.name)
        else:
            path.write_text(new)
    new = render_card(c)  # D-302: the calibration card's known_terms_problems
    if a.check:
        if new != CARD.read_text():
            stale.append(CARD.name)
    else:
        CARD.write_text(new)
    if stale:
        print("out of date: " + ", ".join(stale) + " (run uv run --frozen python -m pipeline.doc_blocks)")
        sys.exit(1)


if __name__ == "__main__":
    main()
