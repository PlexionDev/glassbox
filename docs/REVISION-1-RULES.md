# REVISION-1-RULES.md: three missing-middle fixes as general rules (revision candidate 1, D-286)

**Status (2026-10-24, amended after Paul's rulings): defaults approved with one change; rule (d) added; one value still open (section 0).** Rules written down before any revised result. Branch `stageR/revision1`, cut from `model-freeze-3` (1910a9b3). Nothing here changes production, phase3/cross-validation, model-freeze-3, its tag, the freeze branch, or any registered score or record. No revised forecast or score has been computed. No new data was downloaded. Nothing is adopted or merged until Paul decides.

**Paul's request (2026-10-24), verbatim:** "Build a revision candidate on a separate branch; don't change production, freeze-3, its tag, or any registered score. ... 1. Before computing any revised result, write down the fixes as general rules applied the same way everywhere, recorded under a new decision number: (a) rebase the missing-middle uptake rate on Census permit counts rather than city records, using Portland's Census-basis figures; (b) compute eligible lots from each place's ordinance coverage rather than counting every detached lot, using documented rules; (c) handle unit caps so a cap reduces homes per project rather than multiplying projects per lot. Show me any judgment call these need before applying them. 2. Then report the revision's accuracy ... 3. Give me a plain summary table ... Nothing is adopted or merged until I decide."

## 0. Paul's rulings (2026-10-24) and what they settle

**Paul (2026-10-24), verbatim:** "Approve the revision defaults as proposed in docs/REVISION-1-RULES.md, with one change: #7, conditional-use zones are not counted as covered by right; treat them under the relief-path rule (low, evidence-based odds), not as fully eligible. 2. Approve using Portland's Census building counts and the Census county-subdivision bulk download for HB 2185's tiers, through the source guard. 3. Oregon and New Hampshire: disclose now, and test the flat-prior fallback in this revision. Then compute and report the revision's accuracy as specified: Raleigh and Grand Rapids labeled "not blind," tuning retrocasts on a Census basis, the seven register episodes, the no-harm checks, PA and NH effects, and the plain summary table with your honest read of how much could be fitting to known answers."

**What this settles.**
- Every default in section 5 is approved (J-1 to J-9 and J-11 to J-16), except conditional use. Paul's "#7" is the seventh item in the reply he ruled on, conditional use (J-10 in the table).
- **J-10, as ruled.** A zone the reform reaches only through a conditional or special use is not covered by right. Its lots enter E_c at relief-path odds: S_c counts them × p_relief, where p_relief is set from documented evidence and stated with its source, as D-242 requires for the developer-choice layer.
- **J-11 and J-13.** Approved: Portland's BPS building counts for H_src; the Census county-subdivision bulk tables for HB 2185's tiers, fetched through pipeline.http, the source guard and the release archive.
- **Rule (d)** is added (section 4a).

**Still open: the relief-path odds (no value picked).** No evidence source for conditional-use or special-use approval odds is in the repository under cleared terms:
- docs/TURBO-T0-DESIGN.md §5: "no published approval rate by relief type with open, automatable data was found and verified";
- turbo/assumptions/t2_zoning_status.json: category 2 odds "from evidence only; none found yet";
- `local_adu_partial_credit` (0.35, uniform 0.1–0.6) is judgment ("No study measures these shares") and concerns ADUs after a hearing, not approval odds.

So p_relief is not set. **Paul (2026-10-24), verbatim:** "Bloomington: bound it. Compute everything else now and show Bloomington at relief odds 0 and 1, labelled not scored." Bloomington is therefore reported at p_relief = 0 and 1 as a bound, not scored. Among the cases this revision reports, it matters only for **Bloomington 2021** (register v2: duplexes a conditional use in R1–R3). It does not move the others:
- Grand Rapids' blind reading already left Special Land Use out;
- Raleigh's conditional zoning is rezoning conditions, already inside its reading;
- Portland, Minneapolis, Austin and HB 2185 work by right.

**Disclosure (Oregon and New Hampshire ADU evidence).** In production, the ADU transfer factor outside California is fitted on Oregon city and New Hampshire town ADU counts (validation/adu_transfer.json cells; D-051, D-065, D-137). Those counts were compiled by hand from government reports. Their terms of use were never confirmed. No source URL is recorded, and a third party cannot rebuild them. The prior's range (0.25–1.2, widened "to cover every observed cell", E-022) and its centre (D-051) were also set from those cells. Rule (d) tests dropping the cells. Production is unchanged.

**What was read.** The private diagnosis of E-182 and E-183 with its addendum (outside the repository); docs/P2-CONTRACTS.md; validation/p2/uptake_contracts.json and target_reconciliation.json (P2.3); assumptions/scenarios.yaml (missing middle); model/src/benchmarks.ts (`runMissingMiddleBenchmark`); model/src/eligibility.ts (`zoningShare`); model/src/exclusions.ts; cli/run.ts (zoning shares, bill reach, place components); validation/evidence/k06_missing_middle.json; validation/zoning_siblings.json; the tuning overlays' `place_sf_only_share` entries; the HB 2185 definition; D-045, D-251, D-253, D-255, D-257, D-261, D-264, D-265, D-277 and D-281; the reform-episode register v2 (validation/p5/reform_episode_register_v2.json on stageV/p5, D-264); docs/VALIDATION-PROTOCOL-V2.md. Counts used below are parameter inputs, or outcome counts the diagnosis already reports. No other outcome was read; no sealed case file was opened; no WA, NC, MI or MT production output was read (D-157).

## 1. Where the rules apply

The same three rules, with the same parameter values, apply in every run that uses the missing-middle benchmark:

| Run | How each rule enters |
| --- | --- |
| Production states (Pennsylvania, New Hampshire, every other state's what-if) | (a) one rate; (b) the bill's coverage and each county's one-home-only share; (c) the bill's cap |
| Tuning retrocasts (Portland, Minneapolis, Austin) | (a) the same rate (not an overlay rate: see J-12); (b) each city's ordinance zone list; (c) each case's cap |
| Scored fresh cases (Raleigh E-182, Grand Rapids E-183) | as above, from each case's ordinance and its blind reading; results are diagnostics, not held-out tests (section 6) |
| Register v2 missing-middle episode (Bloomington 2021) and any later fresh case (sealed cases included, never opened here) | as above, from the episode's own ordinance text, read before any outcome |

There are no place-specific exceptions (D-136). Places differ only through documented inputs: the reform's text, the zoning in force at the origin, and lot counts.

## 2. Rule (a): the uptake rate on a Census BPS basis

**What changes.** The rate now counts what the score counts: units in new 2–4 unit buildings in the Census Building Permits Survey (BPS units_2 + units_34). Portland's city-record count (attached houses, plexes, sixplexes and cottage clusters) is no longer the numerator.

**Formula.**

R_BPS = 1000 × ( Σ_{y in Y} U_y ) ÷ ( |Y| × L )

| Term | Definition | Default (see the judgment call) |
| --- | --- | --- |
| U_y | units_2 + units_34 for the City of Portland (place 4159000) in the BPS annual place file for year y | data/raw/census_bps_place_national/we{y}a.txt |
| Y | the base years | 2022–2025, the four full calendar years after RIP1 took effect (August 2021), including RIP2 (July 2022) (J-1) |
| L | Portland lots the reform reached, the same definition rule (b) uses everywhere | 123,479 lots in R7, R5 and R2.5 outside the 'z' overlay (RIP As-Amended Draft staff report, July 2020; validation/retrocasts/portland_rip_2020/overlay.yaml) (J-3) |
| Unit | BPS units in new 2–4 unit buildings per 1,000 covered lots per year | |
| Period | annual average over Y, used as the mature rate reached after `mm_ramp_years` (as now) | (J-5) |
| Activity | gross: every 2–4 unit permitted, including what would have been built anyway (as now) | (J-2) |

**Candidate parameter values** (arithmetic on the diagnosis's Portland BPS 2–4 counts, 97, 49, 70, 65 and 34 for 2021–2025; not forecasts):

| Base years | Mean units a year | L = 123,479 | L = 132,554 | L = 148,000 |
| --- | --- | --- | --- | --- |
| 2022–2025 (default) | 54.5 | **0.44** | 0.41 | 0.37 |
| 2022–2024 | 61.3 | 0.50 | 0.46 | 0.41 |
| 2021–2025 | 63.0 | 0.51 | 0.48 | 0.43 |

Production's rate today is 2 (triangular 1–4). Every candidate is about a quarter of it.

**Range.** The triangular shape keeps its current proportions: minimum 0.5 × R_BPS, mode R_BPS, maximum 2 × R_BPS (today 1, 2, 4) (J-6).

**How it plugs into the P2.2 contract** (validation/p2/uptake_contracts.json, `mm_portland_rate_per_1000`). Together with rule (c):

- numerator: units in new 2–4 unit buildings, Census BPS place file, City of Portland, years Y;
- denominator: Portland lots the reform reached (L);
- exposure period: the years Y after RIP1;
- unit: BPS 2–4 units per 1,000 covered lots per year (model: mature rate, reached after mm_ramp_years);
- legal scope: unchanged (Portland RIP, applied wherever the benchmark runs);
- activity: gross;
- applied as: projects per penciling lot per year = R_BPS ÷ 1000 ÷ H_src ÷ mm_share_penciling_portland (rule (c) gives H_src).

Of the contract's mismatches, the first (classification: city categories scored on BPS 2–4) is resolved. These remain: gross, not caused; a window that holds ramp years; Portland's own absorption not divided out; a borrowed rate without local history; the numerator is citywide, so it includes 2–4 buildings in multi-dwelling zones (J-4). The anchor `mm_share_penciling_portland` keeps its value (0.05, uniform 0.02–0.10). Its rationale is restated on the new basis: at Portland's own returns, anchor × uptake reproduces R_BPS ÷ H_src projects per 1,000 covered lots.

## 3. Rule (b): eligible lots from ordinance coverage

**What changes.** A county or place no longer counts every detached lot with room as eligible when nothing narrows it. Each place's eligible lots are the lots the reform actually reaches, measured by a fixed order of evidence.

**Formula** (county c, draw d; `lotsWithRoom` and `reach` as now):

E_c = lotsWithRoom(c) × S_c × reach_c

S_c = Σ_m w_m × C_m × Z_m

| Term | Definition |
| --- | --- |
| m | the jurisdictions in c that set zoning (the place itself for a city ordinance; municipalities for a state bill) |
| w_m | m's share of c's detached homes (ACS B25024_002, same vintage as the county table) |
| C_m | 1 if the reform's text reaches m, else 0 (a bill's municipal exclusions and population thresholds) |
| Z_m | the share of m's detached lots in **covered zones** at the forecast origin |

**Which zones count (covered zones).** A zone counts if, at the forecast origin, both hold:
1. only one home per lot is allowed by right there (an ADU aside), as D-045 defines one-home-only zoning;
2. the reform allows at least two homes per lot there, by right or by administrative approval.

Lots that already allowed the reform's smallest new form are left out (for example Austin's SF-3 lots, where duplexes were already legal; J-9). Zones the reform reaches only through a conditional or special use are not covered by right. Their lots count × p_relief, the relief-path odds from documented evidence (J-10 as ruled; the value is open, section 0).

**How coverage is measured** (the first available source is used, recorded with its basis):

| Order | Source | Measure | Where it exists today |
| --- | --- | --- | --- |
| 1 | Lot or parcel counts by zone, dated at or before the origin (assessor or parcel records joined to zoning, or counts printed in an official planning document) | count share: covered lots ÷ all detached lots (or houses by zone, where only houses are printed) | Portland (July 2020 staff report: 132,554 lots, 123,479 outside 'z'; houses by zone 116,975) |
| 2 | An open zoning layer with districts, classified by the covered-zone test | land-area share (D-045's measure; disclosed as likely above the lot share, because one-home-only districts have larger lots) | 9 Pennsylvania county layers and 3 New Hampshire town layers usable as siblings (validation/zoning_siblings.json) |
| 3 | A blind reading of the ordinance and pre-origin city documents, by a reviewer barred from outcomes, with P10, P50 and P90 | judgment share of detached lots | Raleigh 0.60 (0.40–0.80); Grand Rapids 0.15 (0.05–0.35); Minneapolis 0.50–0.75 (land-area proxies); Austin 0.40–0.90 |
| 4 | Same-state siblings (state runs only) | the siblings' median plus an observed hide-one error (D-045, D-057), as `zoningShare` does now | Pennsylvania, New Hampshire |
| 5 | Fallback (state runs only) | see below | every other state |

**A city or county ordinance always has a zone list** in its own text. If no source 1 or 2 exists, a source 3 reading is required before registration; the fallback is never used for an ordinance case.

**Fallback where no coverage data exists.** It applies only to Z_m in state runs: Pennsylvania and New Hampshire municipalities without their own layer use same-state siblings (order 4, as now); states with no usable layer use the fallback. **Default (J-7):** a pooled draw from every usable pre-reform one-home-only measurement in the repository (the 9 Pennsylvania counties and 3 New Hampshire towns marked `use_as_sibling`), with the D-057 hide-one errors, exactly as `zoningShare` borrows within a state. **Basis:** it is the only measured one-home-only share in the repository taken before a reform; the Washington and Oregon layers postdate their reforms and Rhode Island's districts rarely name housing types (D-045), so they stay out. The pooled Pennsylvania sibling shares run from 0.54 to 0.84. **Not used:** the Raleigh and Grand Rapids readings, because a fallback chosen from scored cases would be fitted on their results.

**Vintage.** Coverage is taken as of the forecast origin: the reform's text as adopted, and the zoning in force before it took effect. A source dated after the origin is used only if it describes the pre-reform zoning, and is then labelled revised-history (J-8). Production's origin is today, so today's layers apply there.

**Production Pennsylvania (HB 2185).** The bill reaches duplexes from 5,000 residents, triplexes from 10,000 and quadplexes from 20,000 (or denser districts) (bills/definitions/hb2185.json). Under rule (b), C_m = 0 below 5,000 residents. Under rule (c), the cap is 2, 3 or 4 by tier. Today the run applies the bill in every municipality at a cap of 4, a disclosed overstatement. The tiers need municipal data the repository does not hold (section 7, J-13).

## 4. Rule (c): unit caps lower homes per project

**What changes.** Today the code holds homes per lot fixed and divides by homes per project, so a 2-home cap doubles projects per lot (benchmarks.ts:678–679). Under the rule, projects per lot stay at the source's level and a cap lowers homes per project.

**Formula** (draw d, county c):

- u_d = round(`mm_units_per_project` draw), clamped to [middle_min_units, 6] (the uncapped project size);
- u_eff = min(u_d, cap_c), with cap_c = the reform's maximum homes per lot (`middle_max_units`), lot-weighted over zones or tiers where caps differ (J-14);
- P_src = R_BPS ÷ (1000 × H_src): projects per covered lot per year at Portland;
- uptake per penciling lot = min(1, P_src ÷ mm_share_penciling_portland);
- projects in year h = E_c × pPencil_c × uptake × ramp(h) × absorption × (1 − substitution), as `adoptionIncrement` does now;
- net new homes = projects × (u_eff − 1); gross units = projects × u_eff; the pro forma is priced at u_eff homes.

**H_src** is the source's homes per project, on the same basis as R_BPS. **Default (J-11):** Portland's BPS 2–4 units ÷ BPS 2–4 buildings (bldgs_2 + bldgs_34) over the same years Y, from the same place files. **Alternative:** 3.35, the city-record year-one figure (271 units on 81 lots, k06).

**What this does where no cap binds.** At Portland parity, homes per covered lot become R_BPS × u_eff ÷ H_src, no longer exactly R_BPS. Uncapped places move by u_eff ÷ H_src (about ×1.0 to 1.2 with H_src = 3.35, as the diagnosis addendum states for Pennsylvania and New Hampshire). This follows from "projects per lot stay at the source's level". The alternative that leaves uncapped places unchanged is J-12's second option.

**Per-year project quotas** (Bloomington's limit of 15 duplexes a year) are not unit caps. **Default (J-15):** projects in a year = min(projects from the formula, the quota × the covered share of the episode's area).

## 4a. Rule (d): the ADU transfer factor falls back to the flat prior

**What changes.** No out-of-state evidence cell is used. A cell without a recorded terms basis (source, version, access date, licence, automated acquisition; CLAUDE.md §1d) is not admissible. Today that excludes all four Oregon and New Hampshire cells. The Washington cell is already unused.

**Formula.** With no admissible cell, `pooledAduTransfer` (model/src/aduPool.ts) returns the prior for every non-California state and both county types. That prior is the flat factor `adu_transfer_factor_outside_ca`, triangular 0.25 / 0.65 / 1.2: log mean −0.398, log sd 0.296, geometric centre **0.67** for urban and not-urban counties alike (today the borrowed centres are 0.87 not urban and 0.46 urban). California is unchanged (reference). As-of runs already use no cell.

**Disclosed with it.** The prior is not independent of the excluded data. Its centre came from the transfer test (D-051), and its range was widened to cover every Oregon and New Hampshire cell (E-022). The two-type structure (E-021), the β upper bound (E-052) and the place-noise form (D-089) also leaned partly on those cells, and they stay. So rule (d) removes the cells' direct pull, not every trace of them.

## 5. Judgment calls for Paul (ruled 2026-10-24: defaults approved except J-10; see section 0)

| # | Call | Recommended default | Alternative |
| --- | --- | --- | --- |
| J-1 | Portland base years Y | 2022–2025 (four full post-RIP1 years; R_BPS 0.44 at the default L) | 2021–2025 (all five, 2021 partial: 0.51); 2022–2024 (the city report's window: 0.50) |
| J-2 | Gross or net of Portland's pre-reform 2–4 level | Gross (the contract's activity unchanged; substitution stays 0–10%) | Net of Portland's 2015–2019 BPS 2–4 mean. Portland's no-reform baseline median (707 over 2021–2025, P2-CONTRACTS) is above the outcome (315), so a net rate may be zero or negative |
| J-3 | Denominator L | 123,479 lots outside 'z' (the reach rule (b) applies everywhere) | 132,554 (all R7, R5, R2.5 lots); about 148,000 (all single-dwelling zones, k06) |
| J-4 | Numerator scope | Citywide BPS 2–4 units (BPS has no zone field); disclosed as upward, since it includes multi-dwelling zones | Scale by the city records' single-dwelling share (mixes the two bases again) |
| J-5 | Mature or ramp-period rate | Use the base-year mean as the mature rate (as now; it holds ramp years, so it leans low) | Convert through the model's ramp, as the Austin overlay did (higher) |
| J-6 | Range of R_BPS | Same proportions as today: triangular 0.5×, 1×, 2× | Minimum and maximum of the base years' annual rates |
| J-7 | Fallback where no coverage data exists (state runs) | Pooled draw from the 12 usable pre-reform layers (PA, NH) with D-057 errors | 1.0, as today (the two scored readings were 0.60 and 0.15); or refuse the scenario in such states |
| J-8 | Coverage vintage | Text and zoning as of the origin; later sources only if they describe pre-reform zoning, labelled revised-history | Today's zoning everywhere |
| J-9 | Lots that already allowed the reform's smallest new form | Left out (one-home-only definition, D-045) | Kept, counting the extra homes (Austin's tuning overlay keeps SF-3 lots today) |
| J-10 | Conditional or special use | **Ruled:** not covered by right; on the relief path at evidence-based odds (value open, section 0). Proposed was: covered | Left out, or by-right only |
| J-11 | H_src, the source's homes per project | Portland BPS 2–4 units ÷ BPS 2–4 buildings, years Y (same basis as R_BPS). This reads Portland's post-reform building counts, a tuning case: needs your approval | 3.35 (271 ÷ 81, city records, year one) |
| J-12 | Uncapped places, and the tuning overlays' own rates | Rule (c) as written: projects per lot fixed at P_src everywhere, so uncapped places move by u_eff ÷ H_src. The tuning retrocasts use R_BPS too, not their overlay rates, so every run uses one rate | Projects per lot = R_BPS ÷ (1000 × u_d): uncapped places unchanged, capped places × u_eff ÷ u_d. Overlays keep their rates (then the retrocasts do not test the revision) |
| J-13 | HB 2185's population tiers | Apply them (C_m and the 2, 3, 4 caps by municipality), after a Census download you approve (section 7) | Keep cap 4 everywhere and the disclosed overstatement until the data is approved |
| J-14 | Places whose caps differ by zone (Raleigh's R-10 3–4 unit channel, about 1.5% of lots) | Lot-weighted mix of caps where zone counts exist; else the case's pinned cap | Pinned single cap everywhere |
| J-15 | Annual project quotas (Bloomington) | Ceiling on projects per year, as in section 4 | Ignored and disclosed |
| J-16 | 5–6 home projects against a 2–4 basis | Keep the benchmark's 2–6 range (CHALLENGE_SPEC); the 2–4 participation then carries to larger buildings, disclosed | Cap u at 4 wherever the rate is BPS 2–4 based |

## 6. What the results can and cannot show

- **Post-hoc design.** These rules were written after E-182 and E-183 were scored and diagnosed. A revised result on either case is a diagnostic, not a held-out test, and their registered scores stand.
- **Tuning cases.** R_BPS (and H_src under J-11) uses Portland's 2021–2025 permit counts, the Portland tuning retrocast's own scored outcome. A revised Portland retrocast is in-sample.
- **Held-out status.** The rules read no row of a register v2 episode, so Bloomington stays held out if its coverage reading (order 3) is made before any outcome is read. Sealed cases are untouched.
- **Vintage.** One rate applies at every origin, as production's rate does today (a 2025 report). Results carry the revised-history diagnostic label (protocol v2 §2).
- **Adoption.** Under protocol v2 §9 any adoption is gated on held-out reform episodes. The register holds 7 of 8, so a PASS is not possible today (D-264).

## 7. Data needed

| Need | In the repository under cleared terms? |
| --- | --- |
| Portland BPS 2–4 units, 2021–2025 | Yes: data/raw/census_bps_place_national/we2021a–we2025a.txt (Census BPS, public domain); the five values are already in the diagnosis |
| Portland BPS 2–4 buildings, years Y (H_src, J-11) | Yes, same files; use approved by Paul (2026-10-24) |
| Conditional-use approval odds (J-10 as ruled) | **No** (section 0); nothing picked |
| ADU transfer cells (rule (d)) | Committed aggregates only; their terms are unconfirmed (section 0), which is why rule (d) drops them |
| Portland covered lots (123,479; 132,554) and lots by zone (about 148,000) | Yes: the Portland tuning overlay (July 2020 staff report) and validation/evidence/k06_missing_middle.json |
| One-home-only shares, PA counties and NH towns | Yes: validation/zoning_siblings.json and zoning_validation.json (D-045, D-057) |
| Raleigh and Grand Rapids coverage readings | Yes: blind derivations on stageF/freeze3-tag (registered cases; read-only) |
| Minneapolis, Austin and Portland coverage | Yes: tuning overlays |
| Bloomington coverage (R1, R2, R3; conditional use; 15 a year) | Ordinance text yes (archived for the register, D-264); zone lot counts no. A blind reading from the archived text needs no download |
| Municipal population and detached homes for HB 2185's tiers (PA county subdivisions; NH towns if a NH bill has thresholds) | **No.** acs5_place_housing holds places and counties only, and the block crosswalk carries places, not county subdivisions. It needs ACS 5-year county-subdivision tables (B01003, B25024) from the Census Summary File (public domain, D-007's channel): a new download, **approved by Paul (2026-10-24)**, through pipeline.http, the source guard and the release archive |
| Parcel counts by zone for any other place | No; not requested |
