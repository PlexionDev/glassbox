# Freeze checklist: proposed statuses for Paul's sign-off (items 1–8)

Prepared 2026-10-19 on `stageF/freeze-audit`, cut from `origin/phase3/cross-validation` at 39dd3ab. **Read and propose only. No status in validation/freeze_checklist.json has been changed.** A status changes only with Paul's sign-off, in the same commit as its evidence.

No-inspection rule (D-157) respected: no output for Washington, North Carolina, Michigan or Montana was read or printed. Golden files for those states were only listed by name in a commit's file list. No sealed or locked data was opened.

## Summary

| Item | Current | Proposed | Remaining work (effort; changes model outputs?) |
| --- | --- | --- | --- |
| 1 Stage D open items closed | done | **done** (evidence still holds) | none |
| 2 E-056 decided | done | **done** (evidence still holds) | none |
| 3 Tuning cases scored | done | **done** (evidence still holds) | none |
| 4 CBP test run | done | **done** (evidence still holds) | none |
| 5 Lever library and limits register | done | **done** (evidence still holds) | none |
| 6 P1 levers 1–5 | open | **done** | none for the criterion. Lever results quoted in D-111 to D-125 predate E-158; the committed lever run was regenerated on the G0 code (57ce6df) |
| 7 Missing-middle re-tune | open | **done by decision** for the re-tune (D-113 amendment); **open for disclosure** under Paul's 2026-10-19 requirement | missing-middle disclosures absent from four reader-facing documents (about 2–3 h, text only, no model output change); one log inconsistency (minutes) |
| 8 Weakness fixes W1, W2, W4, W6 | open | W1 **done** (one K1 ruling for Paul); W2 **done** under "where available"; W4 **done**; W6 **open (small)** | W6: lever scenarios carry neither a rent/price block nor an explicit "not estimated" (about 1–2 h, report only, no existing number changes) |

---

## Items 1–5: still hold after today's changes

Today's changes checked: G0 (D-206: E-154 rejected; E-156 labels only; E-157 origin-safe widths, no production change; E-158 keyed random streams, goldens accepted at 33cfa14); G1 (E-155 not pre-registered; bust gain listed post-freeze, D-213); G3 (E-159 rejected, D-212); G2 (E-160 to E-163 all rejected, D-215); the BLS freeze (D-218: LAUS and PPI frozen at current vintages with SHA-256s; fixture goldens unchanged); per-district increments (D-205, E-153: golden field diff shows only `district_increments` added; goldens accepted).

- **Item 1.** Holds. E-055 keep, E-048 keep (D-095), E-069 keep (D-096), E-105 reject (D-142); bias disclosed, now with both the expansion-period and full-cycle figures (D-202; validation/baseline_cycle_bias.json; disclosure commits e53ed3c, b40d376). G0 changed how humming criterion 1 is measured (origin-safe widths, E-157), not freeze item 1.
- **Item 2.** Holds. E-056 decision `reject` in validation/experiments.json. A decision is recorded, so the item is met.
- **Item 3.** Holds. validation/calibration_card.json lists all six cases: ca_adu_2017, mpls_2040_2019, nh_adu_2017, portland_rip_2020, houston_lot_size_2013, austin_home_2023. Last edited b40d376 (disclosure wording only).
- **Item 4.** Holds. E-070 decision `reject` (held as a data-validity deviation; D-097); Stage F closed (TUNING-PROGRAM.md:170).
- **Item 5.** Holds. The lever validator (levers/validate.py) runs clean on this branch: P1 9 partial and 3 not modelled; D-priority 12, all `disclosed_only` (D-103, D-104). Humming criterion 8 reads **met** in validation/humming.json.

## Item 6: P1 levers 1–5. Proposed: done

| Lever | Decision / experiment | Statute-verified (D-105) | Pre-registered → run → review fixes → merge | Evidence grade, bias | Cross-check | Golden |
| --- | --- | --- | --- | --- | --- | --- |
| 1 Commercial land by right | D-111 / E-078 | 6 verified, 3 corrected, 2 secondary only (NH HB 631, Pew count; NH runs are what-ifs) | 28b14ea → fbbf965 → 0eb7f71 → 01bf87b | limited, over | in-sample only: Florida 82% of its count | goldens identical with the flag off |
| 2 Lot-size caps | D-114 / E-079 | 2 verified, 2 corrected, 1 not enacted (UT HB 184) | 9c293cc → 7372569 → 72d7e36 → d26bd92 | limited, over | in-sample Houston (tuning case) | byte-identical, both modes |
| 3 Shot clocks + third-party review | D-116, D-119, D-121 / E-080, E-082 to E-085 | 1 verified, 2 corrected, 1 not enacted; KS SB 418 encoded under D-121 | a97dcef → f86612d → e443b62 → c4347b7 | limited, under | none possible (2025–26 laws); slope check 0.32× PA, 0.59× NH, inside 0.25×–4× | byte-identical throughout |
| 4 Single-stair | D-122, D-126 / E-086 | 7 verified, 1 secondary only (19-state count) | 1c09889 → 1998fff → e34e0bf → 707b976 | limited; headline is the cost channel only (D-126) | BPS building size, reported; pre-registered sign not confirmed (not gating) | byte-identical |
| 5 Manufactured / modular | D-123 to D-125 / E-087 to E-090 | 5 verified, 1 corrected | b263133 → 6a6f41c → 9e038f9 → 1b2b718; E-088 aeff89e → 0b0388f; E-090 6767a8b → 368f7d2 | limited; placements outside permit counts | E-088 pass: MHS 2009–13 median absolute error 6.5%, Spearman 0.98 | field diff: 0 existing fields changed (E-088, E-090) |

- Statute-register hash and quote check (`tools/statute_register.py --check`, run against the saved texts in <projects folder>/permit-cv/outputs): every P1 lever 1–5 entry passes. The 13 entries that fail are non-P1 (LIHTC, office conversion, senior mobility, HB 2186) and fail only because their git-ignored texts are not saved locally.
- Each lever is off by default; its parameters are drawn on their own streams, so the goldens cover the flag-off path. E-158 (today) re-keyed lot and zoning streams, so the lever figures quoted in D-111 to D-125 are historical. The committed lever run (docs/generated/runs/pa_levers.json) was regenerated on the G0 code (57ce6df), and the lever briefs read it under R14.
- "Cross-checked where data allow": met as recorded. Levers 3–5 have no after-period data for the encoded laws. Lever 4's check did not confirm its sign, and the headline was cut back to the cost channel (D-126).

## Item 7: missing-middle re-tune. Proposed: done by decision for the re-tune; open for disclosure

**Re-tune run and decided.** E-074 was pre-registered at 9f23346 and run at 0ba896b. Review fixes went in at 898a25c and the result was recorded at 89762d6 (merge a2e6cc2). It passes its leave-one-case-out rule: mean interval score 8,432 → 4,830, and all 3 cases fall inside the range. Every candidate carries the Austin SF-3 double-count fix: mm_substitution_share for Austin is uniform 0–2/3, which alone moves Austin's log error from −0.80 to −0.59 (D-113). Result files: validation/experiments/e074/result.json and posthoc.json.

The decision (DECISIONS.md D-113, amendment 2026-10-17, Paul): "E-074 held as a logged validity deviation (the 2–4 unit count misses most middle housing; the fit sits at the grid edge). Missing-middle over-forecast disclosed; measure mapping is a post-freeze candidate." Production is unchanged.

Log inconsistency (fix in minutes, text only): validation/experiments.json:2295 records E-074 `"decision": "reject"`, while D-113 records "held as a logged validity deviation". Proposed: change it to the D-113 wording when Paul signs.

**(a) E-074 measure mismatch: not resolved; stays open and post-freeze.** No experiment or decision maps modelled middle homes to the measured 2–4 unit count. It is listed as a post-freeze candidate at docs/TUNING-PROGRAM.md:196 ("map modelled missing-middle homes to the measured 2–4 unit count (E-074, D-113)") and :197 (revisit missing middle, including Portland E-107). D-113 rejected a measure-mapping factor before the freeze because it would be a new mechanism outside scope. G0 (D-206) also notes that missing-middle uptake may include conversions.

**(b) Portland negative result (E-107, E-108c, limit 33): where it is disclosed.**
- docs/MODEL_AND_ASSUMPTIONS.md:99, limit 33: "negative measured change, inconclusive under the placebo-based test". Both measures are given (0.54 placebo-distribution, governing; 2.95 diagnostic), linked to the E-074 hold, with likely bias over.
- docs/HUMMING.md:254: the same flag and wording; :207 lists Portland as "Inconclusive"; :13 names it in the robustness row.
- validation/calibration_card.json:322: `"flag": "Portland (Multnomah): negative measured change, inconclusive under the placebo-based test"`.
- docs/MODEL_ASSUMPTIONS_OVERVIEW.md:248 cites limit 33 in the limits table, and :330 says Portland ran "against" the model's direction, unattributed. **Gap:** the overview never states "inconclusive under the placebo-based test" or the two power measures, which Paul's 2026-10-18 wording requires.
- **Gap:** absent from docs/POLICY_SCENARIO_COMPARISON.md, the missing-middle and HB 2185 briefs, and the starter-bill appendix.

**(c) Missing-middle limits: every place they appear.**

| Disclosure | Where it appears (file:line) | Missing from (gap) |
| --- | --- | --- |
| Lever "over" bias | levers/missing_middle.yaml:65–68 (direction over, limit 13, D-099); MODEL_AND_ASSUMPTIONS.md:99, :362; overview:248 ("over") | POLICY_SCENARIO_COMPARISON.md; briefs; appendix |
| Portland about 8× high (D-099) | MODEL_AND_ASSUMPTIONS.md:362 (Appropriate use, item 4); overview:248, :326 | POLICY_SCENARIO_COMPARISON.md; briefs; appendix |
| Limit 3 (no cost step, 3–6 homes; bias unknown) | MODEL_AND_ASSUMPTIONS.md:57 | overview limits table (:243–260); PSC; briefs; appendix |
| Limit 4 (homes per project ignore lot size; bias unknown) | MODEL_AND_ASSUMPTIONS.md:58 | overview; PSC; briefs; appendix |
| Limit 5 (no conversion or lot-split path; under) | MODEL_AND_ASSUMPTIONS.md:59; overview:254 | PSC; briefs; appendix |
| Limit 13 (Portland package rate; over for narrower bills) | MODEL_AND_ASSUMPTIONS.md:70; overview:248; levers/missing_middle.yaml:68 | PSC; briefs; appendix |

Gap detail (reader-facing documents):
- **Briefs.** docs/generated/pa-missing-middle/brief.md:16–19 and full.md:109–112, and docs/generated/pa-hb2185/brief.md:18–22 and full.md:138–142, list only "not homes completed or capacity on paper", "supply is not affordability" and, for HB 2185, the thresholds line. None gives the over bias, the city retrocasts running high or any missing-middle limit. The source is the limits builder in pipeline/briefs.py:707–757 (`limits_for`). The one-page brief is at its page limit (R16), so the line may have to go in the full brief only.
- **Starter-bill appendix.** packages/law/src/render.ts:180–189 (`appendixHtml`, Limits) lists only provisions not modelled, reach, fiscal and affordability. It has no line on the missing-middle over bias or the retrocasts for the missing-middle starter bill.
- **Policy Scenario Comparison.** docs/POLICY_SCENARIO_COMPARISON.md:75–83 ("What the Tool Cannot Say") cites limit 32 only. It has no missing-middle over-forecast line.
- **Overview.** Limits 3 and 4 and the Portland "inconclusive under the placebo-based test" wording are missing (see above).

Effort to close: about 2–3 h, text only, generated through the existing templates. Rerun `make briefs` and the law appendix under R14 and R16. No model output changes.

## Item 8: weakness fixes

- **W1 evidence base: proposed done.** D-106: the protocol was fixed before searching (validation/evidence/protocol.json, ab2a428); tables validation/evidence/k01–k12; synthesis in pipeline/evidence.py; the literature-vs-Glassbox view is docs/EVIDENCE-BASE.md (a staleness test exists); three deviations are justified. Follow-ups are in D-113: E-072 kept as a logged deviation (Paul), E-073 adopted; commits 026fee9 and 89762d6. Every key parameter carries an `evidence_table` pointer (MODEL_AND_ASSUMPTIONS.md:17). Gaps listed in EVIDENCE-BASE.md:46–55 (K5, K8, K9 coefficients; more K4 and K6 cities) stay judgment, on the sensitivity panel. **For Paul:** K1, moving the central output response toward the long-run median 3.85 (σ near 0.23), is still recorded as "Paul's call; not done" (D-113 alternatives). If he adopts it, model outputs change: fee and parking results roughly double. If he keeps σ, the item is done by decision.
- **W2 permit-level truth: proposed done ("where available").** D-107 / E-076 (pre-registered 175b1b0, run 5e06eef, merged e9a9ab6). Five openly licensed city sources are wired behind the sealing gates, and the pre-registration refuses ADU or conversion city cases not scored on them. docs/WEAKNESSES.md W2 still reads "partly fixed": Los Angeles, Portland and Philadelphia are held on licence terms, and Manchester and Nashua have no usable source. The freeze criterion says "where available", so these do not block the item. ADU calibration is unchanged under its pre-registered rule (1 of 33 counties covered).
- **W4 Pennsylvania implementation tracker: proposed done.** D-109 / E-077 (pre-registered bbf7d62, run ed9db7d, merged 59ee3cb). 73 towns are tracked, 23.7% of single-family detached homes; ADU status is known for 37 (14.2% of homes); the tracker is used by the model; retrocast adoption dates are verified (validation/local_implementation/retrocast_adoption_dates.json). This meets W4's "fixed when". Open but not required: 36 towns unknown, duplex status unused.
- **W6 rent and price: proposed open (small).** D-117 / E-081 (pre-registered a895be2, run a2e07cb, review e696783, merged a94bc42). Every run has `rent_price_effects` for the five benchmark scenarios and local fees, at county and state level, graded limited. The ADU benchmark is explicitly "not estimated" (assumptions/reporting/rent_price.yaml:68; generic return at model/src/rentPrice.ts:154; cli/run.ts:1834). **Remaining:** the optional lever scenarios (commercial land, lot-size caps, shot clocks, single-stair, manufactured, office conversion) have neither a rent/price figure nor an explicit "not estimated". cli/run.ts:1834 passes only the benchmark results, and docs/WEAKNESSES.md W6 lists this as open. Fix: report each lever as "not estimated" with a reason (about 1–2 h, report only). The run files stay byte-identical, while the report hash files change and need golden acceptance. Alternatively, Paul rules levers out of W6's scope, which makes it done by decision. D-117 also leaves two non-blocking questions: comonotonic rent/value draws, and whether missing middle should read "not estimated".

## Decisions Paul must sign off

1. Items 1–5: confirm they stay done.
2. Item 6: mark done with the evidence above.
3. Item 7: mark the re-tune done by decision (D-113 amendment), with the measure mismatch confirmed post-freeze.
4. Item 7: close the four disclosure gaps (briefs, appendix, Policy Scenario Comparison, overview) before the status changes.
5. Item 7: correct the E-074 log entry from "reject" to "held (validity deviation)".
6. W1: keep σ's centre (done by decision) or move K1 toward 3.85 (outputs change).
7. W2: accept "where available" as met while the LA, Portland and Philadelphia licences stay pending.
8. W4: mark done.
9. W6: add "not estimated" for the lever scenarios, or rule levers out of scope.
