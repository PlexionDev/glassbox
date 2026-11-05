# P2-BRIDGE.md: the current-law bridge (P2.5): design note and P7 adequacy

**Status (2026-10-22, D-268, E-180): design and adequacy check only. Not registered, not scored; no production number, golden or brief changes.** The P7 evidence-adequacy check for the bridge's own gate says a PASS is impossible (`pass_possible` false: 7 held-out reform episodes of the 8 required). Under Paul's ruling of 2026-10-22 (D-267) the bridge is therefore not registered. Unless Paul rules otherwise by the evening of Oct 27, it becomes disclosed future work at the hard stop (Oct 28, 11:59 PM ET).

Spec: docs/MODEL-V2-SPEC.md §P2 item 5. "Three objects: historical anchor; current-law forecast including enacted laws still rolling out at the forecast date; proposed-law forecast. Bill effect = proposed minus current law. Validate the bridge separately."

**Files.**
- This note.
- `validation/p2_bridge/adequacy_draft.json`: the gate as it would be registered, with the stored adequacy result. It is a draft, not a registration, so the protocol scan does not treat it as one.

**What was read.**
- Code and assumption files: model/src/baseline.ts, model/src/benchmarks.ts, cli/run.ts, assumptions/baseline.yaml, assumptions/scenarios.yaml.
- Legal records: validation/statute_register.json, plus the P5 register v2 (episode ids, dates, status and post-year coverage only).
- Development data only: the New Hampshire live run file. New Hampshire is a tuning state and is not masked.
- Not read: any permit count of a held-out episode; masked-state outputs (WA, NC, MI, MT); sealed county-years; the locked set; Raleigh, Grand Rapids and Spokane. The adequacy counts come from which years are present in the permit file, never from a value.

## 1. Diagnosis: what production does today

1. **The current-law forecast is the historical anchor.**
   - model/src/baseline.ts takes each county's start level as log(mean + 1) of its last three data years (2023-2025), and the median is re-centred on that recent level (`anchor_weight` 1.0, E-105).
   - It applies a flat trend (`trend_damping` 0) and adds residual-bootstrap shocks with mean reversion. Rate and cost conditions are applied on top.
   - 2026 is an unreported bridge year, and 2027-2031 are reported.
   - An enacted law reaches this forecast only through what the counties' 2023-2025 permits already show.
2. **One state's current law is encoded, and only to net the bill increment.**
   - `ADU_CURRENT_LAW` (cli/run.ts, D-052) holds New Hampshire's ADU law: RSA 674:71-73, as amended by HB 577 (2025).
   - The ADU benchmark multiplies each county's increment by one minus the current-law share (`lawShare`, which covers owner occupancy and parking).
   - It reports "current law alone" beside the increment: about 350 ADUs over five years, 80% range 170-650 (live golden run outputs/golden/live/run_33.json, 2026-10-19). That figure is not added to the baseline.
   - The local tracker (W4, D-109) does the same for town-by-town ADU rules.
   - The federal LIHTC line (current law from 2026) is shown beside the permit totals, never inside them.
3. **What is missing.** These gaps are taken from code and legal records; no outcome was read.
   - **Laws effective at or after the anchor window are absent from current law.** Examples:
     - New Hampshire: HB 577's 2025 ADU amendments (named only in `ADU_CURRENT_LAW`, and used in the ADU share only; no statute register entry); from the statute register, SB 282 (2025) single stair and HB 631 (commercial-to-residential, effective 2026-07-01, secondary source only).
     - Maine: LD 997 (compliance from 2027-07-01) and LD 1829 (effective 2025-09-24, amended in 2026).
     - Kansas: SB 418 (2026).
   - **No partial credit for laws already ramping.** Where part of a law's ramp lies inside the 2023-2025 window, the anchor holds that part as if it were permanent, and the ramp's remainder is missing.
   - **Bill increments are measured over the anchor, not over current law.** Outside New Hampshire's ADU case, homes that current law will produce anyway are kept out of a bill's increment only by the judgment substitution shares (P2.3 mismatch list, item 3).
   - **Pennsylvania** is the showcase state. The statute register lists no enacted Pennsylvania zoning or permitting statute that is rolling out: HB 2186, SB 1346 and HB 2109 are bills, not law. The one in-force change it records, the historic preservation tax credit's cap (PA-HPTC-1971-XVIIH, fiscal years after 2024-06-30), feeds the office-conversion lever, not the permit baseline. So the bridge would not move the Pennsylvania headline figures.

## 2. Design (one mechanism everywhere, D-136)

**Objects.** For county c and year t, with paired draws throughout:
- **Historical anchor A(c,t):** today's baseline, unchanged.
- **Current-law forecast CL(c,t) = A(c,t) + Σ_ℓ R_ℓ(c,t)**, summed over the laws ℓ in force or enacted by the forecast date.
  - R_ℓ(c,t) = I_ℓ(c,t) − Ī_ℓ(c, W) is the part of law ℓ's ramp that the anchor does not already hold.
  - I_ℓ is law ℓ's increment from the production mechanism for its lever, using the same ramp, uptake, absorption and substitution.
  - Ī_ℓ(c, W) is its mean over the anchor's start-level window W (the last three data years). It is zero for a law effective after W.
  - A law whose ramp is mature inside W adds nothing.
- **Proposed-law forecast P(c,t) = CL(c,t) + Δ_bill(c,t | current law).** The bill's increment is computed on what current law leaves: the lots, shares and costs remaining once current law applies. This generalises New Hampshire's `lawShare`, and once P2.1 lands it uses the shared site inventory.
- **Bill effect = P − CL = Δ_bill(· | current law)**, draw by draw.

**Current-law register.**
- Enacted statutes only, each with a primary-text verdict of verified or corrected in the statute register: effective date, scope, and the lever it maps to.
- Secondary-only entries (such as NH HB 631) are listed but not applied.
- Building it is a legal-data task for each state: new records, not new data sources.

**Checks** (in make test once built):
- with no law rolling out, CL equals A exactly, draw by draw;
- a law fully inside W adds zero;
- P − CL is never negative for a bill that only widens what is allowed;
- the bill effect never includes a home that current law alone produces;
- counties sum to the state, and districts sum to the state;
- the same seed gives identical results.

## 3. Validation design and the P7 adequacy check

**Gate (scoreboard A, observed permits; gate `noninferiority`).**
- **Candidate:** CL. **Benchmark:** A.
- **Label:** historical forecast. Each held-out episode is forecast from origin = its reform year, with information available at (origin + 1)-06-30.
  - If realized Treasury yields after the origin were supplied, the label would become conditional hindcast for both arms, with that path listed. The counts do not change.
- **Vintage label:** revised-history diagnostic (P4: no origin is strict today).
- **Holdout:** whole reform episodes, the 7 eligible episodes of the frozen P5 register v2 (commit c7a8dc3e, D-264).
- **Tests:**
  - the reform-row test, where CL and A differ;
  - the five no-harm tests: county WIS, state WIS, county bias, county coverage, building mix.
- **Margins:** the D-211 caps (WIS 1% county, 3% state; bias 0.02; coverage 2 points).

**Adequacy (counts only; validation/p2_bridge/adequacy_draft.json):**

| Component | Have | Need | Can meet |
|---|---|---|---|
| Time series (origins 2000-2020, five-year) | 5 independent periods, 6 macro episodes, 47 states, 57,658 rows | 4, 3, 10, 200 | yes |
| Held-out reform episodes | 7 episodes, 7 states, 2 blocks, 3 macro episodes | 8, 5, 2, 2 | **no** |
| **pass_possible** | | | **false** |

**Alternatives considered and rejected.**
- **Gate on the all-years and building-mix rows only.** That gate is feasible, but CL and A are identical on every row without a rolling-out law, so a pass would come from dilution and would show nothing about the bridge.
- **Hold out the six tuning cases.** Rejected: they are development data forever (protocol §5).
- **Lower the minimum to 7.** Rejected by Paul in D-263.
- **Another register search.** D-264 allowed one expansion. Searching again until the count reaches 8 selects on the count.
- **Admit sealed episodes (`blind_test: "P9"`).** That would reach 8, but it spends the P9 blind test of the model freeze on a P2 repair, and sealed cases are never development or ordinary test data (protocol §11).

## 4. Consequence

- E-180 is not opened, because `pipeline.experiments prereg` would refuse a registration whose adequacy fails.
- Nothing is scored, and production is unchanged.
- At the hard stop the bridge becomes disclosed future work (D-267). The limit to disclose: the current-law figure is recent local history, and enacted laws still rolling out at the forecast date are not added, except New Hampshire's ADU law, which nets the ADU increment only.
- The design in §2 is the planned follow-up. It becomes testable only when the episode register reaches 8 eligible held-out episodes. Under protocol 2.3 (D-303) it holds 0 of 8: every candidate's post-reform years were inside a fitted baseline back-test window, so all are `seen`, and an outcome-blind search found no eighth (D-300).
