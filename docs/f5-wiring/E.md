# Wiring note, group E: by_right and design_standards (D-385)

For the integrator (wave 2). Group E built the two levers' model functions, their lever file and their tests; it edited no integrator-owned file (`cli/run.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`, `model/index.ts`, `model/src/benchmarks.ts`). Spec: docs/F4-LEVER-DESIGN.md sections 4.12 and 4.13 and `levers/f4/levers_f4.yaml` (D-373), with the coordinator's rulings: design_standards' official setting is objective standards with no premium, and local review is at most official; by_right: hearing is at most by right, and odds 1, extra months 0 and deterrence 0 equal by right; the hearing approval odds and the design premium are user settings shown with their ranges; both levers carry the on-screen label "assumption-driven: shows direction, not size". Built on f5/build after D-375 (620a9152).

## What group E delivers

| File | What |
| --- | --- |
| `model/src/approvalClock.ts` | `approvalProcessEffect`, `processDelay`, `approvalProcessAdoption`, `approvalProcessAduBill`; settings `BY_RIGHT_OFFICIAL` ("by_right"), `DESIGN_STANDARDS_OFFICIAL` ("objective"); user settings `RELIEF_APPROVAL_ODDS_SETTING` (0.8, range 0.5 to 0.95) and `DESIGN_COST_PREMIUM_SETTING` (0.02, range 0 to 0.08); `APPROVAL_PROCESS_EVIDENCE_LABEL`; `APPROVAL_PROCESS_PARAMS` (the lever file path); the D-384 local helpers `sampleTwoPieceUniform`, `validateApprovalProcessFile`, `drawApprovalProcessParameters`. Every existing variant and function unchanged. |
| `model/src/proforma.ts` | Two optional `CostTerms` fields: `designCostPremium` (share of hard cost, at least 0) and `approvalCostFactor` (total cost times this, at least 1). Absent, the pro forma is the expression used before, bit for bit. |
| `model/src/scenario.ts` | Three optional `AdoptionInputs` fields: `approvalOdds` (in [0, 1], on the yearly rate), `deterrence` (in [0, 1], lots removed from eligibility for good) and `localReview` ({ lotShare, pPencil }). Absent, `adoptionIncrement` is the code used before, bit for bit. |
| `assumptions/levers/approval_process.yaml` | Six inputs: two user settings (fixed, `evidence: setting`) and four drawn inputs (two_piece_uniform, D-384); `settings` blocks for both levers (official, values, labels, user settings with ranges); `evidence_label`. |
| `tests/model/approval-process.test.ts`, `tests/model/approval-process-frozen.ts` | The register checks (below) and bit-for-bit digests of every approval-clock variant, 400 pro formas and 400 adoption and cost-change increments, taken on 620a9152 before any change. |

## The mechanism (as built)

With M = `ac_permit_months_now` (months by right today) and X extra months, the approval-clock terms run in reverse (time cut 1, certainty 1):

- cost ratio = (1 + carry(M + X)) / (1 + carry(M)), at least 1 (new homes carry land and predevelopment; ADUs predevelopment only, `aduCostRatio`); carry is `approvalCarry` from commercialLand.ts at the 10-year Treasury plus `construction_rate_spread`.
- premium add = `risk_premium_small_builder` x `ac_permit_risk_share` x X / (M + X), from 0 to the timing part (the spec's bounded form, kept by coordinator ruling; see the limits below).

Months per lot (X = `f4_relief_extra_months`, ts = `f4_design_time_share`; the register's X includes design review's share ts):

| | lots without case-by-case review | reviewed lots (share `f4_design_review_share`, local review only) |
| --- | --- | --- |
| by right | 0 | ts x X |
| hearing | X x (1 minus ts) | X |

With objective standards every lot is a lot without case-by-case review. Reviewed lots carry the hard-cost premium (the user setting) under either by_right setting. A hearing removes the share `f4_relief_deterrence` of eligible lots for good (never proposed, as the register words it) and passes the approval odds (user setting) on the yearly rate of the rest, so a denied owner may apply again in a later year.

`adoptionIncrement` with `localReview` returns adoption(all lots) + adoption(reviewed lots, their P_pencil) minus adoption(reviewed lots, the common P_pencil). Adoption is linear in eligible lots, so this equals the two lot groups run apart (tested), and it is exactly the plain run when the two P_pencil are equal.

## Exact calls

Add to `model/index.ts`: nothing new is needed (the functions are in approvalClock.ts, proforma.ts and scenario.ts, already exported). In `benchmarks.ts`:

**Effect, once per run** (both levers share it):

```ts
const e = approvalProcessEffect({ byRight, design, params: q, treasury10y, draws: D, approvalOdds, designCostPremium });
// e.official is true at by_right + objective, returned before any parameter is read (the lever files need not be
// loaded): skip everything below, the published path runs unchanged.
// Raised premiums, once per effect (not per county):
const premPlain = premium.map((x, k) => x + e.plain.premiumAdd[k]!);
const premRev = premium.map((x, k) => x + e.reviewed.premiumAdd[k]!);
```

**runMissingMiddleBenchmark** (HB 2185 and the contest's missing middle). Add an optional argument `approvalProcess?: ApprovalProcessEffect`. When it is given and not official, per county and draw:

```ts
const delay = (x: ProcessDelay) => ({ approvalCostFactor: x.costRatio[d]! });
// yieldOf gains an optional extra CostTerms object, spread into its CostTerms literal; the reference yRef is not changed.
const yPlain = yieldOf(d, ..., { ...(e.byRight === "hearing" ? delay(e.plain) : {}) });
const yRev = yieldOf(d, ..., { ...delay(e.reviewed), designCostPremium: e.designCostPremium });
const ret = (x: ProcessDelay) => (treasury10y + premium[d]!) / (treasury10y + premium[d]! + x.premiumAdd[d]!);
const pPlain = e.byRight === "hearing" ? pencilAfterCostRatio(anchorNow, (yPlain / yRef[d]!) * ret(e.plain), sigma[d]!) : pCounty;
const pRev = e.reviewShare ? pencilAfterCostRatio(anchorNow, (yRev / yRef[d]!) * ret(e.reviewed), sigma[d]!) : pPlain;
const inc = adoptionIncrement(approvalProcessAdoption(ai, e, d, { plain: pPlain, reviewed: pRev }), years.length);
```

where `ai` is today's AdoptionInputs literal. The yield ratio carries the cost factor; `ret` carries the premium add as the approval clock's return ratio does (inverted: it lowers the share that pencils). Use `delay(...)` only on the county pro forma, never on Portland's reference.

**runAduBenchmark** (HB 2186, SB 1346). Add the same optional `approvalProcess`. On county rows only (California's calibration rows keep their conditions, as the clock does), per county and draw:

```ts
const pPlain = e.byRight === "hearing"
  ? pencil(d, rent, scaler * e.plain.aduCostRatio[d]!, 0, ins, treasury10y, premPlain, cSpread, tax)
  : ai.pPencil;
const pRev = e.reviewShare
  ? pencil(d, rent, scaler * e.reviewed.aduCostRatio[d]! * (1 + e.designCostPremium!), 0, ins, treasury10y, premRev, cSpread, tax)
  : pPlain;
const incBr = adoptionIncrement(ai, years.length);                     // today's increment (by right, objective)
const incLever = adoptionIncrement(approvalProcessAdoption(ai, e, d, { plain: pPlain, reviewed: pRev }), years.length);
const { bill, lawAlone: law, covered: cov } = approvalProcessAduBill(incBr, incLever, lawShare);
// yd[h][d] = bill[h]; lawAlone[d] += law[h]; covered[ci][h][d] = cov[h]; the gross lines follow yd as today.
```

ADU survey costs are all-in, so the design premium multiplies the all-in cost per sq ft (the same as `designCostPremium` would on `hardCostPerSqft` with no soft cost); either form is fine, the test uses `CostTerms.designCostPremium`. **Current law (coordinator ruling).** A current law already allows some ADUs (lawShare). Current-law ADU output is held at its by-right figure, and the lever's whole loss is charged to the bill: bill = inc_br x (1 minus lawShare) minus (inc_br minus inc_lever), floored at 0, with lawAlone from inc_br (`approvalProcessAduBill`, tested). So `currentLawAlone` and the E-083 covered draws (`coveredCountyYearDraws`) do not move with the lever; only the bill's line does. The reason: the lever asks what the bill's by-right clause is worth, so its loss belongs to the bill's line; current-law ADUs are a separate published line that must not change with a bill setting. Do not route this through `countyApproval`: that hook recomputes `lawShare` and the covered draws with the changed pro forma. With the SB 1346 clock (`countyApproval`) also on, multiply the cost factors and subtract `premiumCut` from the raised premium; this combination is not tested here.

**Lot ledger** (`captureLedgerInputs`, D-288 all-ADU-types headline, D-367 combined bills). `L.perLot` does not carry the odds, the deterrence or the review split. Until the ledger is extended, refuse `--by-right hearing` and `--design-standards local_review` with `--adu-all` and with the bill-package runs; the official settings need nothing.

## Flags and defaults

- `cli/run.ts`: `--by-right <by_right|hearing>` (absent = by_right = official), `--relief-odds <x>` (only with hearing; refuse values outside 0.5 to 0.95, the register's user range; default 0.8), `--design-standards <objective|local_review>` (absent = objective = official), `--design-premium <x>` (only with local_review; refuse outside 0 to 0.08; default 0.02). Read values, labels, ranges and official settings from `assumptions/levers/approval_process.yaml` (`settings`).
- Parameters: when either lever is away from official, load `assumptions/levers/approval_process.yaml` and the two ids `ac_permit_months_now` and `ac_permit_risk_share` from `assumptions/levers/approval_clocks.yaml` (their published distributions). Each parameter has its own stream (params.ts), so adding them changes no other draw. Draw the lever file with `drawApprovalProcessParameters(file, D, seed)` until group H's `two_piece_uniform` is in rng.ts; after H merges, replace it with `drawParameters` and `validateApprovalProcessFile` with `validateAssumptions` (same stream, same inverse CDF, so the draws are identical; check with a digest), and delete the three local helpers. Pass the two user settings as numbers, not as draws.
- Reproduce block and run ID: include each flag when it is away from official.
- `app/lib/levers.ts`: by_right and design_standards move from "coming later" to live on the ADU (`hb2186`, `sb1346`) and missing-middle (`hb2185`, `middle`) entries. design_standards: SB 1346 has no design clause (its official run carries none); the lever still runs on it as a what-if. Every result either lever moves away from official carries "assumption-driven: shows direction, not size" (`APPROVAL_PROCESS_EVIDENCE_LABEL`); the odds and premium sliders show their ranges.
- `app/scripts/lever-grid.ts`: by_right is discrete: stored full runs for hearing at odds 0.5, 0.7, 0.8 and 0.95, held-out runs at 0.6 and 0.875. design_standards is discrete: local review at premium 0, 0.02, 0.05 and 0.08, held-out at 0.035. The straight line between stored odds or premiums is shown only if both emulator thresholds pass at every held-out setting (docs/F4-LEVER-DESIGN.md section 1); otherwise full runs only.

## Published runs that must stay identical in value

With both flags absent (and at by_right + objective given explicitly): every published run and figure. In particular:
- every state's `adu_benchmark` and `missing_middle_benchmark` blocks (default, HB 2185 market parking), the HB 2186, SB 1346 and HB 2185 bill runs, county, district and yearly district figures;
- every approval-clock run: the five new-home variants and pa_sb1346; Kansas's current run (da0de4e53185 lineage), its law run with `ks_sb418_hb2088` (1b0e7df01e96 lineage) and the ks_sb418 run, with the D-375 value-by-value comparisons in `validation/d375/` (tools/d375_compare.py: 0 unexpected differences);
- every other scenario, the workspace, answer and district bundles, `app/public/bundles/*/levers.json` rows already stored, every `combos.json` cite and the law package goldens (hashes aside).

Run IDs and the model code hash change; values do not. `tests/model/approval-process.test.ts` holds the function-level part bit for bit.

## Full-run checks for the integrator

1. Flags absent against `--by-right by_right --design-standards objective`: every scenario block identical in value, for PA and one other golden state.
2. `--by-right hearing --relief-odds 1 --set f4_relief_extra_months=0 --set f4_relief_deterrence=0` against by right: identical in value. Odds 1 is outside the app's range (0.5 to 0.95), so the CLI accepts it for this check run only; the same check is tested at function level in tests/model/approval-process.test.ts.
3. `--design-standards local_review --design-premium 0 --set f4_design_time_share=0` against objective: identical in value.
4. Hearing at most by right, and local review at most objective, in every county, year and draw; non-increasing in the premium across 0, 0.02, 0.035, 0.05, 0.08; non-decreasing in the odds across 0.5 to 0.95.
5. ADU runs with either lever away from official: `currentLawAlone` and the E-083 covered draws identical in value to the official run; the bill line at least 0 and at most its official value in every county, year and draw.
6. Same seed gives identical results; P10 at most P50 at most P90; counties and districts sum to the state; output at least 0; other scenarios unchanged; `combos.json` unchanged at official.
7. Emulator thresholds at the held-out settings (one tenth of the statewide P10 to P90 width; one fifth of each county's width where the county's P90 exceeds 10 homes).

Per-year direction rests on the yearly take-up share staying small: a lower take-up leaves more lots for later years, so in principle a later year could rise if the share taken in earlier years were very large (not at the benchmarks' rates; five-year totals always move the stated way). Check 4 is per county, year and draw and would show it.

## Published comparison

None available for either lever (register): no Pennsylvania hearing data and no design-review cost study were read. No "disagrees with published evidence" label applies.

## Disclosure (register text)

- by_right: "Approval odds (set by the user), delay and the share of owners a hearing deters are assumptions; no Pennsylvania hearing data were read." Bias: unknown (a lenient hearing board makes the gap small; a hostile one makes it larger).
- design_standards: "The cost (set by the user) and delay of case-by-case design review are assumptions; no study measuring them was read. This is the lever with the least evidence." Bias: unknown (no evidence on size; the range is wide on purpose).

Stated simplifications for the limits, with bias directions:
- **Risk channel likely runs low.** The premium add is the register's bounded form, P x rs x X / (M + X). A strict reverse of the clock's formula (X / M, capped at the timing part P x rs) is larger, by about (M + X) / M before the cap: at the centrals (P 0.035, rs 0.075, M 2.5), 0.14 points against 0.26 for reviewed lots under a hearing (X 3), and 0.12 against 0.22 for lots without review under a hearing (X 2.1). Bias: under on the hearing's and review's loss through the risk channel.
- **M is the single-family building-permit mean** (`ac_permit_months_now`) for every prototype: likely overstates the hearing effect for missing middle and understates it for ADUs.
- **One statewide review share** (the register gives no density-class values): likely understates the review loss, since case-by-case review is more common in the denser, higher-value towns where more of these homes would be built.
- **Approval odds on the yearly rate** (denied owners re-apply at the same rate; the lot stays eligible): leans over on hearing output, so under on the hearing's loss. Deterrence removes lots for good, as the register words it.
- **ADUs:** the whole loss is charged to the bill line; current-law ADUs stay at their by-right figure.

## Expected failures on this branch

- `packages/law/tests/contract.test.ts` model pin (D-201): model/src changed; the f5/build merge step re-pins.
- `tests/python/test_regeneration_record.py`: the f5/build marker (D-377).
- `tests/model/assumptions.test.ts`, "every lever parameter file validates": f5/build's validator does not yet know `two_piece_uniform` (group H adds it, D-384). It passes once H merges; `validateApprovalProcessFile` passes here.
- `validation/input_medians.json` freshness: not regenerated here (integrator, once); `pipeline/input_medians.py` needs H's `two_piece_uniform` median as well.

## Not built here

Kansas SB 418 New Sec. 1(c)(1) and New Sec. 3(a)(3) stay "partly" (they need the share of Kansas approvals that are discretionary today and a finish cost share, both unread).
