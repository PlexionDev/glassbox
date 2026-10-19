# Raleigh fresh case: what Paul is asked to approve (proposed 2026-10-19)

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
- **Still open:** the parking scenario depends on TC-11-21 (2022) having removed residential parking minimums. The record calls this probable, because the struck text was not confirmed. TC-5-20 itself does not change parking. Confirm it, or drop the parking scenario. Also open: whether an openly licensed City of Raleigh permit source could score the case instead of Census data (D-107); otherwise a waiver is stated.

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
| Parking minimums (unchanged by TC-5-20; removed by TC-11-21 in 2022, probable) | Parking scenario | Modelled, pending confirmation |
| Transit overlays (TC-17A-20) and Missing Middle 2.0 (TC-20-21, from 2022-08) | Not modelled at city level; the 2-home cap also excludes any 3-4 unit buildings TC-20-21 allows | Model runs **low**, possibly not small |
| Uptake, profitability and cost values carried from Grand Rapids, set for 2-4 unit projects, applied with a 2-home cap | Overlay (unchanged values) | Duplexes usually pencil worse: model may run **high** (judgment) |

## Decisions for Paul
1. **Definition:** approve the Raleigh case definition (scored quantity, 2-home cap, Durham share from ACS 2015-2019)?
2. **Overlay:** approve the overlay (blind share 40/60/80%; other values carried from Grand Rapids)?
3. **Parking:** keep the parking scenario once TC-11-21 is confirmed, or drop it now?

On approval, the case file gets an `approved` record citing the decision, and the `status` fields of the case file and the overlay are removed; the as-of record is then refreshed (`make asof-fresh CASE=raleigh_missing_middle_2021`), because it records both files' hashes. `make prereg-fresh` refuses until then.
