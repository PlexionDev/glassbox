# LENSES-MARKET-BALANCE-OPTIONS.md — stock-based replacements for the five-year market balance

Proposal for Paul (D-244, item 3). Nothing here is wired in: `market.five_year_balance` stays "not assessed" until Paul chooses.

## Why the current balance fails

The Market lens's five-year balance reads the model's flow balance for 2027–2031 (`cli/run.ts`, county demographics block):

- new homes permitted;
- plus net vacant homes returned;
- minus net household growth.

It counts no existing shortage. Where household growth is projected to be slow, a tight market reads as a surplus.

Los Angeles County is the clearest case:
- net household growth of about −31,000 (P50);
- about 110,000 permits;
- a balance of about +143,000;
- but absorption is 0.98 and available vacancy 2.4%.

California's ADU boom is the sanity case it fails.

## The options

Each option subtracts a starting shortage from the same flow balance. A positive balance still reads as surplus, and a negative one as shortage. The coloring rule (P10 and P90 against zero) is unchanged. Only the measure changes.

| Option | Formula (starting shortage) | Data (all already in the repo's pipeline; US Census Bureau, public domain) |
| --- | --- | --- |
| A. Vacancy gap | max(0, healthy vacancy × housing units − (vacant for rent + vacant for sale)). Healthy vacancy is the model's `demand_healthy_vacancy`, 4% (assumptions/scenarios.yaml). | ACS 2020–2024 5-year, B25001/B25004 (`data/processed/acs5_housing.parquet`) |
| B. Vacancy lost since 2010 | max(0, (vacancy rate 2010 − vacancy rate 2020) × housing units 2020), using total vacancy | Decennial census 2010 and 2020 (`data/processed/decennial_occupancy_county.parquet`) |
| C. Larger of A and B | max(A, B) | As A and B |
| D. Headship gap | Σ over householder age bands of population × (national householders per person at that age) − the place's householders at that age. The nation is the 50 states and DC; Puerto Rico is left out. | ACS 2020–2024 5-year, B25007 (householders by age) and B01001 (population by age) (`data/processed/acs5_households_age.parquet`) |

## What each shows

Computed by `node tools/market-balance-options.ts --ca <run_06.json> --pa <run_42.json> --nh <run_33.json>` on current-law runs:
- California: eaf189ef81e3;
- Pennsylvania: fb778ab8faca;
- New Hampshire: ada3cb550aa1.

Lancaster County, PA and Hillsborough County, NH are the two ordinary counties. Balances are P50 homes, 2027–2031, current law. A positive balance means surplus.

| Place | Flow balance now | A: gap | A: balance | B: gap | B: balance | C: balance | D: gap | D: balance |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| California (statewide) | +399,399 | 258,363 | +141,036 | 243,456 | +155,943 | +141,036 | 1,503,520 | −1,104,121 |
| Los Angeles County, CA | +143,285 | 57,040 | +86,245 | 41,213 | +102,072 | +86,245 | 407,958 | −264,673 |
| Lancaster County, PA | +3,922 | 6,902 | −2,980 | 0 | +3,922 | −2,980 | 1,723 | +2,199 |
| Hillsborough County, NH | −587 | 4,870 | −5,457 | 3,498 | −4,085 | −5,457 | 2,869 | −3,456 |

Context columns from the same run (script output):
- available vacancy: California 2.2%, Los Angeles 2.4%, Lancaster 0.9%, Hillsborough 1.3%;
- total vacancy, 2010 → 2020: California 8.1% → 6.4%, Los Angeles 5.9% → 4.8%, Lancaster 4.6% → 4.6%, Hillsborough 6.4% → 4.4%.

## Weaknesses

- **A. Vacancy gap**
  - Five years of permits in California still outrun the gap: A leaves California and Los Angeles in surplus, so it does not fix the failing case.
  - The healthy rate is one number for every market.
  - ACS vacancy has wide margins in small counties.
  - It sees only homes on the market, not households that never formed.
- **B. Vacancy lost since 2010**
  - Total vacancy includes seasonal and "other" vacant homes, so second-home counties move for reasons unrelated to shortage.
  - 2010 was a high-vacancy year after the foreclosure wave, so B overstates the gap where 2010 was abnormal.
  - Like A, it leaves California in surplus.
- **C. Larger of A and B**
  - It inherits both sets of weaknesses.
  - Here it equals A everywhere, so it adds little.
- **D. Headship gap**
  - The national rate is a reference, not a target, and is itself held down by the national shortage, so D likely understates.
  - Places differ for reasons other than shortage: multigenerational and immigrant households, students, military bases. That can overstate D in places like Los Angeles.
  - It is a point estimate with no range, so subtracting it shifts the flow's range without widening it.
  - It is large next to five years of flow (California's gap is about 1.5 million households), so the balance turns on it.
  - It needs a rule for when a place forms more households than the national rate (gap below zero): the script floors D at zero before subtracting.

## Recommendation

**D, the headship gap, with A shown beside it as a cross-check.**

- D is the only option that measures the shortage the current balance misses: households that have not formed because homes are scarce. It turns California and Los Angeles from surplus to shortage, matching the ADU boom and the tight vacancy.
- In the two ordinary counties D keeps the flow balance's direction: Lancaster's surplus drops by about 44% (+3,922 to +2,199) and Hillsborough stays short.
- A, B and C keep California in surplus. They fix only the vacancy part of the shortage.

Before wiring D in, three choices are Paul's:
1. Whether to keep the national reference or use the state's own 2010 rate, which would need a population-by-age table for 2010 not yet in the pipeline.
2. Whether to floor D at zero.
3. Whether the coloring rule stays P10 and P90 against zero.

Until then the check stays "not assessed".
