# Recommendations: tiers, gaps, fallbacks, demo states

Metadata-only reconnaissance, 2026-10-14/15. Detail: `ledger.md` (per state), `coverage-matrix.md`, `catalog.md` / `catalog.json` (per dataset), `states/XX.md`.

## 1. Tier counts (50 states + DC)
| Overall data tier | States | Count |
|---|---|---|
| **T1**: statewide parcels + zoning/land use | CT, DC, MD, WA | 4 |
| **T2**: statewide parcels or land use, no usable statewide zoning (RI: statewide zoning + land use, no parcels) | AR, CO, DE, FL, IN, MA, MN, MS, MT, NC, ND, NE, NH, NJ, OH, RI, TX, UT, VA, VT, WI, WV | 22 |
| **T3**: county / city patchwork | AK, AL, AZ, CA, GA, IA, ID, IL, KY, LA, ME, MO, NM, NY, OR, PA, SC, SD, WY | 19 |
| **T4**: national only | KS, MI, OK, TN | 4 |
| **R**: data exists, restricted (tool runs T4) | HI (state terms of use ban automated and commercial use, while the item says public domain), NV (service text bars sharing under NRS 250) | 2 |

**Every state runs at T4 at minimum** on keyless public-domain national data (`national.md`): Census BPS county and place files, the ACS 5-year Summary File, TIGER/Line (including state legislative districts), Annual NLCD, FHFA HPI, Fed H.15 and BLS PPI. Two caveats: Annual NLCD covers only the lower 48, so Alaska and Hawaii use legacy NLCD or NOAA C-CAP; and bls.gov rejected our User-Agent, so BLS series need a compliant fetch or a cached copy.

**License caveat.** In 19 of the T1–T3 states, the scriptable layers behind the tier publish no license or terms (the ledger marks them *pending terms*). Until those terms are read, the tool treats each one as a source to confirm, not a cleared one.

## 2. Biggest gaps
1. **Zoning rules.** Open, statewide, government-run zoning exists only in **WA** (WA State Zoning Atlas, Commerce; density, lot size, ADU and parking fields), **RI** (Statewide Planning; DENSITY, MIN_LOT_SF), **MD** (generalized), **DC**, **OR** (DLCD generalized) and **CT** (town zone code on every parcel, not harmonized). CA has a statewide compilation (535 of 539 jurisdictions) with a blank license. Everywhere else the only rules data is the National Zoning Atlas, which is restricted.
2. **Parcel licenses.** Most county parcel services publish a disclaimer and no license. Many counties sell bulk parcels (9 in PA alone).
3. **Permits beyond BPS.** No state publishes statewide permit microdata, apart from DE point permits with units. City feeds (Philadelphia, Seattle, Austin, SF, Minneapolis, Chicago, NYC, DC) can validate BPS locally.
4. **Transit terms.** Several large agencies require registration or a license agreement (NJ TRANSIT, WMATA, SFMTA, RTD, CTA). The Mobility Database feed list is CC0, but each feed keeps its own terms.
5. **Building footprints.** Microsoft, Overture and OSM are ODbL (share-alike). They aren't needed for T4. If adopted later, they are used at runtime only, with aggregate outputs and attribution.

## 3. Fallback strategy
- **Eligible lots without parcels:** single-family stock from ACS B25024 (1-unit detached), allocated within a county or town by NLCD developed-low and developed-open-space share. Where statewide zoning exists without parcels (RI), districts are intersected with NLCD and E-911 address points (RI has unit counts on address points).
- **County patchwork (T3):** use local parcels where scriptable and openly licensed. Impute the other counties from sibling counties matched on ACS structure mix, density and BPS trend. The confidence label drops to the T4 level for imputed counties.
- **Restricted states (R):** run at T4. The ledger names the restricted source, so the gap is visible.
- **Every run records which tier each county used** (ledger column), so judges see exactly what was available versus what was used.

## 4. Pennsylvania county coverage (all 67, `pa-counties.md`)
- **Parcels scriptable: 50 of 67.** Of those, 35 have open or disclaimer-only terms, 9 publish no terms (Cameron, Clinton, Huntingdon, Lackawanna, Lawrence, Northampton, Pike, Sullivan, Susquehanna) and 6 have restrictive terms (Berks, Chester, Greene, Juniata, Lehigh, Wyoming). PASDA is the de facto clearinghouse: about 47 county parcel datasets, plus a compiled statewide geometry layer (4,396,176 polygons, PIN/Source/Date only, with 12 counties empty).
- **Blocked (sold, request form or login): 9:** Armstrong, Beaver, Lebanon, Luzerne, Potter, Schuylkill, Tioga, Wayne, Westmoreland. **Not found or unverified: 8:** Clarion, Clearfield, Delaware (server down at check time), Elk, Jefferson, McKean, Northumberland, Somerset.
- **Compiled zoning, scriptable: 10 counties** (Adams, Bucks, Carbon, Centre, Delaware, Montgomery, Philadelphia, Snyder, Union, York), plus 7 partial. York's PASDA copy flags the housing types each district allows, plus minimum lot size and maximum height. Lancaster's zoning sits behind a paid subscription. Chester's terms forbid sharing.
- **Existing land use: 20 counties**, plus statewide NLCD and 1 m Chesapeake Bay land use (CC0) for the Susquehanna and Potomac basin counties.
- **No government-run PA zoning atlas exists.** The "Pennsylvania Zoning Atlas" (PHFA 2024 Housing Forum session) is the National Zoning Atlas project, now in progress in the Pittsburgh metro. It is restricted. No statewide municipal zoning-ordinance inventory was found as open data (DCED Municipal Statistics did not resolve at check time; unverified).
- **Rich validation counties:** Philadelphia (parcels 608,085; zoning 29,206 districts with 2015–2025 snapshots; land use 559,077; L&I permits 938,299 with unit counts), Montgomery (309,732 parcels with a living-units field; zoning; 2025 land use) and Allegheny (WPRDC assessments CC0; municipal land-use ordinance table CC0).

## 5. Second demo state, ranked (from the official list)
| Rank | State | Tier | Why | Watch-outs |
|---|---|---|---|---|
| 1 | **Rhode Island** | T2 (no parcels) | Statewide open zoning with density and minimum lot size, statewide land use, unit-bearing address points, and 39 towns that match the BPS place files: a credible run with **no parcel data at all**. It is also the cleanest ablation demo: switch the state layers off and RI runs at pure T4, showing how confidence changes with the same method. | Press reports say BPS undercounts some RI towns (Providence 2023: 5 units in BPS vs 331 locally). This is unverified and must be checked before calibrating. Only 5 counties, so work at the town level. |
| 2 | New Hampshire | T2 | Statewide parcel mosaic (617,124) with state land-use codes | Its only zoning data is the restricted NZA atlas, so this would be a parcels-without-rules demo; the mosaic's coverage share is unverified |
| 3 | Oregon | T3 | DLCD statewide generalized zoning (114,823); Metro RLIS taxlots (attribution EULA, revocable) | County patchwork outside Portland Metro |
| 4 | Arizona | T3/T4 | Pima County parcels with zoning and use codes | ADWR statewide parcels ask recipients not to redistribute (unverified); Maricopa data is sold |
| 5 | Tennessee | T4 | The purest national-only case | Comptroller parcels are restricted (form, automation ban, 9 counties excluded) |

**Pairing:** Pennsylvania (T3 patchwork) + Rhode Island (T2 without parcels, plus a T4 ablation), with Connecticut (T1, CC0, 1,320,686 parcels; Zone filled on 94%, year built on 87%) as the rich-data comparison.

## 6. To verify next (blocking or high value)
- HI terms conflict (item says public domain vs eHawaii Terms of Use); NV NRS 250 statement.
- Terms for the 19 *pending terms* states' driving layers (NC OneMap, FL DOR, MS MARIS, MN, NE, CA zoning, etc.).
- RI BPS undercount claim; NH mosaic coverage; CO zoningCode fill rate; NE Zoning field fill rate.
- PA: Delaware, Clarion, Clearfield and McKean services (down at check time); terms for the 9 PA counties without published terms; York/Lancaster "internal use / illustration only" wording; SEPTA GTFS license.
- BLS fetch path (403 to our User-Agent); Open States bulk access without login.
