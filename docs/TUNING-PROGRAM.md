<!-- glassbox-sources: {"cycle": "validation/baseline_cycle_bias.json", "nw": "validation/experiments/d207/noworse_side_by_side.json", "eval": "validation/experiments/d207/eval_breakdowns.json"} -->
<!-- Numbers in <span class="n"> anchors are checked against the file they cite by the Rules Gate (R14, tools/brief_check.py); regenerate them, never type them. -->
# TUNING-PROGRAM.md — Glassbox model: test → tune → retrocast → re-tune → freeze
Goal: a model that is **accurate where it can be, honest where it can't, fast, and impossible to poke holes in.** This program turns the remaining Phase 3 work into a disciplined loop with clear exits. Add it to the repo as `docs/TUNING-PROGRAM.md` and follow it until Model Freeze (3F).

---

## 0. Ground rules (what keeps tuning honest)
1. **Three data roles, never mixed.**
   - **Tuning set:** anything we may look at and adjust against.
   - **Validation set:** used to choose between candidate fixes; looked at sparingly.
   - **Test set:** the locked counties + held-out reforms, scored **once** at the end.
   Once a case is looked at for tuning, it is tuning data forever. Record every move in the experiment log.
2. **Pre-register before running.** For every retrocast and experiment, write the expected result and the pass/fail rule *before* seeing the outcome (commit it first; the timestamp is the proof).
3. **One change at a time,** each with a hypothesis, before/after metrics, and a decision.
4. **Explainable fixes only.** Prefer fixes with a real-world reason ("rural owners build fewer ADUs") over parameters that just shave error.
5. **One-standard-error rule** (with a robust error metric) for every model choice: keep the simplest option within noise of the best.
6. **No silent refits.** A fix that touches a fitted value re-runs every check that depends on it.
7. **Honesty beats accuracy.** If a component can't be made accurate, widen its range and say so; never narrow ranges to look good.

---

## 1. Instrumentation (build first — you can't tune what you can't see)
| Tool | What it does |
|---|---|
| **Experiment log** (`docs/EXPERIMENTS.md`) | ID, date, hypothesis, data role used, change, before/after metrics, decision (keep/reject), linked DECISIONS entry |
| **Model scorecard** (`make scorecard`) | One command → a table of every metric in §2, by component and end-to-end, by county type and state, stamped with run ID |
| **Diagnostics pack** | Miss maps, residual-vs-input plots, error by county type (urban/suburban/rural/seasonal), worst-10 lists with drill-down receipts |
| **Golden-output regression tests** | Frozen reference runs for PA, NH and 5 sample states; any change to outputs fails CI unless the experiment log explains it |
| **Error attribution** | For any miss, decompose it by stage: eligible lots → pencil share → uptake → demand cap → substitution. Tells us *which part* to tune |
| **Performance profiler** | Runtime and memory per state run; browser recompute time per slider move |

---

## 2. The scorecard (targets that define "purring")
| Area | Metric | Target |
|---|---|---|
| **Range honesty** | 80% ranges contain the truth (coverage) | 70–90% across held-out checks |
| **Bias** | Median signed error by county type | Within ±10% for every type; no type systematically high or low |
| **Component accuracy** | Typical (median absolute) error: eligible lots, lot room, fees, zoning share | Lots ≤ 6%; others reported with worst cases, used to set ranges |
| **ADU uptake** | Typical miss factor | Improve from ~2.4× toward ≤ 1.8×; if not achievable, ranges must cover it |
| **Retrocasts** | Forecast vs actual reform effect, end to end | Actual inside the 80% range in most cases; direction right in all |
| **Placebos** | Effect found at fake dates / untreated places | Near zero, inside noise |
| **Transfer** | Out-of-state ratio (observed ÷ modeled) | 0.5–2.0 in most cases, with stated exceptions |
| **Internal consistency** | Invariants, Σ counties = state, Σ districts = state, same seed = same result | 100% pass |
| **Napkin checks** | Headlines within arithmetic bounds and historical reform ranges | 100% pass |
| **Speed** | Full statewide run in the browser; slider recompute | State run ≤ 5 s; slider ≤ 300 ms (stretch: ≤ 100 ms) |
| **All-states health** | Every scenario × every state runs, no impossible values | 51/51 |

Targets are aims, not promises: report the actual numbers either way.

---

## 3. The loop
```
  ┌────────────► A. Component tuning ─────────────┐
  │                                                 ▼
  │                                   B. End-to-end checks
  │                                                 ▼
  │                                   C. Retrocasts (pre-registered)
  │                                                 ▼
  └──── D. Diagnose → attribute error → fix (tuning cases only)
                                                    ▼
                                     E. Fresh-case validation (once)
                                                    ▼
                                     F. Market-signals tuning pass
                                                    ▼
                                     G. Final test + calibration card → MODEL FREEZE
```

### Stage A — Component tuning (tighten every part)
Priority by impact on results (from sensitivity):
1. **ADU uptake** (biggest weakness): test explanations one at a time — county type, owner-occupancy share, income/rents vs cost, lot room, local ADU rules strictness, time since reform, contractor capacity. Keep only what improves hide-one-county error by more than noise.
2. **σ / pencil share:** check against observed building in steadily building counties; confirm σ's range reflects real uncertainty.
3. **Cost floor:** builder elicitation (Allegheny) + Census Survey of Construction + permit valuation; confirm York/Allegheny near break-even, check 3 more steady-building counties in other states.
4. **Demand absorption:** test caps against observed absorption (vacancy changes vs new supply).
5. **Baseline:** fit-window sensitivity, spike caps, damping; compare against simple benchmarks (last-5-year average, linear trend) — the model must beat them out of sample or we say so.
6. **Releases (demographics):** 85+ rate confirmed in four fresh states; test migration-heavy places (Florida) separately.
7. **Zoning borrowing and fees:** widen with observed errors; gather more PA fee rows.

### Stage B — End-to-end checks
- Invariants, napkin checks, consistency sums, seed reproducibility.
- **Stress tests:** extreme inputs (rates 2% and 10%, lumber spike, recession, zero fees, huge job shock) — outputs must move in the right direction and stay plausible. Also the high lock-in stress scenario (D-165, validation/stress_lockin.json).
- **Global sensitivity** (variance shares): confirm the decisive-assumption panels name the real drivers.
- **Range calibration:** ranges widened/narrowed only to match observed cross-validation errors.

### Stage C — Retrocasts (the proof)
**Harness first:** as-of mode with real-time data vintages; per-case refitting with pre-reform cutoffs; city-level runs (place permits, place ACS, city share of eligible lots).
**Pre-register each case:** write the forecast range (from the as-of run) and the scoring rule, commit, *then* load outcomes.
**Cases (priority):**
1. California ADU laws (2017, 2020) — flagship, best outcome data
2. Minneapolis 2040 *or* Portland RIP — city missing middle + parking
3. Houston minimum lot size (1998/2013) — new lot-size scenario (reused for Pittsburgh)
4. Austin HOME phases 1–2; the other of Minneapolis/Portland; New Hampshire 2017 ADU (directional)
**Two comparisons per case:**
- **Forecast vs outcome:** did the as-of forecast contain what happened?
- **Model effect vs estimated actual effect:** estimate the reform's real effect with sibling-blend synthetic control and Callaway–Sant'Anna DiD (event-study charts, pre-trend checks), then compare to the model's effect.
  - *Methods note (E-107, D-147):* single-case estimates are also run pooled by reform type (ADU; missing middle; lot size) on national county donors with the longest post windows the outcome years allow (pipeline/e107_pooled.py): synthetic control with 25 preselected donors per treated county, stacked DiD, and placebo permutation across placebo units of the treated unit's kind and fake dates. Separation = p ≤ 0.10 and outside the placebo 90% band in both variants. Result: no pool or case separates; all stay inconclusive.
**Placebos:** fake reform dates and untreated places for every case.

### Stage D — Diagnose and re-tune
- **Attribute each miss** to a stage (lots, pencil, uptake, demand, substitution, baseline).
- **Fix the stage, not the headline.** No per-case fudge factors.
- **Re-tune only on tuning cases.** Once a retrocast has informed a fix, it's a tuning case; note it on the calibration card.
- **Iterate** A → D until improvements fall within noise (stop rule, §4).

### Stage E — Fresh-case validation (once)
Hold back at least **two reforms never used in tuning** (candidates: Spokane, Washington HB 1110 early data, Montana's 2023 reforms, Austin if not used). Run them once, pre-registered. This is the honest out-of-sample score for the documents.

### Stage F — Market-signals tuning pass
Add the leading-indicator layer; keep only signals that improve held-out forecasts beyond the baseline (one-SE rule); re-run Stage B checks and the golden tests.

### Stage G — Final test and freeze
- Score the **locked county test set once** (`make final-accuracy`).
- **Then, and only then, score E-106** (D-144): the California ADU year-to-year term on the locked 2024–2025 county-years (`GLASSBOX_ADU_TRANSFER_DIR=… node cli/adu-transfer.ts --e106-locked-test validation/experiments/e106/locked_test.json`, which refuses before `validation/final_accuracy.json` exists). Its result never changes the frozen model or the published locked-set score; a pass only allows proposing the term for a post-freeze release.
- Publish the **calibration card:** coverage, bias by county type, retrocast table (tuning vs fresh cases marked), placebo results, case count stated plainly, known weaknesses (e.g., ADU uptake) with their tested errors.
- **MODEL FREEZE (3F):** tag the run IDs; from here, bug fixes only, each logged with before/after; Phases 4–8 use frozen outputs.

---

## 4. Stop rules (so tuning ends)
Stop tuning a component when **any** holds:
- the last two accepted changes each improved its held-out error by less than one standard error;
- its coverage is inside 70–90% and its bias inside ±10% by county type;
- further gains need data we don't have (log it as a known limitation and Phase 2 data request).
Hard stop: Model Freeze must leave enough time for documents, deck, video and the pre-publication audit before the Dec 15 submission (Paul sets the freeze date).

---

## 5. Speed tuning (the other half of "purring")
- Precompute heavy layers per state (lots, hazards, demographics) at build time; the browser only recomputes the scenario math.
- Vectorized Monte Carlo with typed arrays; draw counts adaptive (fewer for live sliders, full count for reports).
- Lazy-load state partitions; cache results per scenario setting.
- Profile with the 5 largest states (CA, TX, FL, NY, PA) and meet the scorecard speed targets.

---

## 6. Deliverables from this program
- `docs/EXPERIMENTS.md` (full log) · `make scorecard` output · diagnostics pack · golden tests
- Retrocast reports (one page each: setup, pre-registered forecast, outcome, effect estimates, placebos, verdict)
- Calibration card (public, plain language + technical table)
- Known-limitations list feeding the Model & Assumptions Overview
- Model Freeze tag and frozen run IDs

---

## Amendments (Paul)
- **2026-10-16 — acceptance rules weigh transfer (D-065).** Every experiment that changes a fitted value or the model's structure pre-registers two criteria, judged together: in-sample fit (California for ADU uptake) and out-of-state transfer (observed ÷ modeled outside the fitting state, with the factors the scenario applies). An in-sample gain does not outweigh a loss of transfer. First applied by overriding E-020's rejection (E-021).
- **2026-10-16 — speed before the full Stage A pass.** The sensitivity panel is precomputed at build time and live use runs adaptive draw counts; target: a full state run well under a minute offline (§5).
- **2026-10-16 — calibration-card labels and fresh cases (Paul).** California ADUs are a **tuning case** on the calibration card even with pre-reform refits and real-time vintages (pre-2017 cutoff for the 2017 laws): its post-reform data were seen while designing the model. Every retrocast's forecast is pre-registered and committed before its outcomes are loaded. **Stage E fresh cases chosen before their outcome data were opened:** Montana SB 528 (2023, ADUs by right statewide) and Spokane's Building Opportunity and Choices for All (2022, citywide middle housing); Montana SB 323 (2023, duplexes) in reserve. Washington HB 1110 is too recent; Austin is a Stage C case. Their outcome data stay unopened until each is pre-registered (validation/retrocasts/fresh_cases.json).
- **2026-10-16 — retrocast harness built (D-072); Montana fresh cases to reserve (D-073).** The harness enforces the order in code: as-of build → refit → pre-registered forecast committed → only then may outcomes be loaded (`may_load_outcomes`), scored once. Montana SB 323, made a scored fresh case by Paul, and SB 528 are held in reserve: both were enjoined from before their 2024-01-01 effective date until 2024-09-03, leaving about one year of enforceable law in the data. Stage E keeps Spokane and needs a second scored fresh case.
- **2026-10-16 — second scored fresh case (Paul, D-074).** Raleigh's 2021 missing-middle rules (TC-5-20, effective 2021-08-05, with the 2021–2022 parking and transit changes) join Spokane as scored Stage E cases, chosen from the law text with outcomes sealed; Montana stays in reserve.
- **2026-10-16 — California 2017 scored; Stage D items E-050 and E-051 (Paul).** Calibration-card row recorded (validation/calibration_card.json): the median ran 1.7× low while the outcome fell inside the 80% range. Any Stage D change informed by this case keeps California labelled a tuning case; Spokane and Raleigh stay sealed.
- **2026-10-16 — ADU types (Paul, D-076).** Future ADU cases are scored on detached-only outcomes where the data allow; an all-types ADU variant (conversions, attached, junior ADUs) is added for real-bill scenarios and outcome comparisons. β widened to 0.8 / 1.2 / 2.5 (E-052).
- **2026-10-16 — Spokane relabelled a tuning case (Paul, D-077).** Its post-reform outcome had already been cited in a production assumption. Exposure audit run before any further pre-registration; a replacement fresh case is chosen from law text only.
- **2026-10-16 — fresh cases from the frozen model; one sealing exception (Paul, D-078).** Raleigh and Grand Rapids are pre-registered from the frozen model in Stage E. Minneapolis is scored now for Stage D through a reviewed in-memory loader that keeps only its own rows from region files that also hold Grand Rapids's sealed years.
- **2026-10-16 — Model Freeze is set by done-when criteria, not calendar dates (Paul).** No week-by-week schedule. Model Freeze happens as soon as all of these hold:
  1. Stage D's open items are closed: the city-forecast skew (E-055, diagnosed), missing middle's rate sensitivity (E-048), urban redevelopment exposure, county baseline bias, and golden results re-checked since E-054.
  2. E-056 (city 2–4 unit range errors binned by volume) is decided.
  3. The remaining tuning cases are scored: Houston minimum lot size, Portland RIP, Austin HOME and New Hampshire 2017 ADUs.
  4. The one County Business Patterns test (Stage F) is run under the one-SE rule.
  5. Golden tests are re-run on the freeze candidate.
  6. Raleigh and Grand Rapids are pre-registered from the freeze candidate and pushed.
  7. The locked county test set is scored once.

  The only fixed date is the **2026-12-15 submission**. Enough runway must be left before it for the documents, deck, video and release audit, and Paul is warned as soon as that runway is at risk. Done so far: Stages A–B, the retrocast harness, effect estimation, and the California 2017 and Minneapolis 2040 retrocasts. Cut until after the freeze or moved to the roadmap: speed tuning beyond today's targets, the Pittsburgh live tracker, the Montana reserve cases, and a fuller market-signals layer.
- **2026-10-16 — post-freeze candidate (Paul):** E-067, projected household growth as a baseline driver from as-of population estimates. Promising but not adopted under its pre-registered rule: it cut the low bias from +0.23 to +0.17 and beat every simple benchmark except the last-3-year average × 5, which it only tied (+0.0024 ± 0.0031). Revisit after the freeze with a new pre-registration.
- **2026-10-16 — freeze criterion 1: county baseline bias disclosed, not fixed (Paul, D-090).** In criterion 1, "county baseline bias" now reads "bias disclosed". E-066 (household growth as a baseline driver) was not accepted: its as-of inputs are not in the repo for any back-test origin. Under Paul's instruction for a failure, the low bias found in E-058 is disclosed rather than fixed. It is pooled +0.23, rising from +0.06 in year 1 to +0.29 in year 5; rural +0.21, suburban +0.30, urban +0.38. It is disclosed in docs/MODEL_AND_ASSUMPTIONS.md (limit 23) and in D-085, D-087 and D-090. The criterion is met once that disclosure is in place. The criterion text above is kept as written. The amendment applies because the eligible version could not be run; its oracle (hindsight) version passed the rule, so Paul may revert this amendment if he chooses to fetch as-of population estimates and run the eligible version as a new experiment (D-090).
- **2026-10-17 — Stage D open items closed (freeze criterion 1):** city-forecast skew diagnosed (E-055); missing middle's rate sensitivity closed as not testable (E-048, D-095; limit 25); urban redevelopment exposure consistent (E-069, D-096; limit 26); county baseline bias disclosed (E-058/E-062/E-066/E-067, D-085/D-087/D-090/D-091; limit 23); golden results re-checked after every adopted change since E-054.
- **2026-10-17 — Stage F closed, no production change (freeze criterion 4; Paul):** the one County Business Patterns test (E-070, D-097) passed its one-SE rule narrowly but was held as a logged data-validity deviation (2006 NAICS reclassification artefact). **Post-freeze candidate:** rebuild the CBP builder signal with consistent industry definitions across the 2006 change, under a new pre-registration.
- **2026-10-17 — Freeze criteria updated (Paul, approved).** Model Freeze happens as soon as all of these hold:
  1. Stage D's open items are closed. *(done: E-055, E-048, E-069, bias disclosed; E-105 diagnosed it and was not adopted under its gates, D-142)*
  2. E-056 is decided. *(done)*
  3. The tuning cases are scored: California, Minneapolis, New Hampshire, Houston, Portland, Austin. *(done)*
  4. The County Business Patterns test is run. *(done: held, Stage F closed)*
  5. The lever library is in place (D-103), and every D-priority lever is in the limits register with its bias direction (D-104). *(done)*
  6. P1 levers 1–5 are implemented: commercial land, lot-size caps, shot clocks with third-party review, single-stair, manufactured/modular. Each is statute-verified (D-105), pre-registered, independently reviewed, evidence-graded with ranges and limits, cross-checked against a real implementation where data allow, and golden-checked.
  7. The missing-middle re-tune on the scored tuning cases is run and decided. It is adopted only if it beats the current model leave-one-case-out, and it includes the Austin SF-3 double count.
  8. The model-changing weakness fixes are done:
     - W1: evidence base for the key parameters;
     - W2: permit-level truth where available;
     - W4: Pennsylvania implementation tracker;
     - W6: rent and price module, or an explicit "not estimated".
  9. Golden tests are re-run on the freeze candidate.
  10. Raleigh and Grand Rapids are pre-registered from the freeze candidate, after items 5–9.
  11. The locked test set is scored once.
  *Freeze hold (Paul, 2026-10-19; D-208):* the freeze does not proceed until the new model plan's G0 (measurement audit), G1 (short-horizon dynamic baseline) and G3 (dispersion-only model) have reported; G2 (long-history signals) follows as runway allows; G4 (funnel structure, project choice) moved after the freeze (D-216). Each step is pre-registered against the current champion under the existing gates, with sealed and locked data untouched; every factual claim from the outside design review is verified against official documentation before it is acted on.
  *Freeze checklist (D-157, Paul 2026-10-18):* production sealing is deferred; the no-inspection rule is in force for Washington, North Carolina, Michigan and Montana (validation/no_inspection.json: no production county output or state total is read, printed or shown for them; tools show hashes or pass/fail only); it is lifted only after the fresh cases are scored. The freeze candidate's golden re-run (item 9) reports those states by hash only.

  Levers 6–10 and the stress scenarios go in before the freeze only if they are done; otherwise they are added afterwards as separate scenarios labelled as not covered by the calibration card. W3, W5 and W7 are reporting and process items, not freeze conditions. The 2026-12-15 submission is the only fixed date, and the release audit runs 8–15 December.
- **2026-10-17 — E-105 (D-142): baseline bias diagnosed, fix not adopted under its gates; freeze criterion 1 stays "bias disclosed".** Of the +0.23 bias, +0.05 is the centring gap (median below the recent level, every start year 2005–2020; the whole loss to the last-3-year average) and +0.18 is the flat level through the 2011–2024 expansion (reverses in 2005–2009). C1 (centring gap removed, share reversion with partial pooling) beat the last-3-year average out of sample at county (0.040 ± 0.006) and state level (0.083 ± 0.008) and cut the bias to +0.12, but failed the bias-by-type gate (suburban +0.23, urban +0.30) and the retrocast tolerance (1.16 × against 1.10). C2 (C1 plus a drift by county type) failed four gates. Limit 23 updated; whether to adopt C1 as a logged deviation is Paul's call.
- **2026-10-17 — post-freeze candidate (Paul, D-142):** condition the baseline on state-level cycle drivers (jobs, household growth, rates, lending), building on E-067. C1 not adopted (Paul); the centring correction alone is tested as E-115 (D-148) with E-105's gates. E-115 rejected (fails bias by type and the retrocast tolerance; D-148); freeze criterion 1 stays "bias disclosed". **E-117 (D-150) adopted:** the correction by series family (county totals median-matched, city series unchanged) passed the new-style gates; the baseline now ties the last-3-year average (humming criterion 3 met) and the bias is +0.18, still disclosed (criterion 4 not met).
- **2026-10-17 — E-119 (D-153): eligible lots under state hold-out diagnosed and fixed in code, not adopted under its gates (gate style); production unchanged.** Diagnosis first: a state's counties share a shift from the national ratio (between-state variance 0.0065 vs 0.012 within; 66% / 76% of the 80% / 50% gap). Fix (D-136): a between-state variance component estimated from hide-one-state errors, with partial pooling toward a state's own validation counties. Hide-one-state coverage 0.611 / 0.337 → 0.762 / 0.580; hide-one-county 0.777 / 0.487 → 0.793 / 0.534; interval scores lower at both. The review found the state term drawn independently per county; with one shared draw per state, gate N3 fails on NH's ADU median (26 → 25 homes), so it was not adopted under the rule; **adopted 2026-10-18 as a logged deviation (Paul: the 2% tolerance could not resolve one home at a count of 26)**; criterion 1's eligible-lot rows now read 0.762 / 0.580 (state) and 0.793 / 0.534 (county). Weak test (9 states). Gate style used as Paul set it on 2026-10-17: an adoption gate reads "improves the target metric and is no worse elsewhere within a stated tolerance"; the humming criteria stay the final targets.
- **2026-10-17 — E-128 (D-158): older-owner release ranges diagnosed and a pooled fix pre-registered, rejected under its gates; production unchanged.** Diagnosis first: the humming row scores the triangulars' full support, not an 80% range; production's own draws cover 0.206 / 0.128 (65–74) and 0.879 / 0.650 (75+), so 65–74 is off centre (+0.07) and too narrow, and 75+ is too wide only as published. Fix (D-136): per-county ranges as production draws them, shared rates partially pooled across states, a county term for the within-state spread, refitted leave-one-state-out. Release rows 0.817 / 0.572 and 0.747 / 0.451, both in band; 65–74 interval scores halve at 80% and fall 39% at 50%; 75+ ties (its 50% score rises 0.004, T3 fails); the long-range slower/faster flags move (N2 fails) and the sensitivity variance shares reorder (N5 fails). Weak test (4 states). Not adopted. Amendment (Paul, 2026-10-18): the measurement is corrected with production unchanged, so criterion 1's release rows read 0.206 / 0.128 (65–74) and 0.879 / 0.650 (75+), the earlier 0.514 / 0.996 shown as 'as published'; re-test as E-132 (D-166).
- **2026-10-17 — E-132 (D-166): re-test of E-128 with a two-parameter range shape, rejected; production unchanged.** Migration check first: older-age in-migration does not explain the FL/AZ excess (its share of the common offset is not identified), so no migration term. Modes stable, half-widths not; release rows 0.817 / 0.576 and 0.755 / 0.451; T3 fails at 75+ (50% interval score +0.003) and N2 fails (22 slower/faster flag counts; E-128 85); the N5 gate was revised after E-128 failed its stricter version (both reported: revised pass, strict fail).
- **2026-10-17 — post-freeze candidate (Paul):** map modelled missing-middle homes to the measured 2–4 unit count (E-074, D-113), then revisit the missing-middle rate under a new pre-registration.
- **2026-10-17 — post-freeze candidate (Paul):** revisit missing middle (E-074 hold), including the Portland E-107 result (negative measured change, inconclusive under the placebo-based test: expected / MDE 0.54 placebo-distribution, governing, and 2.95 diagnostic; MODEL_AND_ASSUMPTIONS limit 33, E-108c; wording per Paul, 2026-10-18).
- **2026-10-18 — redo the LIHTC line as a new pre-registered experiment when Paul's hand-downloaded full HUD LIHTC Database is in place (Paul).** E-116 is closed: not adopted: data-validity deviation (the available HUD extract was too incomplete to produce a valid estimate); Paul, 2026-10-18 (D-149 amendment). Paul downloads the full HUD LIHTC Database by hand from huduser.gov (the site refuses scripted downloads). Expected path: `data/raw/hud_lihtc/` (git-ignored; nothing in it is committed). Its provenance is recorded before any value is read: source URL, download date, who downloaded it, file names, sizes and SHA-256. The redo takes a new experiment number and a new pre-registration (hypothesis, expected result and pass/fail rule before any run); E-116's code (pipeline/lihtc_expansion.py, model/src/lihtc.ts, opt-in `--lihtc-line`) is the starting point. Until then the baseline keeps the disclosure (limit 34). Open for that pre-registration: R7 (automated acquisition only) and a hand-downloaded input.

- **2026-10-18 — post-freeze candidate (Paul, D-162):** mortgage-rate lock-in as a cycle driver (baseline drift and D-062 releases), to be tested when enough post-2013 start years exist or a valid earlier measure is available; E-129 stopped at its registered feasibility step. Meanwhile the baseline discloses the omission (limit 36, calibration card) and the high lock-in stress scenario shows its size (D-165).
- **2026-10-18 — queued, not built (Paul, D-175):** rowhouse and attached single-family lots as eligible ADU lots. The model counts single-family detached lots only (model/src/eligibility.ts), while HB 2186 covers any lot where a residential building is permitted; the gap matters most in Philadelphia and Pittsburgh (Model and Assumptions limit 38).
- **2026-10-18 — queued follow-up (Paul, D-196):** rerun the law package's two biased-low loophole estimates once their inputs land: HB 2186 slow review (needs the approval clock applied to every ADU type and to HB 2186's reach; the all-types headline is merged, D-175, but the clock covers detached ADUs only and only with the MPC exclusions) and SB 1346 coverage gap (needs the rowhouse and attached-lot input above). Until then both are marked 'biased low, pending rerun' (packages/law/data/pending_inputs.json, tested); the slow-review rerun also needs a run applying the clock under HB 2186's reach (add its lever settings to make law-loopholes when the model can make it); the estimates turn current only when the runs show the inputs (tested). make law-loopholes also refreshes docs/generated/runs/pa_durability.json for the bill briefs.
- **2026-10-18 — queued, not built (Paul, D-175):** a house-size input (floor area by county), so HB 2186's size-cap floor of half the house (§ 6305(2)) can apply to ADU sizes (limit 38).
- **2026-10-19 — evaluation reporting (Paul, D-207; reporting only, not gating).** Humming criterion 1, docs/HUMMING.md and the scorecard add coverage of the 80% and 50% ranges and the weighted interval score (Bracher, Ray, Gneiting and Reich 2021, PLoS Comput Biol 17(2): e1008618) by forecast horizon, county size (permits in the five years before the start year, bins fixed in advance), county type and cycle phase, each with state-cluster intervals and its number of independent cases (validation/experiments/d207/eval_breakdowns.json, pipeline/eval_breakdowns.py; Washington, North Carolina, Michigan and Montana excluded, D-157). Every coverage figure is printed beside its target, e.g. '0.749 vs 80% target (band 70–90%)'. Coverage at 80% is lowest for counties with under 20 homes permitted in the five years before the start year (<span class="n" data-src="eval" data-path="/breakdowns/county_size/0/coverage_80" data-rule="exact">0.397</span> vs 80% target (band 70–90%)) and for bust start years (<span class="n" data-src="eval" data-path="/breakdowns/cycle_phase/0/coverage_80" data-rule="exact">0.563</span> vs 80% target (band 70–90%)); none of these rows gates. A prospective no-worse rule is proposed below, not in force.

## "Humming" criteria (Paul, 2026-10-17)
Every progress update reports against these eight criteria, from the scripted report (`make humming`, validation/humming.json, D-143). A criterion is met, not met, or not yet measurable (stated with the reason).
1. **Calibration.** On held-out counties, held-out states and retrocasts, 80% ranges cover 70–90% of outcomes and 50% ranges cover 40–60%. City and retrocast outputs save full quantiles (p05–p95 in 5-point steps, E-108, D-146), so 50% coverage is measured for the city back-test and the tuning retrocasts too; those 50% figures are reported and do not gate.
   - **Release rows scoring rule (Paul, 2026-10-18; D-188; recorded before the E-145 fresh-state diagnostic reported):** humming's held-out-state release rows are scored on all eight states pooled (FL, OH, MN, AZ plus VT, NE, OK, NM); this pooled figure is the status. Each set of four is also shown separately (FL/OH/MN/AZ, scored four times; VT/NE/OK/NM, E-145's fresh states).
2. **Sharpness.** Proper interval scores beat the simple benchmarks; range widths are reported by level (county, state).
3. **Skill.** Beat the best simple benchmark at each level: at state level, the simple benchmark that scores best there (currently "last year", last1; the report names it and shows every benchmark) by more than one standard error; at county level, at least tie the 3-year average (last3). (Paul, 2026-10-17: "use the best simple benchmark per level"; D-146, amending D-143.)
4. **Bias.** Median signed error within ±10% overall and for every county type. The status uses the E-058 start years (2010–2014, 2016, 2018, 2019); bias over the full cycle (start years 2005–2020) and by phase (bust: 2005–2009 starts; expansion: 2010–2019 starts) is reported beside it, not gating (Paul, 2026-10-17; E-108b, D-146). The baseline does not anticipate turns in the housing cycle.
5. **Reform effects.** Correct direction in every scored case, and inside the interval of every conclusive causal estimate.
6. **Blind tests.** Raleigh and Grand Rapids pass their pre-registered rules.
7. **Robustness.** (Revised by Paul, 2026-10-17; E-108c, amending D-143 and D-147.) (a) **No spurious effects:** the placebo effect distribution centres near zero (the median placebo effect's 90% bootstrap interval contains 0, or |median| ≤ 0.05 of the pre-period level, in both variants, for every in-rule pool and case). (b) **Minimum detectable effect:** every case and pool reports its expected effect / MDE on two measures. The **placebo-distribution MDE governs** (2.485 × the SD of the eligible placebo effects, main variant, share of the pre-period level, against the expected share); the **diagnostic MDE** ((1.645 + 0.84) × DiD pre-trend SD / √post years, log points; pools √ΣMDE² / n) is shown beside it in every row (Paul, 2026-10-18: "For criterion 7, the stricter placebo-distribution measure governs, with the diagnostic measure shown beside it. Keep Portland flagged in the limits as 'negative measured change, inconclusive under the placebo-based test,' showing both measures, and keep it linked to the E-074 missing-middle hold."). (c) **Separation where powered:** separation (placebo p ≤ 0.10 and outside the placebo 90% band, both variants) is required only where the expected effect ≥ the placebo-distribution MDE. The top drivers stay stable across seeds (unchanged). The original rule's result stays visible: not met, underpowered.
8. **Levers.** Every modeled P1 lever passes an out-of-sample check, or is graded limited with its bias direction stated. A P1 lever the model does not represent is listed with its bias direction and grade but is exempt from pass or fail (Paul, 2026-10-17; D-143, D-145 amended).

**Priority (Paul):** the baseline's low bias and its loss to the 3-year average are the same problem; fix them first (E-105, D-142). This supersedes the 2026-10-16 "county baseline bias disclosed, not fixed" wording in freeze criterion 1 (D-090): the bias is now to be fixed where the evidence allows, and disclosed for whatever remains. *(E-105 run 2026-10-17: neither candidate passed every gate; production unchanged; see the dated entry above and D-142.)*

**Adoption gates for future experiments (Paul, 2026-10-17).** A tuning experiment's adoption gate reads: *improves the target metric, and is no worse elsewhere within a stated tolerance*. The target metric and every tolerance are fixed in the pre-registration. No-worse tolerances on counts read "within X% or N homes, whichever is larger" (e.g. 2% or 2 homes), so a small count cannot fail on a one-home move (Paul, 2026-10-18). The humming criteria above stay the final targets the model is reported against; they are not each experiment's pass mark. Note on E-115 (D-148): its bias gate (G2, within ±10% pooled and for every county type) used the final target rather than an improvement test; under this rule its bias would have counted as improved (+0.23 → +0.18). Its retrocast failure (1.16× the current model's interval score on the six tuning cases, over the 1.10 tolerance) alone justified the rejection.

- **No-inspection lift (Paul, 2026-10-18; D-157):** after Raleigh and Grand Rapids are scored, and before the repository goes public, lift the masking for Washington, North Carolina, Michigan and Montana (validation/no_inspection.json) and restore the hashed record values from the redaction map's source commit. Until then, the do-not-open rule covers any history, diff or file containing those states' values; git history is never rewritten.
- **No-worse tolerances from measured noise (Paul, 2026-10-18; placebo basis, coordinator 2026-10-18, routine):** every "no worse" tolerance is set from the metric's measured noise: one state-clustered SE of the paired change in a **no-signal placebo pair** (production against production plus a permuted, null signal sent through the same drift path), measured once per metric at county and state level and stored with its seeds in `validation/noise_tolerances.json` (`pipeline/noise_placebo.py`); each pre-registration cites that file. A candidate-vs-production pair's own SE is not used as the tolerance, because it mixes the candidate's effect with noise (E-142 used E-141's pair; not re-judged: its failures exceed either basis, and on the placebo basis its N5 would also fail). Scope: the stored values hold for candidates on the shared state-drift path with drifts of E-141's size; county drifts, larger drifts or non-drift mechanisms need their own placebo before registration. The retrocast value rests on six cases (weak); N4's 1.05 x C0 ratio stays as a floor. Release rows (rebuilt 2026-10-18 as a true null, replacing E-145's injected-rescaling placebo): `validation/noise_tolerances.json` "release_rows" holds, for the older-owner release calibration rows (65-74 and 75+; coverage and interval score at 80% and 50%), the state-block bootstrap SD of production's own metric with nothing injected (production against production; eight held-out states: VT, NE, OK, NM and FL, OH, MN, AZ leave-one-state-out; seed 2026; `pipeline/release_noise.py`; weak with eight clusters). For a true null the paired change is zero, so these are a between-state sampling SD of the level metric (a materiality scale), not the SE of a paired change, and looser than a paired SE (75+ 80% coverage: 0.029 against E-145's own paired 0.0071); the general rule's 'SE of the paired change' does not apply to these rows. E-145's registered values are kept as `release_rows_e145_registered`. Release experiments cite them. Count floors (2% or 2 homes) still apply; the humming targets stay the final targets.
- **No-worse tolerance basis: the candidate's own standard error (Paul, 2026-10-18; D-191; supersedes the placebo basis above for every experiment registered from now on):** each "no worse" tolerance is one state-clustered standard error of the candidate's own before-and-after change (candidate minus production, paired by row, bootstrapped by state). The formula is fixed in the pre-registration; the number is computed at scoring. The placebo-based value (validation/noise_tolerances.json) is reported beside it for transparency only and does not gate. Experiments already registered keep the tolerances they registered.
- **Gate style for one-sided bust signals (Paul, 2026-10-18):** bust-phase bias and downturn skill are the targets; pooled bias and expansion-phase bias are "no worse" checks within tolerance, so a bust signal is not required to fix expansions.
- **Cycle series stopped (Paul, 2026-10-18; D-168, dates withdrawn by D-172):** the freeze is set by criteria, not dates; the only fixed date is the 2026-12-15 submission. Post-freeze or later candidates: a cycle-signal design fitted on both phases (expansion and bust); E-124 months' supply, E-125 builder lots, E-127 lumpy multifamily (brought forward by Paul, 2026-10-19, as E-152); E-118 range calibration by type and horizon; the Indiana prior mismatch (E-119 review); the value-gap refit with pooled fees; Texas multi-county shares; the FHFA 2010-to-2020 tract crosswalk; decoupling the release-speed stress from calibrated range ends.
- **2026-10-18 — post-freeze candidate (Paul, D-184):** the monthly-permits line (E-137, E-141, E-143) is closed and disclosed. The year-to-date monthly-permits signal improves bust bias, expansion bias and county and state skill, but shifts pooled and rural bias beyond measured noise (placebo tolerances, validation/noise_tolerances.json) whether applied as a compounding drift or a flat capped shift. Revisit after the freeze with a design that holds pooled and rural bias, under a new pre-registration.
- **2026-10-18 — post-freeze candidates (Paul, D-193):** Indeed Hiring Lab job postings (E-146) and Census Household Pulse stress indicators (E-147) as starting-point signals. Each improved its target (0.236 to 0.224; 0.218 to 0.194) but failed one no-worse check (county error and the Austin retrocast; rural bias). Retest after the freeze with a design that holds county error and rural bias, under a new pre-registration and D-191 tolerances.
- **2026-10-19 — E-127 line closed; baseline bias disclosed at the freeze (Paul, D-202):** E-152 (1–4 and 5+ unit permits forecast separately, 5+ pooled by state) was rejected; its diagnosis found the urban shortfall is growth in 5+ unit buildings, not lumpiness. Freeze criterion: the baseline bias is disclosed with both figures (expansion-period and full-cycle, from validation/baseline_cycle_bias.json). Post-freeze candidate: a 5+ unit growth signal for urban counties, under a new pre-registration and D-191 tolerances.
- **2026-10-19 — post-freeze candidate (Paul, D-213):** a narrower bust-period design building on G1 (E-155), which cut bust-year bias from −0.556 to −0.325 but was not adopted (pooled bias unchanged, county error worse, 23 no-worse checks failed). To be pre-registered with bust bias and downturn skill as targets and pooled and expansion bias as no-worse checks (D-211 margins and 2-SE guard).
- **2026-10-19 — post-freeze (Paul, D-216):** G4's project-choice structure (the funnel: eligible sites → projects that pencil → projects chosen) moves to after the freeze. Paul (plan, 2026-10-19): "Make the demand cap an explicit, uncertain assumption that allows for latent demand." Checked before the freeze (D-216): the fee and parking levers already act on already-legal development (the baseline flow), not only on newly allowed parcels; no change.
- **Submission build covers all states (Paul, 2026-10-18):** development uses PA and NH; the submission build must include all 50 states plus DC. That happens after the D-157 masking is lifted (after Raleigh and Grand Rapids are scored), before the repo goes public: regenerate every state's run, bundle and briefs, and re-run the all-states health check and the R14 validator over them.

## Prospective "no worse" rule with practical margins fixed in advance (D-207; ADOPTED by Paul 2026-10-19, D-211, with a 2-SE guard)

**Status: ADOPTED (Paul, 2026-10-19; D-211).** For every experiment registered from now on, each "no worse" check uses the fixed margins below **and** a 2-standard-error guard: a check fails if the change is worse than its margin, or worse by more than 2 state-clustered SEs of the candidate's own paired change (D-191 basis) even when inside the margin. Not retroactive: experiments registered before D-211 keep their registered rule, and every recorded decision stands. The text below is the original proposal, kept for the record.
**Status: PROPOSED, not in force.** Paul decides whether it replaces D-191 for experiments registered after his decision. It is not applied retroactively: every recorded decision stands, and the table below is shown for comparison only. Margins, rule and bins were fixed in validation/experiments/d207/spec.json (commit b983385, pushed) before the table was computed; the six result files had been opened to list their metrics, so the margins rest on the measured noise and the practical scales below, not on those results.

**Why.** Under D-191 the tolerance is one state-clustered SE of the candidate's own paired change, so its size is set after the candidate is run: a precise candidate fails on a change too small to matter (E-149: county annual error up <span class="n" data-src="nw" data-path="/experiments/3/items/0/worse_change" data-rule="pct" data-dp="1">0.4%</span> of its level, SE <span class="n" data-src="nw" data-path="/experiments/3/items/0/se_paired" data-rule="exact">0.00022</span> log points), while a noisy one passes a larger change. A margin fixed in advance states what size of harm matters before any candidate exists.

**Rule.** A no-worse check passes when the candidate's change in the worse direction (bias: rise in |median signed log error|; coverage: rise in |coverage - nominal|; scores: relative rise over production's level) is at most the margin below. The state-clustered SE of the paired change is still computed and reported; a pass is marked *clear* when the change plus one SE is also within the margin. Target gates (improve by more than one SE), count floors (2% or 2 homes) and the humming targets are unchanged.

| Metric | Margin | Measured noise (no-signal placebo SE, validation/noise_tolerances.json) | Practical scale |
|---|---|---|---|
| \|bias\|, pooled, each county type and each cycle phase | <span class="n" data-src="nw" data-path="/margins/bias/margin" data-rule="exact">0.02</span> log points | county pooled <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/county/bias_pooled" data-rule="exact">0.007</span>, urban <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/county/bias_type_urban" data-rule="exact">0.0178</span>, bust <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/county/bias_bust_2005_2009" data-rule="exact">0.0095</span>; state <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/state/bias_pooled" data-rule="exact">0.0109</span> | about 2% of permits, a fifth of the ±10% bias band; small beside the disclosed bias (expansion <span class="n" data-src="cycle" data-path="/windows/e058_existing/overall/median_signed_log_error" data-rule="exact">+0.184</span>, full cycle <span class="n" data-src="cycle" data-path="/windows/full_cycle/overall/median_signed_log_error" data-rule="exact">+0.000</span>) |
| \|coverage - nominal\|, county 80% and 50% | <span class="n" data-src="nw" data-path="/margins/coverage_county/margin" data-rule="exact">0.02</span> (two percentage points) | <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/county/coverage_80" data-rule="exact">0.0037</span> (80%), <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/county/coverage_50" data-rule="exact">0.0037</span> (50%) | a fifth of the 10-point half band (70–90%, 40–60%) |
| \|coverage - nominal\|, state 80% and 50% | <span class="n" data-src="nw" data-path="/margins/coverage_state/margin" data-rule="exact">0.03</span> (three percentage points) | <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/state/coverage_80" data-rule="exact">0.0144</span> (80%), <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/state/coverage_50" data-rule="exact">0.016</span> (50%) | about two placebo SEs; a third of the half band |
| County scores: WIS, 80% interval score, mean absolute log error | <span class="n" data-src="nw" data-path="/margins/score_county/margin" data-rule="pct" data-dp="0">1%</span> relative | mean absolute log error <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/county/mae" data-rule="exact">0.0046</span> = <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/county/mae" data-rule="pct_of" data-dp="1" data-path2="/experiments/5/items/0/level">0.9%</span> of its level | the county skill tie with the 3-year average is narrower than this (criterion 3), so a loss inside the margin is still reported against criterion 3 |
| State scores: WIS, mean absolute log error | <span class="n" data-src="nw" data-path="/margins/score_state/margin" data-rule="pct" data-dp="0">3%</span> relative | mean absolute log error <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/state/mae" data-rule="exact">0.0057</span> = <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/state/mae" data-rule="pct_of" data-dp="1" data-path2="/experiments/5/items/1/level">2.7%</span> of its level | just above one placebo SE (50 state clusters) |
| Six tuning retrocasts: mean interval score / actual | <span class="n" data-src="nw" data-path="/margins/score_retrocasts/margin" data-rule="pct" data-dp="0">5%</span> relative | <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/retrocasts_is_over_actual" data-rule="exact">0.4303</span> = <span class="n" data-src="nw" data-path="/noise_basis/placebo_se/retrocasts_is_over_actual" data-rule="pct_of" data-dp="1" data-path2="/experiments/0/items/9/level">3.3%</span> of its level | six cases (weak); the 1.05 x C0 floor and the 'no case leaves its 80% range' check stay |

**Side by side on the six experiments registered under D-191 (not applied retroactively; result files read only, nothing re-run; validation/experiments/d207/noworse_side_by_side.json, pipeline/noworse_proposal.py).**

| Experiment | Target gates (as registered) | No-worse gates failed, D-191 (as decided) | No-worse gates failed, proposed margins | Decision recorded (D-191) | Proposed rule would have said |
|---|---|---|---|---|---|
| E-146 | pass | N1, N5 | none | reject | adopt (not applied) |
| E-147 | pass | N3 | N3 | reject | reject (not applied) |
| E-148 | fail | N1, N2, N3 | N1 | reject | reject (not applied) |
| E-149 | fail | N1, N2, N3 | none | reject | reject (not applied) |
| E-150 | fail | none | none | reject | reject (not applied) |
| E-152 | fail | NW2, NW3 | NW2, NW3 | reject | reject (not applied) |

Where the rules differ: E-146 failed D-191 on county annual error (+<span class="n" data-src="nw" data-path="/experiments/0/items/0/worse_change" data-rule="pct" data-dp="1">0.8%</span> of its level, SE <span class="n" data-src="nw" data-path="/experiments/0/items/0/se_paired" data-rule="exact">0.00079</span> in log points) and on the retrocasts (+<span class="n" data-src="nw" data-path="/experiments/0/items/9/worse_change" data-rule="pct" data-dp="1">0.8%</span>); both are inside the proposed 1% and 5% margins, so with its target met the proposed rule would have said adopt. The county error pass would not be clear: that worsening is several SEs from zero (a real, small loss) and its change plus one SE exceeds the 1% margin, so whether a pass should also require 'clear' when the change is beyond two SEs is left open for Paul. E-146 stays rejected (D-193); a retest after the freeze would need a new pre-registration. E-147's rural bias rise (<span class="n" data-src="nw" data-path="/experiments/1/items/2/worse_change" data-rule="exact">0.02437</span>) fails both rules. E-148, E-149 and E-150 fail their target, and E-152 its three targets, under either rule; E-152 also fails state skill (+<span class="n" data-src="nw" data-path="/experiments/5/items/1/worse_change" data-rule="pct" data-dp="1">8.2%</span>) and state 50% coverage (<span class="n" data-src="nw" data-path="/experiments/5/items/5/worse_change" data-rule="exact">0.0304</span> against <span class="n" data-src="nw" data-path="/margins/coverage_state/margin" data-rule="exact">0.03</span>) under the proposal. Item by item (each item under the 1-SE rule, not only its gate), the proposal is looser than D-191 only where changes are precisely measured but small (E-146 N1 and N5, E-148 and E-149 bias, E-149 county error, E-152 state 80% coverage); it would be stricter for a candidate whose SE is wider than the margin, which none of the six had.
- **2026-10-19 — post-freeze candidates (Paul, D-218):** replace the frozen BLS inputs with permissive Census series, each under a new pre-registration: LAUS county labour force -> ACS 5-year B23025 (labour-force term of the demand layer; checked by a golden field diff and the D-211 gates on retrocasts and humming); PPI net inputs to residential construction -> Census's constant-quality price index of new single-family houses under construction (LIHTC line; checked by its correlation with the PPI over 2015-2025 and a field diff on that line).
- **2026-10-19 — post-freeze candidate (Paul, D-221):** the small-county G3 range shape (counties under 20 homes in the five years before the start year), widths only with every year's median held (E-165). It met both targets (WIS and 80% coverage for small counties improved; no median, no other county and no state row moved beyond its margin) but failed one registered check: year-1 50% coverage over all counties, already above its band, moved further out. Revisit after the freeze with a design that does not widen year 1 where coverage already runs high, under a new pre-registration and D-211; E-159 and E-164 (earlier G3 versions) were also rejected. Third look at the same rows: a revisit needs fresh rows or a later vintage.
