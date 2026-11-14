# F5 wiring note, documents lane: the submission documents for the freeze-5 build

Lane: documents (branch f5/docs, cut from f5/build at 47dae1a4; D-407, numbered D-405 on f5/docs). It writes prose and structure only. It changes no run, bundle, model, CLI or pipeline run code; the integrator regenerates every run and bundle on f5/build, and the figures arrive through the existing anchors. Two document generators are edited, for text only: `pipeline/briefs.py` (the comparison) and `pipeline/doc_blocks.py` (the Overview's Public budgets block); the comparison's Markdown and HTML are regenerated from today's runs, and no other generated file changes.

## How figures are handled

- **Run figures the generator already rewrites.** Anchors into the published run files (`run`, `nh`, `hb2186`, `sb1346`, `hb2185`, `levers` in the Overview) are rewritten from the regenerated runs by `pipeline/doc_blocks.py` (the D-270 pass). The Policy Scenario Comparison is rebuilt in full by `pipeline/briefs.py build_comparison`. Nothing to retype.
- **Figures awaiting the regeneration, with a committed source now.** New figures from the bundles the regeneration rebuilds (funnel, Pencils, lenses, public budgets) are ordinary R14 anchors into today's committed bundle files, each carrying the attribute `data-f5="awaiting regeneration"`. They pass R14 now. When the integrator rebuilds a bundle, any anchored figure whose value moved fails R14 with its file and pointer, so it is found and retyped from its source; `rg -n 'data-f5=' docs/` lists every such figure for the final pass whether or not it moved. The R14 checker itself is not changed (a change to the gate is not this lane's to make).
- **Figures with no source yet** (New Hampshire's public budgets, any freeze-5 figure no file holds): no number is written. The text says the figure comes with the regenerated run, and the place is listed under "What changes at the regeneration" below.
- **Scored-once results** (E-192, E-194, and the like) do not change at regeneration; they are typed with their record named, as the documents already do for E-188 and E-189.

## 1. Overview (docs/MODEL_ASSUMPTIONS_OVERVIEW.md): at most 25 pages

Budget: the length test (tests/python/test_overview_length.py) allows 11,250 plain words; the Overview had 10,888. Printed with the briefs' style (10.5 pt, single-spaced) it was 14 pages, so the 25-page limit is not the binding constraint; the word test is. Target after the edit: at most 11,200 words.

- **Change** the status line: freeze-5 build, figures from the freeze-3.3 runs until the regeneration, then freeze-5.
- **Change** At a glance: the funnel, the Five Lenses and public budgets for every Pennsylvania area; the 24 levers.
- **Change** 4.8 (levers): all 24 levers live, opt-out included; min_lot_size and single_stair as what-if lines of their own; each in-between estimate states its error; the labels "assumption-driven: shows direction, not size" and "disagrees with published evidence" (parking, K3; TOD, K10).
- **Add** 4.10 (the funnel: Unlocked, Fits, Pencils, Likely built, for every Pennsylvania area): the room step's wording and its urban caveat, the observed Pencils measure and its exact label, county permit offices, the benchmark funnels for missing middle and TOD with the TOD disclosures (4 stories assumed; room to build likely high).
- **Add** 4.11 (the Five Lenses per area): the qualified "no bottleneck" sentence; Money and Builder limited; the five-year balance tested once on fresh counties and failed, so it sets no color; the household-growth result named as a seen result.
- **Change** the Public budgets block's companion text (the generated block itself is the integrator's, via doc_blocks): districts drawn per run, documented-fee budgets, Kansas statutory rates, New Hampshire from Census inputs with the state sites' refusal recorded.
- **Add** New Hampshire's observed Pencils with floterial districts; the other funnel stages and the lenses are Pennsylvania only.
- **Add** 7.7 (fresh checks since freeze-3): the lot room check passed on 10 fresh Minnesota counties, untested in dense urban areas; the Pencils model stays an unscored draft; the five-year balance failed.
- **Cut** the long limits table to the limits that most affect a headline plus the new freeze-5 limits; the rest stays in docs/MODEL_AND_ASSUMPTIONS.md, which already holds all of them (the move below). Required rows stay: baseline bias with both figures, combined bills, E-065 exploratory, the affordability sentence.

## 2. Policy Scenario Comparison (docs/POLICY_SCENARIO_COMPARISON.md): exactly 4 pages

Built by `pipeline/briefs.py build_comparison`, printed with its comparison-only line height 1.38; R16 needs the PDFs (`make briefs-pdf`) before it runs.

- **Change** generated text only: no D- or E- codes. A filter in build_comparison drops decision and experiment codes from the comparison's text (Model and Assumptions limit numbers stay, as plain pointers). The shared helpers are untouched, so every brief is byte-identical.
- **Change** the parking, transit-oriented, HB 2185 and HB 2155 rows: the label "disagrees with published evidence" and its plain direction (parking likely low; TOD likely low against five upzoning studies, while the Auckland evidence it rests on leans high).
- **Keep** the combined-bills finding (headline sentence and the "Passing bills together" subsection, with the combined range and the leans) and the required wording (parking and fee understatement with both bias figures; SB 1346 and HB 2186 readings with counsel caveats; supply alone is not an affordability policy).
- **Add** one line: what the funnel and lenses add per area, pointing to the app (no figures).
- **Cut** to hold four pages: shorter notes where the label replaces words. Page count checked on the printed PDF.

## 3. Model and Assumptions (docs/MODEL_AND_ASSUMPTIONS.md): limits list

- **Move** the Overview's limits into the numbered register: every row cut from the Overview's table is already a numbered limit there (1 to 84); the leans are checked to match.
- **Add** limits 85 onward for freeze-5: levers (in-between estimates, assumption-driven settings, opt-out one selection per run), the parking and TOD evidence disagreement, the funnel's proxy and judgment steps, room on the lot untested in dense urban counties, TOD room to build likely high, Pencils observed not modelled, county permit offices, the five-year balance failed on fresh counties, district budgets shared from counties, New Hampshire budget inputs estimated, New Hampshire funnel and lenses not built.
- **Change** no dashes outside generated blocks (generated blocks are rewritten by doc_blocks and keep the generator's text).

## 4. DISCLOSURES, REPLICATION, WEAKNESSES

- **DISCLOSURES.md:** add freeze-5 sections: levers live and their labels; the funnel's observed Pencils measure and E-193 unscored; county permit offices; the Five Lenses per area (the E-194 paragraph arrives with the f5/lenses merge, so it is pointed to, not copied); public budgets (districts, documented fees, Kansas rates, New Hampshire inputs and the refusal); New Hampshire Pencils with floterial districts; this lane's blocked searches.
- **REPLICATION.md:** no change to the replicated table (the baseline back-test is untouched by freeze-5); add a short section on rebuilding the freeze-5 per-area bundles and where each is checked; remove dashes.
- **WEAKNESSES.md:** add W16 (the Pencils model failed its development readings and stays unscored), W17 (the five-year balance failed on fresh counties), W18 (lever in-between estimates and assumption-driven settings), W19 (room on the lot and TOD room to build in dense places); update W12 (budgets now by district, New Hampshire inputs estimated); remove dashes outside generated blocks.

## What changes at the regeneration

- Every Overview run anchor (rewritten by doc_blocks) and every comparison figure (rebuilt by briefs).
- Every anchor marked `data-f5="awaiting regeneration"`: R14 fails on any whose source value moved; retype it from its source, then drop the attribute once the final figures are in.
- New Hampshire's public budgets: the Overview and DISCLOSURES say they come with the regenerated New Hampshire run; a sentence with anchored figures is added once validation/fiscal holds New Hampshire's result.
- The "[as of model-freeze-3]" tags in the Overview become freeze-5 tags with the regeneration's record (a prose edit after the runs exist).
- Page counts: the comparison is reprinted; its length can move by a line or two with new figures.

## Done in this lane (status)

- **Overview:** 11,187 plain words (test limit 11,250); printed at the briefs' style, 14 pages (limit 25). New 4.8 (levers), 4.10 (funnel), 4.11 (lenses), 4.12 (New Hampshire), 7.7 (fresh checks); the limits table cut to 26 rows that point to the register.
- **Comparison:** 4 pages printed (R16 limit 4), with under a line to spare on page four, so a regeneration that lengthens a figure can push it to five; recheck after `make briefs-pdf`. No D- or E- codes in its text (a filter in build_comparison; tests/python/test_psc_combined.py checks it).
- **Model and Assumptions:** limits 85 to 97 added; limit 12 updated (the by-right lever); the fiscal bullet updated; dashes replaced outside generated blocks, except inside three sentences other generators write word for word (the economy framing sentence, the D-168 cycle disclosure and the cycle statement), which tests require to match their sources.
- **Typed figures that may move at regeneration** (no field holds them as numbers; recheck by hand): the TOD funnel's "about 15" and "about 26" homes per station lot (Overview 4.10, Model and Assumptions limit 91, DISCLOSURES).

- **Freeze-5 regeneration (D-406, D-407):** every `data-f5="awaiting regeneration"` anchor was checked by R14 against the regenerated bundles and the attribute removed; none cited a lens number. The DISCLOSURES lenses section is cut to one pointer sentence after the f5/lenses merge.
