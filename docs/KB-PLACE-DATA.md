# Knowledge base D: place data (D-291)

Feeds section 1 of the place study ("The place today", docs/GENERATORS-SPEC.md Part 3). Local and private (D-258). Built for Pennsylvania by `uv run --frozen python -m pipeline.kb_place_data build`; new inputs fetched once by `python -m pipeline.kb_place_data_fetch` through `pipeline.http` (terms and robots guard, AI-agent rule, bandwidth protection, release archive).

## What is in it

One JSON file per place under `app/public/bundles/pa/places/`: the state, 67 counties, 2,573 municipalities (county subdivisions, summary level 060: cities, boroughs and townships), 203 House and 50 Senate districts. `index.json` holds the sources (file, SHA-256, vintage, licence), what each fact is (table, lines, formula), the bases, the boundary check and the years.

| Section | Facts | Source |
|---|---|---|
| Population | ACS population; 2010 and 2020 census population, housing units, occupied units and change; Vintage 2025 estimates and change since 2020 | ACS B01003; PL 94-171 P1 and H1; sub-est2025 |
| Households | Households; average size, all, owners, renters | B11001, B25010 |
| Age | Median age; shares under 18, 18 to 34, 35 to 64, 65 and over | B01002, B01001 |
| Income | Median household income, by tenure; mean income; shares under $35,000 and $150,000 and over | B19013, B25119, B19025 with B19001, B19001 |
| Tenure | Occupied, owner, renter, vacant; renter share; vacancy rate | B25003, B25002 |
| Housing costs | Median gross rent, value, owner costs with and without a mortgage; median rent as a share of income; renters and owners paying 30% or more | B25064, B25077, B25088, B25071, B25070, B25091 |
| Stock | Housing units; shares by units in structure and by year built | B25001, B25024, B25034 |
| Building history | Units permitted by year 1990 to 2025, single-family, 2 to 4, 5 or more; units permitted 2021 to 2025 per 1,000 homes | Building Permits Survey county and place files |

All sources are public domain (U.S. Government work, 17 U.S.C. 105). ACS is the 2020 to 2024 5-year release (frozen, D-291); dollars are 2024 dollars, each figure in its own vintage's dollars.

## How values are built

- **Census published:** ACS for every geography above, districts included (Census tabulates ACS 2024 for the 2022 plans). The ACS 2024 districts equal the TIGER/Line 2026 districts the model uses: same codes, land area within 0.21% (House) and 0.03% (Senate), from the TIGER/Line 2024 files.
- **Census blocks summed:** 2020 census counts for districts, from 2020 blocks and the 2026 block equivalency assignment (all 336,985 PA blocks matched). 2010 district counts are not built (the 2022 plans need a 2010 to 2020 block allocation): "not available".
- **Derived:** shares and means from published cells with the ACS Handbook margin formulas (sums by root sum of squares, counting only the largest margin among zero estimates; proportions; ratios when the proportion formula fails). Medians are never derived.
- **Building history:** counties from the county files; the state as their sum; districts by E-181's location basis (D-269, `pipeline/workspace_history.py`, the same file as on ui/workspace); municipalities by the place files' FIPS MCD code, with earlier files linked by BPS ID. Sealed rows are dropped unread through E-181's seal rules; no state is masked (D-284).
- **Annotations:** Census codes become a status and a reason, never a number: not available (no estimate), controlled (no sampling error), open interval (a median at an open-ended bound), no margin.
- **Reliability** (Paul, D-291): coefficient of variation under 15% reliable, 15% to 30% caution, over 30% low. **Comparison with the state:** higher or lower only when the difference exceeds 1.645 combined standard errors (90%); counts are not compared.
- **Population estimates:** two municipalities Census recoded after ACS 2024 (Penn Hills, Mount Lebanon) are matched by county and name, with a note; Philadelphia uses its county row (the same area).

## Checks (validation/kb_place_data/)

- **Identities** (10, every geography): owner plus renter equals occupied; occupied equals B25002; housing units equal B25002's total; age and income brackets, units in structure and year built sum to their totals; B01001 equals B01003; B19001 equals B11001. No failures.
- **Additivity:** ACS counts (population, households, housing units, occupied, owner, renter, vacant), 2020 census counts and 2010 county counts sum exactly to the state over counties, House districts and Senate districts, and exactly to each county over its municipalities. Exceptions: 2010 municipal counts in 4 counties and 2025 estimates in 2 counties (municipalities whose codes changed or that dissolved).
- **Margins:** 124,442 ACS values; 123,150 with a margin, 76 controlled, 142 open interval, 1,074 not available. Share rated reliable: state 100%, counties 95%, Senate 98.6%, House 91.3%, municipalities 44.8% (26.1% caution, 22.3% low).
- **Building history:** counties and state equal the county files; districts sum to the state within 9 homes a year from 1992 on (1990 and 1991: about 27,000 homes a year cannot be placed, marked as incomplete years); municipalities miss about 600 to 1,800 homes a year from 2005 on (permit offices without an MCD code), marked as incomplete years.
- **Spot checks:** 40 facts drawn with seed 291 (state 3, counties 5, House 10, Senate 5, municipalities 15 with 5 under 2,500 people, county history 2), each re-read from Census's own file by the separate reader in `tools/brief_check.py`: 40 of 40 match. A column is left for Paul's reading of the same tables on data.census.gov.
- **R14:** `tools/brief_check.py` `place_problems` checks every ACS value, share and mean against Census's file when the file is present with its SHA-256, the BPS county and state history against the county files, every comparison against its values and margins, and that "not available" carries a reason and no number. `tests/python/test_kb_place_data.py` rebuilds every file and requires identity.

## Not built yet

CPI (the source guard refused bls.gov outside QCEW, D-217, D-291; ruled by D-296: one frozen CPI and PPI snapshot, archived with SHA-256, not yet used in place data); HUD FMR and CHAS (huduser.gov needs a terms basis); BEA personal income; 1990 and 2000 censuses; intercensal estimates; 2015 to 2019 ACS margins for trends; value and rent brackets (B25063, B25075) and B25127. Other states: same code, after Pennsylvania's review.
