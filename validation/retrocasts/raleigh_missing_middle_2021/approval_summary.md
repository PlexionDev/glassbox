# Raleigh fresh case: approval record

**Approved by Paul, 2026-10-19 (D-210), as recommended:** the definition and the blind lot share; the 11 general values kept (including the scaled hard cost); Raleigh's pre-reform 2 spaces per home (`parking_spaces_required_per_unit`, from the pre-2021 UDO text); the parking scenario kept, with TC-11-21 confirmed from the adopted ordinance body (`tc_11_21_reading.md`). For parity, Grand Rapids's pre-reform parking minimum was corrected before pre-registration from the 1.5 default to its own pre-reform ordinance's requirement by building type, 1.51 spaces per home (two-family 2.0 and multiple-family 1.5, weighted by the model's building mix; D-210 amendment) (`../grand_rapids_housing_now_2018/parking_minimum_reading.md`). The text below is the summary Paul approved from.


## 1. The case definition (case file `validation/retrocasts/cases/raleigh_missing_middle_2021.json`)
- **Reform:** City of Raleigh TC-5-20, Missing Middle Housing. Adopted 2021-07-06, effective 2021-08-05. It is scored as a bundle with the 2021-2022 parking and transit changes.
- **As-of date:** 2020-12-31 (already ruled, D-203). The forecast covers 2021-2025.
- **What is scored:**
  - homes in new 2-4 unit buildings permitted in the City of Raleigh, 2021-2025, from Census building-permit place files;
  - the test is the four-condition pass/fail rule (D-083).
  - Townhouses, ADUs and conversions are not visible in this measure.
- **How the model represents it:**
  - the missing-middle scenario capped at 2 homes per lot, plus the parking scenario;
  - the city's own 2-4 unit permit history as its baseline;
  - Wake County's increment scaled to the city;
  - Durham County holds 0.5% of the city's homes, taken from ACS 2015-2019 rather than the 2020 Census (that count was not yet public on the as-of date).
- **Parking:** the parking scenario rests on TC-11-21, now confirmed from the official draft ordinance and the city's adoption list (section 4). TC-5-20 itself does not change parking.
- **Also open:** whether an openly licensed City of Raleigh permit source could score the case instead of Census data (D-107); otherwise a waiver is stated.

## 2. The overlay (`overlay.yaml`): the case's judgment values
- **Raleigh-specific value:** the share of single-family lots where TC-5-20 newly allows a two-unit building, with P10/P50/P90 of 40% / 60% / 80% (triangular 0.24 / 0.60 / 0.96). It was derived blind from the ordinance text by a separate reviewer who read no outcomes (`blind_overlay_derivation.md`). The reviewer's web searches showed some snippets it did not open or use, including a city-linked page with recent ADU permit totals and current zoning-map acreage; this is recorded as an exposure in fresh_cases.json.
- **Sources' limits:** the reviewer read the ordinance as presented for adoption on 2021-07-06, not the codified adopted text (263-TC-451), so floor amendments cannot be ruled out. The Comprehensive Plan PDF carries no edition date (created 2019); only its 2014 and 2016 figures were used, as context.
- **All other values:** uptake rate, profitability share, ramp, costs, fees, parking response, return spread and ADU priors are copied unchanged from the approved Grand Rapids overlay. All their sources date from before 2018-12-17.

## How TC-5-20's provisions map onto the model
| Provision (TC-5-20) | In the model | Direction if left out |
|---|---|---|
| Two-unit homes wherever single-unit homes are allowed, except R-1 (R-2, R-4, R-6, R-10; any lot meeting detached-house minimums or a lot of record) | Missing-middle scenario: share of lots 40/60/80%, cap 2 homes per lot | Modelled |
| Lot-area-per-unit standards replace units-per-acre caps | Inside the share (lots that could not hold two units before); R-10 apartments on 7,500 sq ft lots (3-4 units) | Left out by the 2-home cap; model runs **low**, small (about 1.5% of lots) |
| Townhouses by right in R-6 (and in R-2/R-4 compact or conservation developments) | Not modelled | Outside the measure (Census counts townhouses as 1-unit); a slight **high** bias is possible if townhouses draw builders away from duplexes (judgment) |
| One ADU per lot | Already allowed before the as-of date (TC-16-19, 2020); TC-5-20 only exempts ADUs from lot-area rules | Outside the measure; no effect |
| Conditional-use zoning, planned developments and private covenants still bind | Conditional zoning is inside the share; covenants are not | Covenants: model runs **high** |
| Side-by-side duplexes the Census may count as two 1-unit houses | Model counts every duplex as a 2-unit building | Model runs **high** against the measure |
| Ground-floor-elevation minimums repealed; mixed-use lot minimums cut; compact and conservation site rules eased | Not modelled | Model runs **low** (small) |
| Parking minimums (unchanged by TC-5-20; repealed for all uses by TC-11-21 from 2022-05-14, confirmed from the draft ordinance and adoption list) | Parking scenario, which applies from the forecast's first year | Modelled; runs **high** for 2021 to mid-2022, before the repeal |
| Transit overlays (TC-17A-20) and Missing Middle 2.0 (TC-20-21, from 2022-08) | Not modelled at city level; the 2-home cap also excludes any 3-4 unit buildings TC-20-21 allows | Model runs **low**, possibly not small |
| Uptake, profitability and cost values carried from Grand Rapids, set for 2-4 unit projects, applied with a 2-home cap | Overlay (unchanged values) | Duplexes usually pencil worse: model may run **high** (judgment) |

## 3. Values copied from Grand Rapids (Paul, 2026-10-19: list before approval; nothing replaced)
How the model uses them: the missing-middle scenario sets a reference place (Portland) with an assumed (judgment) uptake rate and penciling share, then scales it to the case county by the county's own rents, values, construction costs and lots (from the as-of data) and by the case's share of lots newly opened. The copied values are the reference place's anchors and model-wide behaviour, not Grand Rapids's local conditions; Raleigh's local conditions already enter through its as-of data and its own lot share. The parking scenario has no reference place: soft costs, parking cost per space, parking dropped and return spread enter Wake County's own pro forma directly, with the production defaults (not Raleigh-specific either) for the share penciling now, the land share and the parking ramp.

| Parameter | Value (distribution) | Kind | Raleigh-specific replacement (on or before 2020-12-31) |
|---|---|---|---|
| mm_portland_rate_per_1000 | 4 homes per 1,000 lots a year (triangular 1 / 4 / 12) | GENERAL: reference uptake anchor | None: Raleigh had no pre-reform rate. Only a general update is possible (Portland evidence from 2019-2020) |
| mm_share_penciling_portland | 0.05 (uniform 0.01-0.20) | GENERAL: reference anchor | None |
| mm_ramp_years | 4 (uniform 2-7) | GENERAL | None |
| mm_hard_cost_per_unit_portland | $230,000 (triangular 146k / 230k / 316k) | GENERAL: reference cost; Raleigh's own cost enters through its county cost index | None. A general option: centre on Portland's duplex prototype ($316k), since Raleigh's cap is 2 |
| soft_cost_share | 0.20 (uniform 0.15-0.30) | GENERAL; used directly in the county pro forma in the parking scenario | None |
| fees_per_unit_portland | $20,000 (uniform 10k-35k) | GENERAL: the reference place's fees; Raleigh's own fees come from the model's fee module | None |
| parking_share_dropped | 0.45 (triangular 0.20 / 0.45 / 0.70) | GENERAL: builder behaviour once minimums go; used directly in the county pro forma in the parking scenario | None: Raleigh removed its minimums only in 2022 |
| parking_cost_per_space | $10,000 (triangular 4k / 10k / 20k) | GENERAL; used directly in Raleigh's own pro forma and not scaled by Raleigh's cost index | Weak: a pre-2021 Raleigh or North Carolina cost study, if one exists. Low exposure risk |
| yield_dispersion | 0.35 (triangular 0.25 / 0.35 / 2.0) | GENERAL; used directly in the county pro forma in the parking scenario | None |
| adu_prior_mature_rate_urban / _not_urban | 0.00187 / 0.00094 per home a year | GENERAL: California ADU priors every as-of run needs; ADUs are outside the scored measure | None needed |

**One Raleigh-specific candidate outside the overlay:** the required spaces per home, `parking_spaces_required_per_unit`. It uses the production default, 1.5 (uniform 1.0-2.0; set for Pennsylvania). Raleigh's UDO Table 7.1.2.C required 2 per unit for single- and two-unit living before TC-11-21.
- Source: the struck text of the TC-11-21 redline. It is an official public record with no outcome risk.
- Caveat: the value was confirmed as in force in early 2022, not checked against a 2020-12-31 edition.
- Using it would raise a duplex's cost in every forecast year of the missing-middle scenario and enlarge the parking scenario's saving; it would need a new overlay row (it changes a production default), and 2 sits at the top of the default's range.

**Decision for Paul:** keep the copied values (the uptake rate and penciling share work together, uptake = rate / anchor, so update both or neither), update them to 2019-2020 general evidence, or adopt Raleigh's 2-space requirement.

## 4. TC-11-21 parking, confirmed from the official draft ordinance and the city's adoption list
- **What it does:** it repeals vehicle parking minimums for all uses citywide, in every district. Sec. 7.1.1.B.1 (new): "No parking is required for vehicles".
  - Table 7.1.2.C becomes a table of maximums. There is no maximum for single-unit, two-unit and townhouse living; apartments get per-bedroom maximums.
  - Short-term bicycle parking stays required for apartments, and long-term bicycle parking is added.
  - A mitigation rule applies to large projects that exceed the maximums.
- **Ordinance and dates:** Ordinance 352-TC-464, adopted 2022-03-15, effective 2022-05-14 (60 days after adoption, Sec. 29).
- **Before the repeal:** 2 spaces per unit for single- and two-unit homes.
- **Sources:**
  - Planning Commission certified recommendation CR# 13098 with the staff report and draft ordinance, filed for the 2022-03-15 Council meeting (BoardDocs, read 2026-10-19; record: `tc_11_21_reading.md`). A later reviewer's fetch of the same file was blocked (HTTP 403), so the reading rests on the blind reviewer's copy.
  - The city's adopted-text-changes list, for the ordinance number and dates.
  - The codified adopted text was not fetched, so floor amendments cannot be ruled out, though the 9-0 recommendation and the list agree.
- **How it was read:** by the same blind reviewer, from official records only. Search snippets of other city pages (a parking FAQ, traffic schedules, current UDO pages) were seen, none opened, and none held outcome data.
- **Consequence:** the record's "probable" can become "confirmed (draft ordinance and adoption list; ordinance 352-TC-464)". The parking scenario's basis holds for 2022-05-14 on, which is about the last 3.6 years of the 2021-2025 window. The case file and fresh_cases.json wording is updated with the approval edit, because it changes recorded hashes.

## Decisions for Paul
1. **Definition:** approve the Raleigh case definition (scored quantity, 2-home cap, Durham share from ACS 2015-2019)?
2. **Overlay:** approve the blind share (40/60/80%); the copied values are settled by decision 4?
3. **Parking:** keep the parking scenario (TC-11-21: minimums repealed for all uses from 2022-05-14, per the draft ordinance and adoption list)?
4. **Copied values:** keep, update to 2019-2020 general evidence, or also adopt Raleigh's 2-space parking requirement (a new overlay row)?

On approval, the case file gets an `approved` record citing the decision, and the `status` fields of the case file and the overlay are removed; the as-of record is then refreshed (`make asof-fresh CASE=raleigh_missing_middle_2021`), because it records both files' hashes. `make prereg-fresh` refuses until then.
