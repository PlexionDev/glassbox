# P2-CONTRACTS.md: uptake parameter contracts (P2.2) and target reconciliation (P2.3)

**Status (2026-10-21): documentation only.** No model number, production output, golden or experiment result changes. Paul's order (2026-10-21): "P2.2 and P2.3, documentation first ... list each mismatch found as a P2 or P6 model-change item, but don't change model numbers. If a reconciliation shows a pure defect (code not matching its own documentation), tag it as a bug fix and stop to ask me before applying it."

**Files.**
- `validation/p2/uptake_contracts.json`: one contract per uptake or participation parameter (P2.2).
- `validation/p2/target_reconciliation.json`: one reconciliation per scored retrocast and reform estimate (P2.3).
- `tools/p2_contracts_build.py` writes both; `tests/python/test_p2_contracts.py` (in `make test`) fails if a parameter matching the selection rule has no complete contract, if a contract names a parameter that does not exist, or if a case lacks any of the six dimensions or leaves a mismatch untagged.

**Data.** Assumption files and committed records only. No masked-state output, no sealed case file (Raleigh, Grand Rapids, Spokane), no locked or D-082 row; the California ADU county table is not opened.

## 1. P2.2: what a contract records

| Field | Meaning |
| --- | --- |
| numerator | what is counted, and from which source |
| denominator | the base it is divided by, or none for a share |
| exposure period | the years after the reform the rate was measured over |
| unit | the unit as the model applies it |
| legal scope | the law and places the evidence comes from, against where the model applies it |
| activity | gross (everything permitted under the law, including what would have happened anyway), caused-additional (the effect of the law), or a share that is not a rate |

**Selection rule.** A parameter is an uptake or participation parameter if it sets the rate or share of eligible sites, homes, households, parcels, projects or stock that act after a reform; the anchor share that pencils, which a borrowed rate is divided by; a transfer factor or variation term on such a rate; or the share of the activity already in the baseline (substitution). The test applies the rule through id patterns listed in the contracts file. **42 contracts** cover production, lever, retrocast-overlay and developer-choice-layer parameters, plus the two computed rates (the California ADU level and the pooled lot-split rate). A contract records where tuning overlays replace a production value with a rate of a different kind (missing middle).

**What the contracts show.** Most borrowed rates are **gross** counts: Portland's production middle-housing rate (whose window probably also holds about 3.5 pre-reform years), the California ADU level, the lot-split rate, the Florida commercial-land count and the city ADU priors. The Auckland transit-oriented share is a **caused-additional** estimate, and the Minneapolis and Portland overlay rate starts from a projection of net new units over a baseline, which is closer to caused-additional. Gross rates are turned into effects by a substitution share that is mostly judgment (the ADU share is derived from pre-reform permits), not by each place's own pre-reform activity.

## 2. P2.3: reconciliation

| Case | Unit | Stage | Period | Scope | Classification | Effect |
| --- | --- | --- | --- | --- | --- | --- |
| Minneapolis 2040 | match | match | match | **mismatch** (P2) | **mismatch** (P2) | **mismatch** (P2) |
| Portland RIP | match | match | match | **mismatch** (P2) | **mismatch** (P2) | **mismatch** (P2) |
| Austin HOME | match | match | **mismatch** (disclosed) | **mismatch** (P2) | **mismatch** (P2) | **mismatch** (P2) |
| California ADUs | match | match | match | **mismatch** (disclosed) | **mismatch** (P2) | match |
| New Hampshire ADUs | match | match | match | **mismatch** (P2) | **mismatch** (disclosed) | match |
| Houston lot size | match | match | match | **mismatch** (P2) | match | match |
| Maryland missing middle (judge sweep D1, about 14x; Virginia, Delaware and West Virginia alike) | **mismatch** (disclosed) | match | match | **mismatch** (P6) | **mismatch** (P2) | **mismatch** (disclosed) |

Every city case shares its county's increment by the city's share of the county's detached homes, not by its share of the county's activity (P2.7). The Pennsylvania bill estimates have no observed target; they rest on the parameters whose contracts are in section 1.

**Reconciled explanation of the overshoots (MODEL-V2-SPEC P2, done-when).**
- **The scored city runs use overlay rates, not production's.** Minneapolis and Portland use a judgment mode of 4 homes per 1,000 lots a year below Johnson Economics' 2018 projection for Portland (about 10); Austin uses Portland's year-one middle count converted to a mature rate (mode 5). Production's rate (2) comes from Portland's 2025 report. So the retrocasts test the overlays' rates.
- **Classification.** All three cases score BPS units in new 2-4 unit buildings. The reforms' common forms (attached houses and three detached homes on one lot, which Census counts as 1-unit; house plus ADUs; conversions and additions, outside the permit universe; sixplexes, counted as 5+) are not in the target, while the model counts every home in its middle projects.
- **Portland.** Both parts run high: the increment (median 1,259) alone is about four times the outcome (315), and the no-reform city 2-4 level (median 707) is also above it.
- **Austin.** Much HOME activity was already legal on SF-3 lots (duplexes), so the gross increment overstates the effect.
- **Maryland.** Portland's rate per single-family lot applies with nothing tied to the state's own 2-4 record, against a comparator of gross units in 2-4 unit buildings; townhouses, common in Maryland, are 1-unit in Census, so part of the ratio is definitional and part is the borrowed rate.

## 3. Mismatch list (no numbers changed)

| # | Item | Source | Tag |
| --- | --- | --- | --- |
| 1 | Bridge Portland's middle-housing categories (attached houses, cottage clusters, sixplexes) to Census structure types; a bridge, not a refit to the 2-4 measure (E-074, D-113 held that refit as a validity deviation) | mm_portland_rate_per_1000; city cases | P2 model change |
| 2 | Portland's production rate probably averages pre- and post-reform years; separate them | mm_portland_rate_per_1000 | P2 model change |
| 3 | Gross borrowed rates are treated as caused-additional less a judgment substitution; take substitution from each place's pre-reform activity on the same lots (and do not subtract it again from a rate already net of a baseline, Minneapolis and Portland overlays) | missing middle, lot size, commercial land; Minneapolis effect | P2 model change |
| 4 | Divide a borrowed rate by the reference place's own absorption (P1 fix 4): Portland, the California ADU calibration, Florida | mm rate, ADU level, cbr_fl_units_started | P2 model change |
| 5 | A newly legal product needs an entry hazard tied to local evidence, not a borrowed per-lot rate (Maryland, Virginia, Delaware, West Virginia) | mm_portland_rate_per_1000; Maryland | P6 model change |
| 6 | California's 2020 ADU laws are broader than the benchmark; HCD counts include conversions outside the Census new-construction ledger (P2.4) | California ADU level; California case | P2 model change |
| 7 | City and town shares use detached homes, not each place's share of the activity (P2.7) | every city case | P2 model change |
| 8 | Lot-split counts mix stages (first-year SB 9 applications, Houston splits) and exposure bases | pooled split rate | P2 model change |
| 9 | Florida's count is homes under construction (starts), applied as permits | cbr_fl_units_started | P2 model change |
| 10 | Houston's reference rate is a judgment, not a measured count | ls_reference_rate_per_1000 | P2 model change |
| 11 | The anchor share that pencils and uptake are not separately identified; "potential projects" has no count | mm_share_penciling_portland, share_penciling_now | P6 model change |
| 12 | Detached-only level over a base of every penciling lot | California ADU level | P6 model change |
| 13 | Auckland's citywide share applied to station-area stock, anchored to a Maryland market | TOD | P6 model change |
| 14 | City ADU priors convert a year-3 reading to a mature rate through the model's own ramp | ADU retrocast priors | P6 model change |
| 15 | Owner channel: a realised rate gated twice more, starts compared with permits; no greenfield inventory beside the turnover shares | t1_owner_want_rate, t2_turnover_* | P6 model change |
| 16 | ADU calibration base (detached homes) differs from the base counties apply it to (lots with room); D-252 | California ADU level | P2 model change |
| 17 | Parking requirement by building type: production prices one requirement per home for every building size, so ordinance rules that differ by type (Grand Rapids: 2.0 two-family, 1.5 multiple-family) cannot be applied; its own registered experiment (D-257) | parking_spaces_required_per_unit; Grand Rapids fresh case | P2 model change |
| 18 | Two of five years scored (Austin); towns stand in for lots (New Hampshire owner rule); all-type target (New Hampshire); reporting coverage not checked (California); comparator counts gross 2-4 units only (Maryland); overlay rates differ in kind from production's | cases and contracts | disclosure only |

**Bug fix candidate, resolved by D-252 (Paul, 2026-10-21).** The ADU calibration measures California's level per single-family detached home but counties apply it to lots with room (`lotsWithRoom`), while the model/src/benchmarks.ts header said both used detached homes. The comment now describes the code; the mismatch is disclosed as Model and Assumptions limit 47 (today's ADU state totals likely low, about 3%); the code fix is a P2 model change, to be registered as an experiment when scheduled.

**Checked and consistent:** missing-middle uptake (rate ÷ 1,000 ÷ homes per project ÷ anchor, as mm_share_penciling_portland's rationale states), the commercial-land rate (homes started ÷ ramp sum ÷ parcels, as cbr_fl_years_observed states) and the lot-split units (as split_rate_evidence.json states).
