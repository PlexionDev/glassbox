"""Freeze-5 figure-diff rules (tools/f5_figure_diff.py): which decision row explains each published change since freeze-3.3.

Each rule is (reason id, file glob, JSON Pointer regex, decision rows, plain reason). The first rule that matches a changed
number (or an added or removed file, pointer "/(file added)" or "/(file removed)") explains it. Rules are written from
the decision rows, narrow first; a change no rule matches is reported as having no recorded reason, and the rules are
never widened to absorb one without a decision row that explains it.
"""
from __future__ import annotations

ADDED = r"^/\(file added\)$"


def load(rule) -> None:
    # --- new bundle families of the F5 lanes (files that did not exist at freeze-3.3)
    rule("f5_funnel_files", "app/public/bundles/pa/funnel_geo/*", ADDED, "D-391, D-405, D-406", "Funnel bundle (Unlocked, Fits, Likely built) added by lane U/F")
    rule("f5_pencils_files", "app/public/bundles/*/pencils/*", ADDED, "D-389, D-401, D-403", "Pencils observed-measure bundles added (Pennsylvania and New Hampshire)")
    rule("f5_lens_files", "app/public/bundles/pa/lenses/*", ADDED, "D-397", "Five Lenses bundle added by lane L")
    rule("f5_lever_shards", "app/public/bundles/pa/levers_blocks/*", ADDED, "D-387, D-406", "The F5 lever file's per-run blocks, in shards under 5 MB")
    rule("f5_fiscal_district_files", "app/public/bundles/pa/fiscal_districts/*", ADDED, "D-402", "District public budgets, one file per scenario")
    rule("f5_nh_fiscal", "app/public/bundles/nh/fiscal.json", ADDED, "D-404, D-406, D-416", "New Hampshire public budgets from Census and ACS inputs; every benchmark and the statutory transfer tax on the state line (D-416)")
    rule("f5_ok_fiscal", "app/public/bundles/ok/fiscal.json", ADDED, "D-416, D-417", "Oklahoma public budgets from Census and ACS inputs, its published run and the Tax Commission's published rates")
    rule("f5_places", "app/public/bundles/pa/places/*", ADDED, "D-370", "Place data bundles")
    rule("removed", "*", r"^/\(file removed\)$", "D-406", "File no longer published")

    # --- HB 2185 on its own 602(d) reading (D-405), wherever HB 2185's figures sit
    rule("hb2185_602d", "*", r"hb2185|HB 2185|/pa_hb2185|official_hb2185", "D-405, D-406", "HB 2185 runs on its section 602(d) reading")
    rule("hb2185_answer", "app/public/bundles/pa/answers.json", r"^/choices/2/", "D-405, D-406", "HB 2185 runs on its section 602(d) reading (answer choice 2 is HB 2185)")
    rule("hb2185_files", "*hb2185*", r".", "D-405, D-406", "HB 2185 runs on its section 602(d) reading")

    # --- the F5 lever file: every lever block is new or rebuilt on the regenerated grid
    rule("levers", "app/public/bundles/pa/levers.json", r".", "D-387, D-400, D-405, D-406", "Lever file rebuilt on the 265-run F5 grid")
    rule("combos", "app/public/bundles/pa/combos.json", r".", "D-367, D-405, D-406", "Combined bills rebuilt (HB 2185 on its 602(d) tiers)")

    # --- budgets
    rule("fiscal_ks_county_sales", "app/public/bundles/ks/fiscal.json", r"one_time_five_year/county|/parameters/|sum_across_levels", "D-417", "Kansas county sales tax on materials from Publication KS-1700 (county one-time amounts, their sums and the parameter rows)")
    rule("fiscal_in_ks", "app/public/bundles/[ik][ns]/fiscal.json", r".", "D-402, D-406", "Indiana and Kansas budgets read the run their answers show")
    rule("fiscal_pa", "app/public/bundles/pa/fiscal.json", r".", "D-402, D-405, D-406", "Pennsylvania budgets on the regenerated runs (Westmoreland flood share, HB 2185)")

    # --- Westmoreland's partial-map flood share (D-405, E-195): Pennsylvania figures that read hazard costs
    rule("westmoreland", "*", r"42129", "D-405 (E-195)", "Westmoreland's flood share over its land")
    rule("westmoreland_hero", "app/public/bundles/hero.json", r"^/counties/PA/[^/]+/[^/]+/rows/64/", "D-405 (E-195)", "Westmoreland's flood share over its land (row 64 is 42129)")
    rule("ks_law_rows", "app/public/bundles/ks/state_panel.json", r"^/laws/[123]/", "D-375", "Kansas law rows restructured: HB 2088's 60-day clock added, both acts' clocks together, and what SB 418's 30-day clock adds (D-375; New Sec. 2 dropped at its second review)")
    rule("ks_lot_size_cap", "app/public/bundles/ks/state_panel.json", r"^/laws/0/effect/", "D-380, D-375", "Kansas SB 418 lot-size cap effect on the nested lot-share draws (D-380; the panel was built before D-380 merged)")
    rule("pa_runs", "docs/generated/runs/pa*.json", r".", "D-405 (E-195), D-406", "Pennsylvania runs regenerated (Westmoreland's flood share moves statewide sums)")
    rule("pa_bundles", "app/public/bundles/pa/*", r".", "D-405 (E-195), D-406", "Pennsylvania bundles regenerated (Westmoreland's flood share)")
    rule("pin_panel", "docs/generated/runs/lever_pins_42.json", r".", "D-380, D-406", "Lever pin panel: nested lot shares pinned together")

    # --- the regenerated state baselines and app runs: run IDs and file sizes move, figures do not
    rule("bills", "bills/*", r".", "D-405", "Bill definitions and results (HB 2185's reach flag)")
