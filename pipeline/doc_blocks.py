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
          ma_reliability     limit 74 (D-362): how often the published ranges held outcomes in the three evidence sets (back-test,
                             E-188 confirmation origins, 2026 county permits) at the 80% and 50% levels, by county size,
                             and the state ranges' missing proper-score comparison; also reliability_weakness (docs/WEAKNESSES.md W13);
          ma_placebo_power   limit 79 (D-362): the effect checks' placebo design has no power at the expected effect sizes (E-108c);
          ma_parking_restated limit 82 (D-362): the parking cost centre and the share-of-the-old-minimum structure, restated;
          overview_fiscal    the Overview's Public budgets paragraph (D-354 to D-358; D-362);
          ma_e191            limit 66 (D-347): E-191, the missing-middle uptake refit, stopped at its development gate; the note
                             beside D-287 (also in overview_mm_sensitivity, the Policy Scenario Comparison and the calibration card's
                             missing_middle_uptake_refit), every figure from validation/accuracy/e191/dev_readings.json;
          ma_e196            limit 99 (D-430): the Spokane tuning case scored once (E-196), as its registration's fail_path
                             names, the same text as e196_disclosures (validation/accuracy/e196/result.json, forecast.json);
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

from pipeline.briefs import Ctx, Lit, Src, e191_note, e191_plain, inline_md, mm_sensitivity, mm_sensitivity_doc, plain, range_chance
from pipeline.record_names import CODE, plain_refs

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
SOURCES = {"idx": "app/public/bundles/index.json",  # D-4xx (docs lane): the coverage paragraph
           "hum": "validation/humming.json", "card": "validation/calibration_card.json", "sobol": "validation/sensitivity_sobol.json",
           # D-234: the published runs whose IDs the Overview quotes (remade by make freeze-regenerate)
           "run": "docs/generated/runs/pa.json", "nh": "docs/generated/runs/nh.json", "hb2186": "docs/generated/runs/pa_hb2186.json",
           "sb1346": "docs/generated/runs/pa_sb1346.json", "hb2185": "docs/generated/runs/pa_hb2185.json", "levers": "docs/generated/runs/pa_levers.json",
           "rev1": "validation/revision1/sensitivity.json",  # D-287: the Census-basis sensitivity note
           "terms": "validation/accuracy/truth_terms_review.json",  # D-302: the known terms limitation (limit 67)
           # D-312: the builder-economics reality check (limit 69): the G0 rerun under D-311 and the withdrawn D-309 run
           "g0": "validation/builder_econ/g0_after_r3_d311.json", "g0old": "validation/builder_econ/g0_after_r3.json",
           "diag": "validation/builder_econ/diagnosis_ranking.json",  # D-314: finding (c), diagnostic, development data, not a test
           "e188": "validation/accuracy/e188_result.json",
           # D-345: the E-189 result (scored once, never edited): the D-336 county ranges too wide, freeze-3's restored
           "e189": "validation/accuracy/e189_result.json",  # D-332: e188 is the E-188 confirmation result, scored once (never edited)
           # D-347: the E-191 refit, stopped at its development gate (the note beside D-287)
           "e191": "validation/accuracy/e191/dev_readings.json",
           # D-362: range reliability by evidence set and county size, placebo power and the parking cost centre
           "bench": "validation/baseline_benchmarks_rolling.json", "benchold": "validation/baseline_benchmarks.json",
           "power": "validation/experiments/e108c/power.json", "med": "validation/input_medians.json",
           "eps": "validation/revision1/frozen_episode_scores.json",  # D-362: the held-out episodes' scored years and no-reform comparator
           # D-428: the Spokane tuning case scored once (E-196): its result and forecast records, never edited
           "e196": "validation/accuracy/e196/result.json", "e196f": "validation/accuracy/e196/forecast.json",
           "ids": "app/public/bundles/provenance.json"}  # one run ID per figure: committed_copies names the app's run (pipeline/run_ids.py)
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


def named(segs: list) -> list:
    """D-446: the same segments with each decision or experiment code written as its record's plain name (the
    submission documents carry no code; pipeline/record_names.py)."""
    def one(x):
        if not (isinstance(x, Lit) and x.kind == "ref" and CODE.fullmatch(x.text)):
            return x
        n = plain_refs(x.text)
        return Lit("ref", n) if re.search(r"\d", n) else n  # a name with digits stays a checked literal (tools/brief_check.py)
    return [one(x) for x in segs]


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
                   " inside the range (origin-safe start years, revised historical data)"]
        elif cr["id"] == 3:
            # D-362: "met" is the rule's reading (D-146: at least a tie at county level); the plain margins sit beside it
            k3 = crit(c, 3)
            parts = c.s["hum"].v(f"{k3}/parts")
            pc = next(i for i, x in enumerate(parts) if x["part"].startswith("county level"))
            ps = next(i for i, x in enumerate(parts) if x["part"].startswith("state level"))
            fig = ["met by its rule (", Lit("ref", "D-146"), "), by small margins: county mean absolute log error ", c.n("hum", f"{k3}/parts/{pc}/model", "exact"),
                   " against ", c.n("hum", f"{k3}/parts/{pc}/benchmark", "exact"), " for the three-year average (difference ",
                   c.n("hum", f"{k3}/parts/{pc}/model_minus_benchmark", "exact"), ", SE ", c.n("hum", f"{k3}/parts/{pc}/se_clustered_by_state", "exact"),
                   "); state ", c.n("hum", f"{k3}/parts/{ps}/model", "exact"), " against ", c.n("hum", f"{k3}/parts/{ps}/benchmark", "exact"),
                   " for last year (SE ", c.n("hum", f"{k3}/parts/{ps}/se_state_bootstrap", "exact"), ")"]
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
               *pct(c, "hum", f"/criteria/0/rows/{si}/coverage_80"), " of statewide outcomes fell inside the range (docs/HUMMING.md). These are back-tested on revised historical data: some inputs are later releases than those public at each start or reform date, and parameters were tuned in this project (vintage audit, ", Lit("ref", "D-245"), "). The state figure rests on three start years whose errors move together, so it is a small "
               "sample (", Lit("ref", "D-220"), "). Some groups fall short (back-test rows by group, ", Lit("ref", "D-207"), "): counties "
               "with fewer than twenty homes permitted in the five years before the start ", *pct(c, "hum", f"/criteria/0/eval_breakdowns/rows/{small}/coverage_80"),
               ", urban counties ", *pct(c, "hum", f"/criteria/0/eval_breakdowns/rows/{urban}/coverage_80"), "."])


def overview_read(c: Ctx) -> str:
    ci, _, _, _ = coverage_rows(c)
    return md(["Baseline ranges come from the tool's own errors on past years (", *pct(c, "hum", f"/criteria/0/rows/{ci}/coverage_80"),
               " of county outcomes inside on the origin-safe start years, back-tested on revised historical data)."])


def overview_coverage(c: Ctx) -> str:
    """D-4xx (docs lane): which states the published tool covers, from the app's bundle index (app/public/bundles/index.json).
    Pennsylvania is the full-depth state; every other complete state in the index is listed as working, and partial
    states are described together (statesb merge prep: the full list ran the Overview over its word limit). When every listed state is complete
    (confirmed against the index, D-545 follow-up 4) the paragraph says so in one sentence instead of listing them."""
    states = c.s["idx"].v("/states")
    pa = next(i for i, s in enumerate(states) if s["fips"] == "42")
    others = [i for i, s in enumerate(states) if s["fips"] != "42" and (s.get("coverage") or {}).get("level", "complete") == "complete"]
    partial = any((s.get("coverage") or {}).get("level") == "partial" for s in states)
    head = ["**Coverage.** ", c.text("idx", f"/states/{pa}/name"), " is covered in full depth: its four bills (each ", Lit("status", "died at the end of the 2025 to 2026 session; analyzed as a proposal"),
            "), every county, municipality and House and Senate district, and the funnel, lenses and public budgets. "]
    if not partial and len(others) == len(states) - 1:  # D-545 follow-up 4: every listed state complete (confirmed against the index)
        return md([*head, "Every other state and the District of Columbia is a working state, with statewide and district results for the "
                   "benchmark reforms but without bill-level depth; the one exception is Montana, held back as an unseen test."])
    names: list = []
    for j, i in enumerate(others):
        names += [", " if 0 < j < len(others) - 1 else (" and " if j else ""), c.text("idx", f"/states/{i}/name")]
    return md([*head, *names, " are working states: statewide and district results for the benchmark reforms, without bill-level depth. ",
               "The other listed states are partial; each page names what it lacks." if partial else ""])


def overview_mm_sensitivity(c: Ctx) -> str:
    """D-287 (Paul, 2026-10-24): the Census-basis sensitivity note beside the missing-middle and HB 2185 results."""
    # D-4xx (docs lane, economist review finding 12): "fresh and held-out tests", as in the Policy Scenario Comparison
    segs = mm_sensitivity_doc(c)[3:]
    return md(["**Missing middle and ", Lit("ref", "HB 2185"), ".** ", *segs, " ", *e191_note(c)])


def ma_e191(c: Ctx) -> str:
    """D-347: limit 66's E-191 line (the note beside D-287) with the development readings behind it."""
    e = "e191"
    return md([*e191_note(c), " The full fit chose ", c.n(e, "/estimate", "exact"), "; held out, the mean loss was ",
               c.n(e, "/loco_mean_wis_log", "dp2"), " against ", Lit("e191", "freeze-3"), "'s ", c.n(e, "/freeze3_mean_wis_log", "dp2"),
               ", and the Minneapolis fold chose the grid's lowest rate, ", c.n(e, "/folds/mpls_2040_2019/chosen", "exact"),
               ", so the rate was not identified and the development gate, written before the runs, said stop. Nothing was "
               "registered or scored, and the sealed Spokane case was not used."])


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
    segs: list = [f"Each range holds the result {range_chance()}, not a promised hit rate. Baseline "
                  "ranges are set from the tool's own errors on past years, back-tested on revised historical data; on the origin-safe start years ",
                  *pct(c, "hum", f"/criteria/0/rows/{ci}/coverage_80"), " of county outcomes fell inside. The track record for reforms "
                  "is small: every scored past reform was used during tuning, so none is an independent test (validation/calibration_card.json). "
                  f"Of the {_w(len(cases))} scored cases, the outcome fell inside the range in {_w(inside)}. "]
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
    # D-345: the published ranges since E-189 (freeze-3's, county and state alike) and the short disclosure
    e = c.s["e189"].data
    _e189_ok(c)
    card["production_ranges"] = {
        "decision": "D-345", "ranges": "freeze-3 (E-036), county and state alike",
        "statement": d345_plain(c) + " The coverage figures on this card score freeze-3's ranges, the ones production publishes.",
        "e189": {"source": E189_FILE, "primary": e["readings"]["primary"], "label": e["label"],
                 "county_coverage_80": {"d336": e["county"]["arms"]["d336"]["coverage80"], "freeze3": e["county"]["arms"]["freeze3"]["coverage80"]},
                 "county_rows": e["rows"]["county"], "states": e["rows"]["county_states"]},
    }
    # D-347: the E-191 note beside the missing-middle sensitivity (D-287); the card is JSON, so plain text
    d = c.s["e191"].data
    card["missing_middle_uptake_refit"] = {
        "decision": "D-347", "experiment": "E-191", "status": "stopped at the development gate; not registered, not scored; Spokane not used",
        "statement": e191_plain(d), "source": SOURCES["e191"],
        "readings": {"full_fit": d["estimate"], "loco_mean_wis_log": d["loco_mean_wis_log"], "freeze3_mean_wis_log": d["freeze3_mean_wis_log"],
                     "fold_choices": {k: v["chosen"] for k, v in d["folds"].items()}, "development_gate": d["development_gate"]},
        "beside": "D-287 (validation/revision1/sensitivity.json)",
    }
    # D-428: the Spokane tuning case scored once (E-196), published as it fell (its registration's fail_path)
    _e196_ok(c)
    r, f = c.s["e196"].data, c.s["e196f"].data
    card["tuning_case_scored_once"] = {
        "decision": "D-418", "experiment": "E-196", "case": r["case_id"], "role": "tuning case scored once (not blind evidence)",
        "verdict": r["readings"]["result"], "statement": plain(e196_segs(c, old=True)),
        "forecast_80pct": f["forecast_80pct"], "forecast_50pct": {"p25": f["forecast_quantiles"]["p25"], "p75": f["forecast_quantiles"]["p75"]},
        "no_reform_80pct": {k: f["benchmarks"]["no_reform_baseline_distribution"]["quantiles"][k] for k in ("p10", "p50", "p90")},
        "actual": r["readings"]["actual"], "inside_80pct": r["readings"]["inside_80pct"], "inside_50pct": r["readings"]["inside_50pct"],
        "interval_score_80": r["readings"]["d083"]["interval_score_80"],
        "no_reform_range_interval_score_80": r["readings"]["d083"]["distribution_benchmark_interval_scores_80"]["no_reform_baseline_distribution"],
        "checks": r["readings"]["d083"]["checks"], "score_label": r["score_label"],
        "source": [E196_FILE, E196F_FILE],
    }
    card["accuracy_record"] = accuracy_record(c, card)
    return json.dumps(card, indent=1, ensure_ascii=False) + "\n"


# D-362: one record of every accuracy check the card holds, each with its role (tuning cases kept apart from
# confirmatory ones), the years it scored, whether the outcome fell inside the 80% range, and the simple benchmark it
# was compared with where one is stored. Built from the card's own rows, the held-out episodes' score file and the
# E-188, E-189 and E-191 result files; nothing is computed except the first and last scored year.
ROLES = {
    "tuning": "tuning: the case's outcome was seen while the method or its settings were set, so a result inside the range is an in-sample check, not a test",
    "held_out": "held out: scored once against the frozen model on a reform not used to set it (override or production settings as stated)",
    "blind": "blind test: pre-registered before the outcome was read and scored once",
    "confirmation": "post-freeze test: registered before scoring and scored once on outcomes held out from development",
    "development": "development only: run on data already seen and stopped before registration; decides nothing",
}


MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def _first_last(years: list) -> dict:
    return {"scored_first": min(years), "scored_last": max(years)}


def accuracy_record(c: Ctx, card: dict) -> dict:
    rows: list[dict] = []
    for r in card["retrocasts"]:
        nr = r["no_reform_comparator"]
        rows.append({"id": r["case"], "role": "tuning", "kind": "past reform, re-run as of its date", **_first_last(r["scored_years"]),
                     "inside_80pct": r["inside_80pct"], "interval_score_80": r["proper_scores"]["interval_score_80"],
                     "naive_benchmark": {"what": nr["what"], "reading": nr["reading"]}})
    eps = c.s["eps"].data["episodes"]
    for k in card["register_v2_episodes"]["episodes"]:
        e = eps[k]
        rows.append({"id": k, "role": "held_out", "kind": f"held-out reform ({e['settings']})", **_first_last(e["years"]),
                     "inside_80pct": e["frozen"]["inside_80"], "interval_score_80": e["frozen"]["interval_score_80"],
                     "naive_benchmark": {"what": "the frozen model's own no-reform baseline for the same area and years",
                                         "interval_score_80": e["no_reform_baseline"]["interval_score_80"], "inside_80pct": e["no_reform_baseline"]["inside_80"]}})
    for f in card["fresh_cases"]["cases"]:
        rows.append({"id": f["case"], "role": "blind", "kind": "blind test", **_first_last(f["scored_years"]), "inside_80pct": f["inside_80pct"],
                     "interval_score_80": f["proper_scores"]["interval_score_80"], "verdict": f["verdict"].split(":")[0],
                     "naive_benchmark": {"what": "interval scores of the simple benchmarks scored with the case (pre-registered)",
                                         "interval_score_80": f["benchmark_interval_scores_80"]}})
    e8, e9, e1 = c.s["e188"].data, c.s["e189"].data, c.s["e191"].data
    cal = lambda w, lvl: {k: e8["humming_criteria"][w]["freeze3"]["1_calibration"][lvl][k] for k in ("coverage_80", "coverage_50")}  # noqa: E731
    rows.append({"id": "E-188", "role": "confirmation", "kind": "freeze-4 candidate against freeze-3, county origins 1995 to 2004 (D-332)",
                 "scored_window": "years 1 to 5 and years 2 to 6 after each origin", "verdict": e8["verdict"],
                 "freeze3_coverage": {w: {"county": cal(w, "county"), "state": cal(w, "state")} for w in ("y1_5", "y2_6")},
                 "naive_benchmark": {"what": "none in the range check; the candidate was scored against freeze-3 (the simple benchmarks are scored on these origins in docs/HUMMING.md, criterion three)"},
                 "source": E188_FILE})
    a9 = lambda lvl: {k: e9[lvl]["arms"]["freeze3"][k] for k in ("coverage80", "coverage50", "median_log_error", "wis")}  # noqa: E731
    rows.append({"id": "E-189", "role": "confirmation", "kind": "freeze-3 and D-336 county ranges on 2026 county permits (D-337, D-345); not fully blind (D-339)",
                 "scored_window": f"2026, January to {MONTHS[e9['month'] - 1]} (year to date, one partial year)", "verdict": e9["readings"]["primary"],
                 "freeze3": {"county": a9("county"), "state": a9("state")}, "county_rows": e9["rows"]["county"], "states": e9["rows"]["states"],
                 "naive_benchmark": {"what": "none: E-189 registered no simple-benchmark arm, so it cannot say whether the ranges' medians beat last year's count; its two arms share one median"},
                 "source": E189_FILE})
    rows.append({"id": "E-191", "role": "development", "kind": "missing-middle uptake refit on the three tuning cases, each held out in turn (D-346, D-347)",
                 "scored_window": "development data only (the scored years of Minneapolis, Portland and Austin)", "verdict": e1["development_gate"],
                 "naive_benchmark": {"what": "freeze-3's own rate, the comparator of the development gate", "freeze3_mean_wis_log": e1["freeze3_mean_wis_log"],
                                     "refit_mean_wis_log": e1["loco_mean_wis_log"]},
                 "source": SOURCES["e191"]})
    t = card["tuning_case_scored_once"]  # D-428: E-196, the Spokane tuning case scored once
    rows.append({"id": t["case"], "role": "tuning", "kind": "tuning case, scored once against freeze-5 as pre-registered (not blind evidence)",
                 "scored_first": c.s["e196f"].data["forecast_quantity"]["years"][0], "scored_last": c.s["e196f"].data["forecast_quantity"]["years"][1],
                 "inside_80pct": t["inside_80pct"], "interval_score_80": t["interval_score_80"], "verdict": t["verdict"],
                 "naive_benchmark": {"what": "interval scores of the simple benchmarks scored with the case (pre-registered)",
                                     "interval_score_80": {**c.s["e196"].data["readings"]["d083"]["benchmark_interval_scores_80"],
                                                           **c.s["e196"].data["readings"]["d083"]["distribution_benchmark_interval_scores_80"]}},
                 "source": E196_FILE})
    return {"decision": "D-362", "roles": ROLES,
            "description": "Every accuracy check on this card in one list: its role (tuning cases apart from confirmatory ones), the years it scored, "
                           "whether the outcome fell inside the 80% range and the simple benchmark it was compared with where one is stored. Copied "
                           "from the rows above, validation/revision1/frozen_episode_scores.json and the E-188, E-189, E-191 and E-196 result files.",
            "rows": rows}


ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"]


# D-234: each run ID the Overview quotes is generated from its run file (typed IDs went stale at the freeze). One block
# per ID, so the bill names around them stay in the hand-written text.
RUN_ID_BLOCKS = {"overview_run_id_pa": "run", "overview_run_id_nh": "nh", "overview_run_id_hb2186": "hb2186",
                 "overview_run_id_sb1346": "sb1346", "overview_run_id_hb2185": "hb2185", "overview_run_id_levers": "levers"}


def run_id_block(src: str):
    def block(c: Ctx) -> str:
        return md([c.rid(src)])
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


def _iv(old: bool) -> list:
    """Range words (Paul's ruling, 2026-12-11): ranges are not called "80%"; the registered documents keep their wording."""
    return [Lit("interval", "80%"), " "] if old else []


def e188_improved(c: Ctx, old: bool = False) -> list:
    return ["Some measures improved. County WIS for ", Lit("e188", "years 1 to 5"), " was ", c.n("e188", "/gate_result/G1/y1_5/gain", "pct", dp=0),
            " lower. County ", *_iv(old), "ranges held ", _cov(c, "y1_5", "champion", "county"), " and ",
            _cov(c, "y2_6", "champion", "county"), " of outcomes (", F3W, ": ", _cov(c, "y1_5", "freeze3", "county"), " and ",
            _cov(c, "y2_6", "freeze3", "county"), "), and state ", *_iv(old), "ranges held ", _cov(c, "y1_5", "champion", "state"),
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


def e188_production(c: Ctx, old: bool = False) -> list:
    return ["New evidence about the published model: on county origins ", Lit("e188", "1995 to 2004"), ", ", F3W, "'s ", *_iv(old), "ranges held ",
            _cov(c, "y1_5", "freeze3", "county"), " of county outcomes and ", _cov(c, "y1_5", "freeze3", "state"), " of state outcomes for ",
            Lit("e188", "years 1 to 5"), ", and ", _cov(c, "y2_6", "freeze3", "county"), " and ", _cov(c, "y2_6", "freeze3", "state"),
            " for ", Lit("e188", "years 2 to 6"), ". At state level that is below the ", Lit("e188", "70 to 90%"),
            " band: in a period that runs into a bust, ", F3W, "'s state ranges are too narrow. This is a limit of the ", F3W, " ranges; on the later origins of docs/HUMMING.md "
            "(criterion one) the same state ranges hold more than the band. The published medians and ranges are ", F3W,
            "'s (", Lit("ref", "D-345"), "; ", Lit("ref", "limit 72"), ")."]


def ma_e188(c: Ctx, old: bool = False) -> str:
    f = _e188_checks_ok(c)
    return md(e188_core(c) + e188_improved(c, old) + e188_ablations(c, f) + e188_readings(c) + e188_production(c, old))


def e188_registration(c: Ctx) -> str:
    """The registration document's section 9 keeps the wording it was written in (registered texts are not reworded)."""
    return ma_e188(c, old=True)


def e188_disclosures(c: Ctx) -> str:
    """The same text in docs/DISCLOSURES.md, with plain record names in place of the codes (D-446)."""
    f = _e188_checks_ok(c)
    core = e188_core(c)
    if core[0] != Lit("ref", "E-188"):
        raise SystemExit("e188_core no longer opens with the experiment code: rewrite e188_disclosures")
    core = ['The fourth model freeze check (test record "fourth model freeze, scored once")'] + core[1:]
    return md(named(core + e188_improved(c) + e188_ablations(c, f) + e188_readings(c) + e188_production(c)))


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


# ------------------------------------------------------------------------------------------- D-345 ranges

# D-345: E-189 (scored once, validation/accuracy/e189_result.json, never edited) read the D-336 county ranges as
# inconsistent with the registered bar, so production returned to freeze-3's ranges (the pre-declared fallback, guard G-C).
# One short disclosure wherever ranges are explained; every figure is an anchor into the result.
E189_FILE = "validation/accuracy/e189_result.json"


def _e189_ok(c: Ctx) -> None:
    """The facts the D-345 text states in words; a different result stops the generator (rewrite the text)."""
    e = c.s["e189"]
    if e.v("/experiment") != "E-189" or e.v("/readings/primary") != "inconsistent" or e.v("/readings/P1_d336_county_coverage80_in_70_90") != "inconsistent":
        raise SystemExit(f"{E189_FILE} does not read the D-336 county ranges as inconsistent: rewrite the D-345 text")
    d3, f3 = e.v("/county/arms/d336/coverage80"), e.v("/county/arms/freeze3/coverage80")
    if not d3 > 0.9:
        raise SystemExit("E-189: D-336 county 80% coverage is not above 90%: rewrite the D-345 text (too wide)")
    if not 0.9 < f3 < d3:
        raise SystemExit("E-189: freeze-3 county 80% coverage is not just above 90% and below D-336's: rewrite the D-345 text (also slightly wide)")


def d345_segs(c: Ctx) -> list:
    _e189_ok(c)
    return ["County ranges were briefly ", Lit("ref", "D-336"), " (", Lit("ref", "D-341"), "). ", Lit("ref", "E-189"), " found them too wide on ",
            Lit("e189", "2026 county permits"), " (", c.n("e189", "/county/arms/d336/coverage80", "pct", dp=1), " of outcomes inside the range, above the ", Lit("e188", "70 to 90%"), " bar), so ", F3W, " ranges were restored (", Lit("ref", "D-345"),
            "). ", Lit("e189", "Freeze-3"), "'s own county coverage was ", c.n("e189", "/county/arms/freeze3/coverage80", "pct", dp=1), ", also slightly wide."]


def d345_ranges(c: Ctx) -> str:
    return md(d345_segs(c))


def d345_plain(c: Ctx) -> str:
    """The same sentence as plain text (the calibration card is JSON, not an anchored document; the card is a record and keeps
    its wording, so the range words of 2026-12-11 are not applied here)."""
    e = c.s["e189"]
    return (f"County ranges were briefly D-336 (D-341). E-189 found them too wide on 2026 county permits ({100 * e.v('/county/arms/d336/coverage80'):.1f}% "
            "of outcomes inside the 80% range, above the 70 to 90% bar), so freeze-3 ranges were restored (D-345). Freeze-3's own county coverage was "
            f"{100 * e.v('/county/arms/freeze3/coverage80'):.1f}%, also slightly wide.")


d345_weakness = d345_ranges


def d345_disclosures(c: Ctx) -> str:
    """The same sentence in docs/DISCLOSURES.md, with plain record names in place of the codes (D-446)."""
    segs = d345_segs(c)
    if segs[:6] != ["County ranges were briefly ", Lit("ref", "D-336"), " (", Lit("ref", "D-341"), "). ", Lit("ref", "E-189")]:
        raise SystemExit("d345_segs no longer opens as the Disclosures copy expects: rewrite d345_disclosures")
    return md(named(["County ranges were briefly those of the range layer (decision records \"range layer adopted for ranges only\" and "
                     "\"range layer narrowed to county ranges\"). The county permits check (", Lit("ref", 'test record "2026 county permits check, scored once"'),
                     ")"] + segs[6:]))


# ------------------------------------------------------------------------------------------- range reliability (D-362)

# D-362: one disclosure of how often the published ranges held outcomes, read from the three evidence sets that score
# them (the back-test of docs/HUMMING.md, the E-188 confirmation origins and the 2026 county permits of E-189), at both
# range levels, by county size, and with what is not measurable at state level. Every figure is an anchor; the words
# that describe directions are checked against the files first, so a different result stops the generator.
E188_F3 = "/humming_criteria/y1_5/freeze3/1_calibration"
NYM_TEXT = "not yet measurable"
Y26 = Lit("e189", "2026")
SIZE_WORDS = (("under 20", "fewer than twenty homes"), ("20 to 100", "twenty to one hundred"),
              ("over 100 to 1,000", "over one hundred to one thousand"), ("over 1,000", "over one thousand"))


def _reliability_facts(c: Ctx) -> dict:
    """The directions the D-362 text states in words; any change stops the generator (rewrite the text)."""
    ci, si, _, _ = coverage_rows(c)
    h, e8, e9 = c.s["hum"].data["criteria"][0]["rows"], c.s["e188"].data, c.s["e189"].data
    cal = e8["humming_criteria"]["y1_5"]["freeze3"]["1_calibration"]["county"]
    county = {"back": (h[ci]["coverage_80"], h[ci]["coverage_50"]), "e188": (cal["coverage_80"], cal["coverage_50"]),
              "e189": (e9["county"]["arms"]["freeze3"]["coverage80"], e9["county"]["arms"]["freeze3"]["coverage50"])}
    for k, (c80, c50) in county.items():
        if k != "e189" and not (c80 < 0.8 and c50 < 0.5 and (0.5 - c50) > (0.8 - c80)):
            raise SystemExit(f"D-362: county coverage in {k} is not short at both levels with the 50% range further short: rewrite the text")
        if k == "e189" and not (c80 > 0.8 and c50 > 0.5 and (c50 - 0.5) > (c80 - 0.8)):
            raise SystemExit("D-362: 2026 county coverage is not over at both levels with the 50% range further over: rewrite the text")
    parts4 = c.s["hum"].data["criteria"][3]["parts"]
    sp = next(i for i, x in enumerate(parts4) if x["part"].startswith("baseline state five-year totals"))
    e9s = e9["state"]["arms"]["freeze3"]
    if not (parts4[sp]["median_signed_log_error"] > 0 and e9s["median_log_error"] < 0 and e9s["intervals95"]["median_log_error"][1] < 0):
        raise SystemExit("D-362: the state median no longer runs low in the back-test and high in 2026: rewrite the text")
    p6 = c.s["hum"].data["criteria"][1]["parts"][6]
    if not (p6["part"] == "state interval score vs benchmarks" and p6["status"] == NYM_TEXT and "dependence" in p6["reason"]):
        raise SystemExit("D-362: the state interval-score comparison is no longer 'not yet measurable': rewrite the text")
    sz = e9["groups"]["size_band"]
    if not sz["under_20"]["freeze3"]["coverage80"] < sz["over_1000"]["freeze3"]["coverage80"]:
        raise SystemExit("D-362: in 2026 the smallest counties no longer have the lowest 80% coverage: rewrite the text")
    rb = c.s["bench"].data["by_size_band"]["under_20"]["forecasters"]
    if not (rb["model"]["coverage_80"] < rb["last3"]["coverage_80"] and rb["last1"]["mase_median"] < rb["model"]["mase_median"]):
        raise SystemExit("D-362: the small-county benchmark comparison changed: rewrite the text")
    if [x["id"] for x in c.s["hum"].data["criteria"][:4]] != [1, 2, 3, 4]:
        raise SystemExit("D-362: humming criteria moved; update the pointers")
    return {"ci": ci, "si": si, "state_bias_part": sp}


def reliability_sets(c: Ctx, f: dict) -> list:
    """County and state coverage at both range levels in the three evidence sets, and the shape it shows."""
    ci, si = f["ci"], f["si"]
    o = "/criteria/0/leak_free_origins/origins"
    hp = lambda r, k: c.n("hum", f"/criteria/0/rows/{r}/{k}", "pct", dp=1)  # noqa: E731
    e8 = lambda lvl, k: c.n("e188", f"{E188_F3}/{lvl}/{k}", "pct", dp=1)  # noqa: E731
    e9 = lambda lvl, k: c.n("e189", f"/{lvl}/arms/freeze3/{k}", "pct", dp=1)  # noqa: E731
    return ["How often the published (", F3W, ") ranges held outcomes depends on the evidence set, and the two range levels move apart. County ranges and their ",
            Lit("interval", "50%"), " ranges held ", hp(ci, "coverage_80"), " and ", hp(ci, "coverage_50"),
            " of outcomes in the back-test (start years ", c.n("hum", o + "/0", "str"), ", ", c.n("hum", o + "/1", "str"), " and ", c.n("hum", o + "/2", "str"),
            ", revised historical data), ", e8("county", "coverage_80"), " and ", e8("county", "coverage_50"), " on the ", Lit("ref", "E-188"),
            " confirmation origins (", Lit("e188", "1995 to 2004"), ", ", Lit("e188", "years 1 to 5"), "), and ", e9("county", "coverage80"), " and ",
            e9("county", "coverage50"), " on ", Lit("e189", "2026 county permits"), " (", Lit("ref", "E-189"), ", one partial year). State ranges held ",
            hp(si, "coverage_80"), " and ", hp(si, "coverage_50"), " in the back-test, ", e8("state", "coverage_80"), " and ", e8("state", "coverage_50"),
            " on the confirmation origins, and ", e9("state", "coverage80"), " and ", e9("state", "coverage50"), " in ", Y26, " (",
            c.n("e189", "/rows/states", "int"), " states). At county level the ", Lit("interval", "50%"), " ranges miss their level by more than the ranges themselves in every set: further short in the back-test and on the confirmation origins, further over in ", Y26, ". "
            "That points to the shape of the ranges, not only their width. The same ranges run short in one period and wide in another, so a range is not a tested promise that four outcomes in five fall inside; the calibration and PIT charts are in "
            "docs/HUMMING.md (criterion one). "]


def reliability_small(c: Ctx) -> list:
    """Small and near-zero counties: where county ranges fail, on every evidence set that reports county size."""
    eb = c.s["hum"].v("/criteria/0/eval_breakdowns/rows")
    idx = {x["bin"]: i for i, x in enumerate(eb) if x["breakdown"].startswith("county size")}
    segs: list = ["Small counties are where county ranges fail. In the back-test by county size (homes permitted in the five years before the start; ",
                  Lit("ref", "D-207"), "), ranges held "]
    for j, (b, words) in enumerate(SIZE_WORDS):
        if j:
            segs.append(", " if j < len(SIZE_WORDS) - 1 else " and ")
        segs += [c.n("hum", f"/criteria/0/eval_breakdowns/rows/{idx[b]}/coverage_80", "pct", dp=1), " in counties with ", words]
    bb = "/by_size_band/under_20/forecasters"
    segs += [". In the rolling back-test the model's ranges in the smallest counties held ",
             c.n("bench", f"{bb}/model/coverage_80", "pct", dp=1), ", fewer than the three-year average's (", c.n("bench", f"{bb}/last3/coverage_80", "pct", dp=1),
             "), and last year's count had the lower median scaled error there (", c.n("bench", f"{bb}/last1/mase_median", "dp2"), " against ",
             c.n("bench", f"{bb}/model/mase_median", "dp2"), "). In ", Y26, " every band ran wide but the order held: ",
             c.n("e189", "/groups/size_band/under_20/freeze3/coverage80", "pct", dp=1), " in the smallest band against ",
             c.n("e189", "/groups/size_band/over_1000/freeze3/coverage80", "pct", dp=1), " in the largest, and ", c.n("e189", "/county/arms/freeze3/zeros", "int"),
             " of the ", c.n("e189", "/county/arms/freeze3/rows", "int"), " counties scored had no permits. The scaled error is not defined for a county with a "
             "flat history, so ", c.n("benchold", "/all/mase_counties", "int"), " of ", c.n("benchold", "/all/counties", "int"),
             " county rows carry it. Errors are measured on log((actual + one)/(estimate + one)) while ranges are mapped on the median's own scale (",
             Lit("ref", "limit 58"), "). "]
    return segs


def reliability_state(c: Ctx, f: dict) -> list:
    """State ranges: no proper-score comparison, few independent periods, and a median that changed sign."""
    return ["State ranges have no proper-score comparison with a simple benchmark: the benchmarks have county ranges only, and a state range for them "
            "would need a dependence assumption between counties that is not defined (", c.text("hum", "/criteria/1/parts/6/status"),
            ", criterion two). The back-test state figure rests on three start years whose five-year windows overlap (", Lit("ref", "D-220"),
            "). The state median ran low in the back-test (median signed log error ",
            c.n("hum", f"/criteria/3/parts/{f['state_bias_part']}/median_signed_log_error", "dp2"), ", where a positive value means the model ran low) and high in ", Y26, " (",
            c.n("e189", "/state/arms/freeze3/median_log_error", "dp2"), ", bootstrap interval ", c.n("e189", "/state/arms/freeze3/intervals95/median_log_error/0", "dp2"),
            " to ", c.n("e189", "/state/arms/freeze3/intervals95/median_log_error/1", "dp2"), "; the state readings there are not fully blind, ", Lit("ref", "D-339"), ")."]


def reliability(c: Ctx) -> str:
    f = _reliability_facts(c)
    return md(reliability_sets(c, f) + reliability_small(c) + reliability_state(c, f))


ma_reliability = reliability_weakness = reliability


# ------------------------------------------------------------------------------------------- methods limits (D-362)

def ma_placebo_power(c: Ctx) -> str:
    """The placebo design of the effect checks has little power at the expected effect sizes (E-108c)."""
    rows = c.s["power"].v("/rows")
    if any(r["powered"] for r in rows) or c.s["power"].v("/powered_rows") != [] or any(r["centring"]["main"]["median"] >= 0 for r in rows):
        raise SystemExit("D-362: E-108c now has a powered row or a non-negative placebo median: rewrite the placebo-power text")
    key = lambda i: rows[i]["expected_over_mde_placebo"]  # noqa: E731
    lo, hi = min(range(len(rows)), key=key), max(range(len(rows)), key=key)
    neg = min(range(len(rows)), key=lambda i: rows[i]["centring"]["main"]["median"])
    return md(["In ", Lit("ref", "E-108c"), " the effect a case or pool is expected to show is ", c.n("power", f"/rows/{lo}/expected_over_mde_placebo", "dp2"), " to ",
               c.n("power", f"/rows/{hi}/expected_over_mde_placebo", "dp2"), " times the smallest effect its placebo distribution could detect, so no case or pool "
               "is powered, and every placebo median is below zero (down to ", c.n("power", f"/rows/{neg}/centring/main/median", "dp2"),
               " of the pre-period level). An \"inconclusive\" label from this design is a property of the design, not a finding about the reforms: it neither "
               "supports nor weakens a lever."])


def ma_parking_restated(c: Ctx) -> str:
    """Limit 55 and the share-of-the-old-minimum structure, restated together (no model change)."""
    i = next(j for j, p in enumerate(c.s["med"].v("/parameters")) if p["id"] == "parking_cost_per_space")
    # D-459: the stated centre and the median of the draws now agree (fixed at the source, Paul, 2026-12-10)
    return md(["The cost per parking space has a stated centre of ", c.n("med", f"/parameters/{i}/stated_central", "int"), " dollars, and the median of its draws, "
               "which the parking results reflect, is the same ", c.n("med", f"/parameters/{i}/draw_median", "int"), " dollars (", Lit("ref", "limit 55"),
               "). After a repeal the spaces still built are a share of the old minimum (spaces required times one minus the share dropped; ",
               Lit("ref", "limit 10"), " and ", Lit("ref", "limit 11"), "), not a level set by demand, so a stricter old minimum leaves more spaces built after "
               "the repeal and can make the repeal worth less in the missing-middle path. This structure is disclosed, not changed."])


# ------------------------------------------------------------------------------------------- the Overview's fiscal note (D-362)

def overview_fiscal(c: Ctx) -> str:
    """The Public budgets panel (D-354 to D-358), described once, so the Overview no longer says fiscal effects are not estimated."""
    return md(["**Public budgets (supporting insight; ", Lit("ref", "D-354"), " to ", Lit("ref", "D-358"), ").** For Pennsylvania, New Hampshire, Indiana, Kansas and Oklahoma a Public budgets "
               "panel shows the yearly revenue and service costs the homes in each published run would bring, separately for the county, the municipalities, "
               "the school districts and the state, as ranges from the run's homes under stated inputs. The state line counts revenue only and state costs are not counted, so no state net is "
               "shown, and no net across levels is made. The default reading counts residents of reform-added homes at an assumed share new to the county, "
               "uses average cost and leaves out aid the state treats as fixed; the every-occupant reading and labelled sensitivities (marginal cost, market "
               "value) sit beside it. House and Senate districts are budgeted draw by draw: each district's homes from each county part, in each draw, "
               "times that county's per-home revenue and cost in the same draw, so a district's range is a joint one, labelled \"shared from the county "
               "by the district's share of added homes\"; district medians do not add up to the county median. The fee benchmark is also budgeted on "
               "documented local fees. Kansas and Oklahoma use published tax rates; New Hampshire's state line counts its statutory transfer tax and "
               "says it levies no sales or wage tax; Indiana's rates are not read (its sites bar automated use), and each Indiana tax line says so. "
               "These ranges come from assumed inputs and have not been tested against actual budgets; the consistency check is not "
               "validation. Capital costs of schools, roads and water or sewer capacity are not estimated. Homes stay the "
               "headline (docs/WEAKNESSES.md, ", Lit("ref", "W12"), ")."])


# ------------------------------------------------------------------------------------------- E-196 result (D-428)

# D-428: the Spokane tuning case, scored once against freeze-5 (E-196, D-418; validation/accuracy/e196/result.json and
# forecast.json, never edited), published as it fell wherever its registration's fail_path names: the calibration card,
# docs/DISCLOSURES.md and docs/WEAKNESSES.md and, from D-430, Model and Assumptions limit 99. Plain words, no codes.
E196_FILE = "validation/accuracy/e196/result.json"
E196F_FILE = "validation/accuracy/e196/forecast.json"
FREEZE5 = Lit("e196", "freeze-5")


def _e196_ok(c: Ctx) -> None:
    """The facts the text states in words; a different record stops the generator (rewrite the text)."""
    r, f = c.s["e196"], c.s["e196f"]
    rd = r.v("/readings")
    chk = rd["d083"]["checks"]
    lo, hi = f.v("/forecast_80pct/p10"), f.v("/forecast_80pct/p90")
    nq = f.v("/benchmarks/no_reform_baseline_distribution/quantiles")
    act, med, nmed = rd["actual"], f.v("/forecast_80pct/p50"), f.v("/benchmarks/no_reform_baseline_median/value")
    ok = (r.v("/experiment") == "E-196" and r.v("/stub") is False and rd["result"] == "FAIL" and rd["d083"]["verdict"] == "fail"
          and rd["inside_80pct"] and rd["inside_50pct"] and lo <= act <= hi
          and f.v("/forecast_quantiles/p25") <= act <= f.v("/forecast_quantiles/p75") and nq["p10"] <= act <= nq["p90"]
          and abs(act - med) < abs(act - nmed)
          and chk["abs_log_error_at_most"] and chk["interval_score_beats_both_benchmarks"] and chk["pit_inside"]
          and not chk["interval_score_beats_no_reform_distribution"]
          and rd["d083"]["interval_score_80"] == hi - lo and rd["d083"]["distribution_benchmark_interval_scores_80"]["no_reform_baseline_distribution"] == nq["p90"] - nq["p10"]
          and hi - lo > nq["p90"] - nq["p10"] and f.v("/forecast_quantity/years") == [2023, 2025])
    if not ok:
        raise SystemExit(f"{E196_FILE} does not record the FAIL the Spokane text states (inside both ranges, median closer, wider range scored worse): rewrite it")


def e196_segs(c: Ctx, old: bool = False) -> list:
    """old: the calibration card's stored statement keeps the wording it was recorded in."""
    _e196_ok(c)
    d = "/readings/d083"
    return ["Spokane, a tuning case, was scored once against ", FREEZE5, " as pre-registered: homes in ", Lit("lim", "2 to 4"),
            " unit buildings permitted in the City of Spokane in ", Lit("e196", "2023 to 2025"), ", forecast as of mid-", Lit("e196", "2022"),
            " from data before its reform. The verdict is FAIL. The actual count, ", c.n("e196", "/readings/actual", "int"), ", fell inside both the ", *_iv(old), "range (", c.n("e196f", "/forecast_80pct/p10", "int"), " to ", c.n("e196f", "/forecast_80pct/p90", "int"),
            ") and the ", Lit("interval", "50%"), " range (", c.n("e196f", "/forecast_quantiles/p25", "int"), " to ", c.n("e196f", "/forecast_quantiles/p75", "int"),
            "), and the with-reform median, ", c.n("e196f", "/forecast_80pct/p50", "int"), ", was closer to it than the no-reform median, ",
            c.n("e196f", "/benchmarks/no_reform_baseline_median/value", "int"), ". But the with-reform ", *_iv(old), "range scored ",
            c.n("e196", f"{d}/interval_score_80", "int"), " against the no-reform range's ",
            c.n("e196", f"{d}/distribution_benchmark_interval_scores_80/no_reform_baseline_distribution", "int"),
            " (lower is better): both held the actual, and the with-reform range was wider, so the last of the four checks in the pass rule failed. "
            "Spokane's earlier figures informed a production setting (how fast missing-middle building ramps up) before the case was sealed, so even "
            "a pass would not have been blind evidence. The score is directional: the ranges are set for five-year totals and the score reads three "
            "years. Production stays ", FREEZE5, " as tagged; nothing is retuned or rescored on Spokane, and any rebuild of the missing-middle "
            "layer is registered fresh and checked on unseen evidence."]


def e196_disclosures(c: Ctx) -> str:
    return md(e196_segs(c) + [" Sources: ", Lit("ref", E196_FILE), " and ", Lit("ref", E196F_FILE), "."])


def ma_e196(c: Ctx) -> str:
    """D-430: the Spokane result in Model and Assumptions' limits, as the registration's fail_path names (limit 99)."""
    return md(e196_segs(c) + [" Sources: ", Lit("ref", E196_FILE), " and ", Lit("ref", E196F_FILE), "."])


def e196_weakness(c: Ctx) -> str:
    """No reform case scored once has passed: the two fresh cases (calibration card) and Spokane (E-196)."""
    _e196_ok(c)
    cases = c.s["card"].v("/fresh_cases/cases")
    want = {"raleigh_missing_middle_2021": 0, "grand_rapids_housing_now_2018": 1}
    for case, i in want.items():
        if cases[i]["case"] != case or not cases[i]["verdict"].startswith("FAIL"):
            raise SystemExit(f"calibration card: {case} is not recorded as FAIL at position {i}: rewrite the no-pass text")
    if (cases[0]["inside_80pct"] or not cases[0]["actual"] < cases[0]["forecast_80pct"]["p10"] or not cases[1]["inside_80pct"]
            or not cases[1]["forecast_80pct"]["p50"] > cases[1]["actual"] or cases[1]["d083_checks"]["interval_score_beats_no_reform_distribution"]):
        raise SystemExit("calibration card: the fresh cases' inside-range readings differ from the no-pass text: rewrite it")
    fc = lambda i, k: c.n("card", f"/fresh_cases/cases/{i}/{k}", "int")  # noqa: E731
    return md(["No reform case scored once has passed. Raleigh's missing-middle rules (a fresh case, scored blind) failed: the actual, ",
               fc(0, "actual"), ", fell below its range (", fc(0, "forecast_80pct/p10"), " to ", fc(0, "forecast_80pct/p90"),
               "). Grand Rapids's zoning changes (a fresh case, scored blind) failed: the actual, ", fc(1, "actual"), ", fell inside the range (",
               fc(1, "forecast_80pct/p10"), " to ", fc(1, "forecast_80pct/p90"), "), but the median, ", fc(1, "forecast_80pct/p50"),
               ", ran high and the range scored worse than the no-reform range. Spokane (a tuning case, so not blind) failed: the actual, ",
               c.n("e196", "/readings/actual", "int"), ", fell inside the range (", c.n("e196f", "/forecast_80pct/p10", "int"), " to ",
               c.n("e196f", "/forecast_80pct/p90", "int"), ") and the median was closer than the no-reform one, but the range was wider than the "
               "no-reform range and scored worse. So the reform layers have no passed test on a reform scored once: every reform figure is a "
               "model estimate whose direction past cases support only in part. Sources: ", Lit("ref", "validation/calibration_card.json"),
               " (fresh_cases) and ", Lit("ref", E196_FILE), "."])


BLOCKS = {OVERVIEW: {**{name: run_id_block(src) for name, src in RUN_ID_BLOCKS.items()}, "overview_humming": overview_humming, "overview_range": overview_range, "overview_read": overview_read,
                     "overview_sobol": overview_sobol, "overview_mm_sensitivity": overview_mm_sensitivity, "overview_fiscal": overview_fiscal,
                     "overview_coverage": overview_coverage},
          MA: {"ma_retrocasts": ma_retrocasts, "ma_terms_limit": ma_terms_limit, "ma_builder_g0": ma_builder_g0, "ma_e188": ma_e188, "ma_d345": d345_ranges, "ma_e191": ma_e191,
               "ma_reliability": ma_reliability, "ma_placebo_power": ma_placebo_power, "ma_parking_restated": ma_parking_restated, "ma_e196": ma_e196},
          PARTA: {"parta_terms": parta_terms},
          V2SPEC: {"v2_truth_terms": v2_truth_terms},
          F4REG: {"e188_registration": e188_registration}, F4IMP: {"e188_implementation": e188_implementation},
          DISCLOSURES: {"e188_disclosures": e188_disclosures, "d345_disclosures": d345_disclosures, "e196_disclosures": e196_disclosures},
          WEAKNESSES: {"e188_weakness": e188_weakness, "d345_weakness": d345_weakness, "reliability_weakness": reliability_weakness,
                       "e196_weakness": e196_weakness}}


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


# D-426: the Overview is a submission document, so its shown text carries no decision or experiment codes (the freeze-5
# documents rule the Policy Scenario Comparison already follows). The codes behind each section are listed in
# docs/overview-appendix/records.md. Applied to the whole file on every render, so a block or a hand edit cannot bring
# one back; code blocks and HTML comments (the gen markers) are left as written.
_CODE = r"[DE]-\d+[a-z]?"
_GONE = "\x00"
_CODE_RUNS = [
    (re.compile(r'<span class="k" data-lit="ref">' + _CODE + r"</span>"), _GONE),
    (re.compile(r"(?<![\w/.-])" + _CODE + r"(?![\w-])"), _GONE),
    (re.compile(r"\x00(?:\s*(?:to|and)\s*\x00)+"), _GONE),                       # a range of codes ("D-377 to D-404")
    (re.compile(r" ?\(\s*\x00(?:\s*[,;]\s*\x00)*\s*\)"), ""),                 # a parenthesis holding only codes
    (re.compile(r"\(\s*\x00(?:\s*[,;]\s*\x00)*\s*[,;]\s*"), "("),             # codes opening a parenthesis
    (re.compile(r"\s*[,;]\s*\x00(?:\s*[,;]\s*\x00)*(?=\s*[)|]|\s*$)", re.M), ""),  # codes closing a parenthesis or a cell
    (re.compile(r"\x00(?:\s*,\s*\x00)*\s*[,;] ?"), ""),                      # codes opening a list
    (re.compile(r" \x00(?=[ ,.;:)])"), ""),                                   # a code left in running text
    (re.compile(r"\x00 ?"), ""),
]
_COMMENT = re.compile(r"(<!--.*?-->)", re.S)


def without_codes(text: str) -> str:
    """The text with every decision or experiment code removed and the punctuation it leaves tidied."""
    out, fence = [], False
    for line in text.split("\n"):
        if line.strip().startswith("```"):
            fence = not fence
        elif not fence:
            parts = _COMMENT.split(line)
            for k in range(0, len(parts), 2):  # even parts lie outside comments
                for pat, rep in _CODE_RUNS:
                    parts[k] = pat.sub(rep, parts[k])
            line = "".join(parts)
        out.append(line)
    return "\n".join(out)


def render(path: Path, c: Ctx) -> str:
    text = path.read_text()
    for name, fn in BLOCKS[path].items():
        pat = re.compile(rf"(<!-- gen:{name} start -->\n)(.*?)(\n<!-- gen:{name} end -->)", re.S)
        if not pat.search(text):
            raise SystemExit(f"{path.name}: block {name} not found")
        body = fn(c)
        text = pat.sub(lambda m: m.group(1) + body + m.group(3), text)
    if path == OVERVIEW:
        text = without_codes(overview_run_figures(text, c))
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
