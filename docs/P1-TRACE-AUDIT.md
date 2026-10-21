# P1-TRACE-AUDIT.md: end-to-end trace and bug audit (MODEL-V2-SPEC §P1)

**Status (2026-10-21): audit only.** No model code, production output, golden or experiment result was changed. The only additions are this document and the trace tool `tools/trace_draw.ts`. The T1/T2 option economics are adopted. The T3/T3b choice layer is shelved (E-178) and runs here as a diagnostic only. Nothing here reinterprets T3, T3b, E-074 or any earlier verdict (spec §0).

**How to reproduce.** Production runs went to a scratch folder with the same code (`node cli/run.ts --state 42`; the Minneapolis and Austin retrocasts use the commands recorded in `validation/retrocasts/<case>/quantiles.json`). Then:
`TRACE_RUN_42=<run_42.json> TRACE_RUN_27=<run_27.json> TRACE_RUN_48=<run_48.json> node tools/trace_draw.ts --case allegheny|dauphin|mpls|austin|reality-pa --out <file>`.

**Draw traced.** Each trace follows the **central draw**: every parameter at its stated central value, with the fee at the pool centre (z = 0) and the 10-year Treasury at the case origin. Item 4 and the item 10 draw counts also read T1's 400 random draws (seed 20261020, as T2 uses). Hazard multipliers and extra insurance are left out of the production re-evaluation (set to 1 and 0). The central-value chain is close to the production medians for PA and Austin, but not for Minneapolis, where the wide refit ranges skew the draws (see the traces).

**Data used.** Development data only (docs/TURBO-T3-DIAGNOSIS.md):
- PA: the current release in data/processed, with sealed county-years dropped. Allegheny (42003) and Dauphin (42043) are in no locked list.
- Minneapolis and Austin: their committed as-of folders and refit overlays. Their committed tuning outcomes (266 and 507) are quoted from score.json.
- Not read: any scored-window error, sealed county-year, the locked test set, any locked demand county (the tool refuses them), or any masked state. The California ADU table is not opened, so no D-082 row is read.

**PA county with recent 3-4 unit buildings:** Dauphin (Harrisburg). It permitted 22 buildings with 88 units of 3-4 in 2023-2025 (BPS). It is the largest PA total outside Philadelphia among counties not in a locked set.

---

## 1. The ten checks

| # | Check | Verdict | Evidence (detail in §3) |
|---|---|---|---|
| 1 | Best-of-nine noise | **RULED OUT** (draws). A choice-level analogue is **CONFIRMED** | Every option on a lot cell shares one draw: `evaluate(o, cell, c, d)` reads the same `c` and `d` for all options (turbo/src/options.ts:176-249). There is no max over independent draws, and production prices each prototype separately. The logit's option-specific taste shocks do act like independent draws, though: adding a copy of the best 1-4 option raised the build share from 0.400 to 0.496 (Allegheny small vacant lot) and from 0.561 to 0.654 (Austin ADU lots). This copy effect is reported from the trace tool but has not been separately verified |
| 2 | Return vs hurdle definition; financing charged once | **CONFIRMED** | Problem 1: the for-sale R treats all cost as outstanding from land purchase to sale (options.ts:166-167). Problem 2: R deducts construction and approval interest at T + spread, and is then compared with H = T0 + k(T − T0) + p, which charges the Treasury again on the same capital (options.ts:91, 162-163). Allegheny new single-family home: R = 3.0%/yr as modelled; 5.3% before interest; 9.0% as an unlevered IRR; H = 8.8%. The margin moves from −1.07 to +0.02. Caveat: the corrected margin (+0.018) assumes H is on an unlevered basis. Rentals (yield on cost against a yield-basis H) are consistent. Owner-commissioned R is value ÷ cost − 1 with no hurdle (options.ts:217) |
| 3 | Builder-type split scope | **RULED OUT** | The Northeast 57/34/9 split (SOC 2023-2025: 0.571 / 0.343 / 0.086) is reported only (cli/turbo-t1.ts:94-102). It enters the model once, as the owner rate: owner starts ÷ income-qualified households (tools/turbo_owner_rate.py:65-70), applied only to `new_sf_owner` (1-unit). ADU, 2-4 and 5+ options are mapped to the rental investor (options.ts:24-27). It is not used as a share of deciders |
| 4 | Correlated revenue and cost | **CONFIRMED** | Every parameter draws from its own stream (model/src/params.ts:31-43), so rent and value ratios are independent of hard-cost, land and fee draws, in T1 and in production alike. Allegheny fourplex: corr(log NOI, log total cost) = 0.11 across 400 draws, a residue of shared terms. The spread of log R is 0.111; at an illustrative correlation of 0.5 it would be 0.083 |
| 5 | Vintage of constants | **CONFIRMED** (T3/T3b layer) | At every origin from 2012 to 2021, and in the retrocast arms (Minneapolis 2018, Austin 2022), the layer reads: the owner rate from SOC 2023-2025 and the 2025 Treasury (owner_rate.json, via cli/turbo-t3b.ts:113); FHFA land version 4.0 (June 2024; first published 2019), scaled back by HPI (turbo-t3b.ts:97-101); T1 premiums from sources dated 2015-2026; and fees_pooled.json. T3b's retrocast arms apply no refit overlay (turbo-t3b.ts:242-266). Production retrocasts do apply overlays (for example, Minneapolis replaces 9 ids). A full production audit belongs to P4 |
| 6 | Land accounting by case | **PARTLY CONFIRMED** | A teardown buys the improved home: county median value (× 0.8 if built before 1950) plus demolition (options.ts:125-128, 182). An owner's ADU buys no land (options.ts:227; benchmarks.ts:358). A vacant lot is FHFA land (single-family land) × lot size. An assembled site is home price × lots × 1.3. Production missing middle buys 0.8 × median value (benchmarks.ts:656). Confirmed part (fix 13): FHFA land describes land under single-family homes only, yet it prices vacant lots for the 2-4 and 5+ options too, which the spec names (options.ts:126). Also, an occupied lot's price ignores lot size. Teardown, owner ADU and assembly accounting are ruled out |
| 7 | Permit valuation as hard cost | **7a CONFIRMED** (valuation scaler). **7b RULED OUT** (elevator) | 7a: valuation is treated as cost, with one common multiplier per draw (`t1_hard_cost_vs_valuation`, shared by all types and counties: t1-inputs.ts:118, options.ts:184-185), and there is no jurisdiction, type or vintage bias term. Production missing middle scales Portland's 2-4 hard cost by the county ÷ Portland **1-unit** valuation (run.ts:1001; benchmarks.ts:656). For Minneapolis that ratio is 1.51 (Hennepin $387,867 vs Multnomah $256,392 per 1-unit home), against Hennepin's own 3-4 valuation of $214,049 per home. No IBC, sprinkler or accessibility step is added on top of the 3-4 valuation, so those are not double counted. 7b: the $7,500 elevator cost for 20+ is added deliberately, beyond the 5+ average, as a documented judgment (turbo/assumptions/t1_judgment.yaml:215-222). It is not a double count |
| 8 | Revenue matches the product | **CONFIRMED** | 2-4 rent = the ACS median gross rent of the whole existing stock × 1.0 (judgment; options.ts:230-233). Production missing middle uses × 1.15. For-sale value = the ACS median value of homes built 2020 or later (owner-reported, all new homes), which is closer to the product. Rent is in 2020-2024 ACS dollars; hard cost is in 2023-2025 BPS dollars (stated in T1's `not_in_t1`). PA fourplexes would need 1.7-3.3× (median 2.36×) the county median rent to clear H |
| 9 | Uptake double filtering | **CONFIRMED** (owner channel; small absorption analogue). **RULED OUT** for the ADU and missing-middle rates | ADU uptake is permits ÷ Σ(P_pencil × homes × value factor) (benchmarks.ts:295, 435). Missing-middle uptake is rate ÷ 1,000 ÷ u ÷ anchor (benchmarks.ts:676). Both undo the pencil share at the reference. The owner rate, however, is realised starts ÷ able households, and is then gated twice more: a binary "value beats cost on some vacant lot" (options.ts:262-265) and the flow of vacant lots offered and not built on (cli/turbo-t2.ts:145). Results: Allegheny 0 owner homes (value < cost); Dauphin raw 136 cut to 23; Minneapolis the full 445, from a margin of 0.008. Separately, Portland's own absorption (0.918 on current data) is not divided out before the county's absorption multiplies the borrowed rate (benchmarks.ts:689) |
| 10 | Reality check (2-4 clears somewhere) | **CONFIRMED failure** | In none of the 35 PA counties with 2-4 permits in 2023-2025 does a duplex or fourplex clear H on any lot cell, at the central draw or in any of 400 draws. The same holds at the Minneapolis (2018) and Austin (2022) origins, best margins −1.01 and −0.22. Drivers: rent base, hurdle level and missing tenure paths (§4) |

---

## 2. Allegheny cash flows (item 2), central draw, 10-year Treasury 4.29% (2025)

**New single-family home for sale, vacant lot with room (10,910 sq ft).** Months: 2.5 approval (rounded to 3 in the schedule), 9 construction, 3 sale.

| Line | Amount | Timing in the model |
|---|---|---|
| Land (FHFA $3.71/sq ft) | $40,474 | month 0 |
| Hard cost (BPS 1-unit valuation, shrunk to the state) | $336,277 | 9 equal draws, months 3-11 |
| Soft cost (21.5%) | $72,300 | with hard cost |
| Fees (pooled, z = 0) | $5,146 | with hard cost |
| Approval carry on land at 7.29% for 2.5 months | $615 | cost line |
| Construction interest: half the balance at 7.29% for 9 months | $11,315 | cost line |
| **Total cost** | **$466,128** | |
| Sale (ACS median value, built 2020+) | $483,200 | month 15 |

- Modelled R = (483,200 − 466,128) ÷ 466,128 ÷ 1.208 yr = **3.0%/yr**. H = 4.29% + 0.75 × 0 + 4.5% = **8.8%**. Margin m = **−1.07**.
- Before interest: profit $29,003 on $454,197 = 6.4%, ÷ 1.208 yr = **5.3%/yr**.
- Unlevered monthly IRR of the flows above, with no interest lines: **9.0%/yr**, so m = ln(9.0 / 8.8) = **+0.02**.
- Why the gap: the model divides by every dollar for the whole 14.5 months, but only the land is out for that long; construction money is out for 4-12 months. It also charges 7.29% interest on the debt-funded half and then requires the Treasury again inside H. That is one financing cost counted twice: once as interest, once as opportunity cost.
- Same check elsewhere: Dauphin new home m = 0.50 modelled vs 1.19 as an IRR. Minneapolis m = −1.68 vs −0.38. Austin is negative either way (value $461,300 is below cost).

**Fourplex rental, vacant lot with room.** Costs: land $40,474; hard $620,754 (BPS 3-4 valuation, $155,188 per home); parking 6 spaces $60,000; soft $146,362; fees $20,586; approval carry $615; construction interest $30,912. Total **$919,703**, or $229,926 per home.
- NOI: $35,789 = 4 × $1,153 × 12 × (1 − 0.32), × 0.95 for the property-tax excess capitalised at H.
- Yield on cost: R = **3.9%** (4.0% before interest). H = 4.29% + 4.75% = **9.04%** (yield basis, per TURBO-T1-RANGES P4). m = **−0.84**.
- An unlevered IRR with a 10-year hold and sale at a cap rate of H gives **−2.0%/yr**. The rental R and H are on one basis, and only construction interest is capitalised, which is standard for a development yield. The rental side is consistent; the defect is in the for-sale side and in comparing across the two (fix 2).
- Teardown variant (pre-1950 lot): buys a $182,080 home and pays $25,000 demolition. Total $1,088,460, R = 3.3%, m = −1.01.

**Owner-commissioned home** (vacant lot with room): value ÷ cost − 1 = −6.7%, no hurdle. So in Allegheny the owner channel is zero in this draw (item 9).

---

## 3. Traces

Notation: m = ln(R / H). Shares come from the nested logit at the T2 centres (s = 0.2, λ = 0.75, sub-nest ratio 0.75). "By right" means unknown zoning status is treated as category 3; "relief" means it is out of the choice set.

### 3.1 Allegheny (42003), origin 2025, T = 4.29%

**A. T1/T2 layer**

| Step | Values |
|---|---|
| Eligibility | 373,731 single-family lots; room share 0.861; pre-1950 share 0.368; vacant lots 5% of lots. Turnover is 2% a year for occupied lots and 10% for vacant, giving **9,343 lots deciding a year** |
| Costs | BPS valuation per home (shrunk): 1-unit $336,277; 2 units $162,951; 3-4 $155,188; 5+ $95,355. Land $3.71/sq ft. Fee $5,146 |
| Revenue | Median gross rent $1,153; new-home value $483,200; median value $227,600 |
| Hurdle | H = 8.79% (sale), 9.04% (2-4 rent), 8.29% (20+) |
| Margins (best per cell) | Small vacant lot: new home −0.08, fourplex −0.81. Room vacant lot: new home −1.07, fourplex −0.84. Occupied lots: ADU −0.59, fourplex −1.01 to −1.05. No feasible build option has m > 0 on any cell |
| Choice (by right) | Room vacant lot: do nothing 0.982, fourplex 0.012. Occupied with room: ADU 0.036. Small vacant lot: new home 0.399 |
| Units a year before caps (by right / relief) | 1-unit 107 / 115; 2 units 16 / 0; 3-4 **157** / 0; ADU 234 / 7. Owner channel 0 (value < cost) |
| Caps | Demand cap 1,605 (recent 1-4 mean 1,338 × 1.2). Capacity cap 1,747. Neither binds |
| Recent BPS (2023-2025 mean) | 1-unit 1,316; 2 units 8; 3-4 13; 5+ 2,043 |
| T3b anchor (diagnostic) | The constants needed to reproduce history: α(1-unit) = **4.89**, which adds 0.98 to every single-family margin; α(2) = 0.65; α(3-4) = −0.46 |
| Timing | +1 point on the Treasury, constants held: 1-unit 1,316 → 922 (−0.36 log), the strong rate response the diagnosis found |
| Substitution | None. Net homes subtract a replaced home (choice.ts:125-129) |
| Aggregation | County sum. Unconstrained by right, the layer gives 12× the county's recent 3-4 units |

**B. Production missing middle (benchmark, 4 units, Portland anchor)**

| Step | Values |
|---|---|
| Eligibility | 404,512 lots (parcel count) × room 0.737 ÷ Portland 0.88 × single-family-only 0.758 (borrowed, low confidence), giving **256,794** |
| Baseline | Recent 3,381 homes a year; five-year baseline p50 16,736 (all types) |
| Costs | $231,000 × (1-unit valuation $328,220 ÷ Portland $300,200 = 1.093) per home. Land 0.8 × $227,600. Parking 6 × $10,000. Fee $5,146. Total **$1,563,223** |
| Revenue | $1,153 × 1.15 per home; NOI $40,836 |
| Hurdle | Yield on cost **2.61%** vs required 7.79% (absolute P_pencil 0.028). Portland 3.60% |
| Pencil share | Portland anchor 0.05, shifted by ln(2.61 / 3.60) / σ 0.57, gives **0.0136** |
| Uptake | 2 per 1,000 lots ÷ 4 ÷ 0.05 = 0.010 per penciling lot a year |
| Timing | 3-year linear ramp |
| Absorption | 0.863 (vacancy 3.1%, jobs −0.94%/yr). Portland's own absorption is 0.918 and is not divided out |
| Capacity | Fixed at 1 (benchmarks.ts:689) |
| Substitution | 5% |
| Result | Net 29, 57, 86, 86, 86 a year: **345** over five years (production p50 383), gross **484** |

### 3.2 Dauphin (42043), origin 2025: the PA county with recent 3-4 unit buildings

**A. T1/T2 layer**
- 63,327 lots; room share 0.929; 1,583 lots deciding a year.
- Costs per home: 1-unit $273,800; 2 units $137,813; 3-4 $160,229. Rent $1,217; new-home value $463,900; fee $12,556.
- Margins: new home **+0.92** (small vacant lot) and +0.50 (room vacant lot). Duplex −0.69, fourplex −0.80 (vacant lots); occupied lots −1.0 or below.
- Owner channel: value beats cost (m 0.13, 0.06). Raw 136 homes a year, cut to **23** by the vacant-lot limit.
- By right: 1-unit 341, 2 units 1.1, 3-4 7.5, ADU 25. Scaled ×0.876 by the capacity cap (327).
- Recent BPS: 1-unit 288, 2 units 2.7, **3-4 29.3**, 5+ 200.
- T3b anchor: α(1-unit) = −2.71 (the owner channel is held at 136 in the anchor); α(3-4) = +0.08. +1 point on the Treasury: 3-4 units 29.3 → 20.1.

**B. Production missing middle.**
- Lots: 61,761 × 0.936 ÷ 0.88 × 0.72, giving 47,298.
- Cost scaler 0.79; total $1,245,832; yield on cost 3.53%; pencil share 0.0465; absorption 1.
- Result: **251** net over five years (production p50 197).

### 3.3 Minneapolis retrocast (Hennepin 27053, as of 2019-11-07, origin 2018, T = 2.91%; 2-4 homes built 2020-2024: 266)

**A. T1/T2 layer (diagnostic, no overlay, as T3b runs it)**
- 284,090 lots; room share 0.89; 7,102 lots deciding a year.
- Costs per home: 1-unit $388,374; 2 units $204,014; 3-4 $214,049. Rent $1,031 (ACS 2013-2017). FHFA land scaled by HPI 2018 ÷ 2023.
- Margins: new home +0.33 (small vacant lot), −1.68 (room vacant lot). Duplex/fourplex −1.01 to −1.37 on every cell.
- Owner channel: **445 a year**, gated on by m = 0.008 on small vacant lots.
- By right: 1-unit 577, 2 units 9.6, 3-4 35, ADU 52.
- T3b anchor: α(1-unit) = 6.23, α(2) = 2.05, α(3-4) = 1.62. Every type needs a large positive constant.

**B. Production missing middle (refit overlay, 3 units).**
- Lots: 301,763 × 0.842 ÷ 0.874 × 0.624, giving 181,406.
- Hard cost $230,000 × **1.51**. Rent $1,031 × 1.15. Yield on cost **1.77%** vs Portland 2.59%. Pencil share 0.0032. Uptake 0.027.
- Result: net 102, gross 161 for the county at the central draw. The production median is far higher (county p50 420; city gross p50 177; with-reform city p50 369) because the overlay ranges are wide and skewed (rate 1-12 per 1,000; anchor 0.01-0.20).
- City = county × 0.277, the city's share of the county's detached homes.

### 3.4 Austin retrocast (Travis 48453, as of 2023-12-06, origin 2022, T = 2.95%; 2-4 homes 2024-2025: 507)

**A. T1/T2 layer**
- 288,477 lots; room share 0.946; pre-1950 share 0.04; 7,212 lots deciding a year.
- Costs per home: 1-unit $259,203; 2 units $89,129; 3-4 $170,975. Rent $1,422; land $12/sq ft; fee $15,991.
- Margins: new home +0.76 (small vacant lot). No margin on the room vacant lot (R < 0). Duplex −0.22 (small vacant lot), −0.47 (room vacant lot). ADU **+0.05** on occupied lots with room.
- By right: 1-unit 963, 2 units 227, 3-4 55, ADU **3,061** a year. Owner channel 885.
- The T3b anchor **does not converge**: α(1-unit) = 28 and the maximum is 7,090 1-unit homes a year, against a target of 9,048. Greenfield subdivisions are not in a lot inventory of 5% vacant lots plus 2% turnover (fix 12).

**B. Production missing middle (refit, 3 units).**
- Lots: 286,515 × 0.952 ÷ 0.878 × 0.648, giving 201,310.
- Scaler 0.93; yield on cost 2.48% vs Portland 2.56%; pencil share 0.0415; uptake 0.033.
- Result: net **1,847** over five years (production p50 1,775). City 2024-2025 with-reform p50 947, against 507 built.

---

## 4. Item 10 in detail: why 2-4 never clears

The test: in every PA county with 2-4 permits in 2023-2025 (35 counties, not locked), take the best duplex or fourplex margin over the six lot cells.
- **At the central draw: 0 of 35 clear. In any of 400 draws: 0.** Median best margin −0.87; best −0.49 (Montgomery).
- Fourplex rent needed to clear H on a vacant lot: a median **2.36×** the county's median gross rent (range 1.71-3.33).

One input moved at a time; counties that clear (of 35):

| Move (illustrative, not an estimate) | Counties that clear |
|---|---|
| Rent × 1.5 | 0 |
| 2-4 premium at its range minimum (3.0%) | 0 |
| No parking and no fees | 0 |
| Hard cost × 0.85 | 0 |
| Rent × 1.5 **and** premium 3.0% | 5 |
| Rent × 2 | 10 |

Drivers, in order:
1. **Revenue base** (item 8): the existing-stock median gross rent, in older dollars.
2. **Hurdle level**: a 9.04% yield on cost, with the 2-4 premium anchored on the 20+ study plus 0.75.
3. **Missing tenure paths**: fourplexes are modelled only as investor rentals. There is no owner-occupant (lives in one unit, residential financing), no for-sale small building or condominium, and no separate triplex.

Hard cost, parking and fees each matter less. Minneapolis (2018) and Austin (2022) fail the same way at their own origins. In production missing middle, the absolute P_pencil is also small (Allegheny 0.028, Hennepin 0.0001, Travis 0.003). The Portland anchor carries production because only the county-to-Portland ratio enters.

---

## 5. Other findings from the traces (not among the ten)

- **The anchor carries the economics.** T3b's constants must add 1-6 margin points (as s × α) to reproduce history (Allegheny 0.98, Minneapolis 1.25 on 1-unit homes). The levels the economics produce are far from observed choices. This is consistent with items 2, 8 and 10.
- **Cross-pool ranking.** options.ts:252 says margins are never ranked across builder types. Yet the T2 nests put for-sale and rental options in one nest (choice.ts:23-27), and the T4 winner ranks across all of them (gap.ts:39-44).
- **Production capacity is a no-op.** For ADU and missing middle it is fixed at 1 (benchmarks.ts:507, 689).
- **City allocation.** A city gets its county's increment by its share of detached homes (Minneapolis 0.277). That is not its share of the county's 2-4 activity (P2.7).

---

## 6. Fix list (none implemented)

| # | Fix | Item | Tag | Phase |
|---|---|---|---|---|
| 1 | One return definition: compute the for-sale R time-weighted (unlevered IRR or profit on average capital employed), with no debt interest, against the unlevered H. Or use levered R against an equity hurdle. Never mix the two. Restate the T4 waterfall on the new basis | 2 | model change (registered experiment) | P6 |
| 2a | Correct the options.ts:252 comment ("never rank across builder types") to match the choice.ts nests and the T4 winner as built | 2, §5 | bug fix (disclosed) | P6 |
| 2b | Stop ranking for-sale, rental and owner margins in one nest until they share a basis (fix 1) | 2, §5 | model change (registered experiment) | P6 |
| 3 | Owner channel: calibrate the owner rate under the same gates it is applied with, or drop the binary value-beats-cost gate and the vacant-lot cap. Make the gate smooth (no knife edge at m = 0) | 9 | model change (registered experiment) | P6 |
| 4 | Divide a borrowed reference rate (Portland missing middle, California ADU calibration) by the reference place's own absorption before the county's absorption applies (Allegheny missing middle would rise about 9%) | 9 | model change (registered experiment): no written uptake rule exists yet, and production moves about 9% | P2.2 |
| 5 | Shared, correlated market draws: one county-market factor that moves rent and value ratios with hard-cost and land draws (both funnels); correlation set from evidence, with a sensitivity | 4 | model change (registered experiment) | P6 (production ranges: registered experiment in the same round) |
| 6 | Origin-dated layer inputs: owner rate, FHFA land, T1 premiums, pooled fees and builder split from material published by each origin, or the origin labelled "revised-history diagnostic". Add a label-only note to the T3/T3b records saying their earlier origins used later-published inputs (verdicts unchanged) | 5 | bug fix (disclosed; golden diff: none, production untouched) | P4 |
| 7 | Permit valuation as a noisy measurement with jurisdiction, type and vintage bias. Production missing middle should scale with a 2-4 (or pooled multi-unit) valuation, not the 1-unit ratio | 7 | model change (registered experiment) | P6 (D-250: folded into P6, paired with matching product revenue, never cost alone; disclosed now as Model and Assumptions limit 46) |
| 8 | Elevator add-on for 20+: no correction needed (the code matches its documented judgment). Any change, such as splitting the 5+ valuation by building height, is a new judgment | 7b | model change (registered experiment) | P6 inputs |
| 9 | Product-specific revenue: new-unit rents for 2-4 (and ADU) and new-home prices by product, all in the same dollar year as costs | 8 | model change (registered experiment) | P6 (dollar-year alignment with P4) |
| 10 | Add tenure paths: owner-occupant 2-4 (residential financing, lives in one unit), a for-sale small building or condominium, a separate triplex, and a townhouse path. Make the reality check (§4) a gate before any P6 scoring | 10 | model change (registered experiment) | P6 (lending rules from P3) |
| 11 | Logit option-copy inflation: plan variants share one nest, with scale set so that adding a near-identical plan cannot raise entry (spec P6.4) | 1 | model change (registered experiment) | P6 |
| 12 | Lot inventory: greenfield and subdivision land for 1-unit homes (Austin's anchor cannot reach its own history) | §3.4 | model change (registered experiment) | P2.1 (shared site inventory), P6 |
| 13 | Land caveats: an occupied lot's price by lot size; land for 2-4 and 5+ on vacant lots not priced as single-family land | 6 | model change (registered experiment) | P6 (land by case) |
| 14 | Disclose that production's capacity limiter is fixed at 1 for ADU and missing middle; decide whether to wire the T2 capacity cap | §5 | disclosure now; any wiring a registered experiment | P2 |

**Bottom line.** The draws are shared across options, the teardown, ADU and assembly cases are priced correctly and the builder split stays in scope; FHFA single-family land is used beyond its scope for vacant multi-unit lots. The defects that matter are the for-sale return definition, which understates returns and counts financing twice, and the revenue base. Together with the missing tenure paths, they keep any 2-4 option from clearing the hurdle anywhere, even where such buildings are being built. The production missing-middle funnel survives only because its Portland anchor cancels the absolute levels.
