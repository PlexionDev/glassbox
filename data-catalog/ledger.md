# State Data Availability Ledger

For every state: what data exists, what the tool can use today, and what it falls back to. This feeds the judges' requirement to describe *what data was available in that state and what data was used*.

- **Data tier** = best tier the state's data supports (T1 statewide parcels + zoning/land use · T2 statewide parcels/land use · T3 county patchwork · T4 national only · R restricted).
- **Tool runs at** = tier after license screening: R runs as T4; a tier whose driving sources have no published terms is shown as *pending terms* until those terms are read.
- **Uses (open)** = scriptable state/local datasets with a usable license. **Pending terms** = scriptable, no license found. Every state also uses the national T4 stack (see `national.md`).
- Ids refer to `catalog.json` / `catalog.md`. Metadata-only check, 2026-10-14/15.

**Current status (model version 6).** The table below is the October metadata check, kept as a record. Since then:

- **Pending terms means not used.** An input whose terms were never read or never cleared is removed from the model until they clear (docs/MODEL_AND_ASSUMPTIONS.md limits 60 and 73; docs/DISCLOSURES.md, "Inputs Whose Terms Never Cleared: Removed"). A state shown below as running "(pending terms)" runs on its open inputs and the national stack only.
- **Removed since October:** every City of Philadelphia input and the Keene, Peterborough and Concord zoning layers in New Hampshire (limit 73); the Snyder, Union and York County zoning layers (limit 60); and Pennsylvania parcel counts whose terms never cleared (limit 67).
- **Zoning where a state has no layer of its own** is borrowed from other states' measured zoning, with a range (limit 101).
- **Indiana, Kansas and Oklahoma** run as full pages with their own data panels (docs/DISCLOSURES.md, "Borrowed Inputs for Indiana, Kansas and Oklahoma"); every other state and the District of Columbia runs at state level with a coverage label (limit 104).
- The per-dataset status (usable, pending terms, blocked, restricted and not used) is kept current in `catalog.json`.

| State | Official list | Data tier (parcels · zoning · land use) | Tool runs at | Uses (open) | Pending terms | Restricted / blocked |
|---|---|---|---|---|---|---|
| [Alabama](states/AL.md) | no | T3 (T3 · T4 · T4) | T3 (pending terms) | — | `AL-parcels-jefferson`, `AL-parcels-madison`, `AL-parcels-mobile` | `AL-parcels-baldwin`, `AL-parcels-none` |
| [Alaska](states/AK.md) | no | T3 (T3 · T4 · T4) | T3 (pending terms) | — | — | `AK-parcels-dffp` |
| [Arizona](states/AZ.md) | yes | T3 (R · T3 · T4) | T3 (pending terms) | — | — | `AZ-parcels-ng911`, `AZ-parcels-adwr`, `AZ-parcels-pima` +2 |
| [Arkansas](states/AR.md) | no | T2 (T2 · T4 · T4) | T2 (pending terms) | — | `AR-parcels-agiso` | — |
| [California](states/CA.md) | no | T3 (T3 · T1 · T4) | T3 (pending terms) | — | `CA-zoning-opr-north`, `CA-zoning-opr-south` | `CA-parcels-none` |
| [Colorado](states/CO.md) | no | T2 (T2 · T4 · T2) | T2 (pending terms) | — | — | `CO-parcels-oit` |
| [Connecticut](states/CT.md) | yes | T1 (T1 · T1 · T1) | T1 | `CT-housing_inventory-affordable`, `CT-housing_inventory-doh-production`, `CT-land_cover-impervious-2023`, `CT-parcels-cama` | `CT-parcels-cama-2025-table` | `CT-zoning-atlas` |
| [Delaware](states/DE.md) | no | T2 (T2 · T3 · T2) | T2 | `DE-land_cover-lulc2022`, `DE-parcels-firstmap`, `DE-zoning-municipal-firstmap` | — | — |
| [District of Columbia](states/DC.md) | no | T1 (T1 · T1 · T1) | T1 | `DC-parcels-ownerpoly`, `DC-zoning-zr16` | — | — |
| [Florida](states/FL.md) | no | T2 (T2 · T4 · T3) | T2 (pending terms) | — | `FL-parcels-dor-download`, `FL-parcels-dor-fdacs` | `FL-land_use-flu-geoplan` |
| [Georgia](states/GA.md) | no | T3 (T3 · R · T4) | T3 | `GA-parcels-chatham`, `GA-parcels-gwinnett` | `GA-parcels-cobb`, `GA-parcels-dekalb`, `GA-parcels-fulton` | `GA-parcels-statewide-gio` |
| [Hawaii](states/HI.md) | yes | R (R · R · R) | T4 | — | — | `HI-parcels-statewide-tmk`, `HI-zoning-counties`, `HI-land_use-sld` |
| [Idaho](states/ID.md) | no | T3 (T3 · T4 · T3) | T3 | `ID-parcels-public` | — | — |
| [Illinois](states/IL.md) | no | T3 (T3 · T4 · T3) | T3 (pending terms) | — | `IL-assessment-cook-resid-chars`, `IL-parcels-cook-universe` | `IL-landuse-cmap` |
| [Indiana](states/IN.md) | no | T2 (T2 · T4 · T2) | T2 | `IN-parcels-statewide` | — | — |
| [Iowa](states/IA.md) | no | T3 (T3 · T4 · T4) | T3 | `IA-parcels-statewide-2017` | — | — |
| [Kansas](states/KS.md) | no | T4 (T4 · T4 · T4) | T4 | — | — | `KS-parcels-johnson`, `KS-parcels-wyandotte`, `KS-parcels-sedgwick` +1 |
| [Kentucky](states/KY.md) | no | T3 (T3 · T4 · T4) | T3 (pending terms) | — | `KY-parcels-fayette`, `KY-parcels-lojic-jefferson` | `KY-parcels-kygeonet` |
| [Louisiana](states/LA.md) | no | T3 (T3 · T4 · T4) | T3 (pending terms) | — | `LA-parcels-ebr`, `LA-parcels-orleans` | — |
| [Maine](states/ME.md) | no | T3 (T3 · T4 · T4) | T3 | `ME-parcels-organized-towns` | — | — |
| [Maryland](states/MD.md) | no | T1 (T1 · T1 · T2) | T1 | `MD-parcels-imap-boundaries`, `MD-zoning-mdp-generalized`, `MD-land_use-mdp2010` | — | — |
| [Massachusetts](states/MA.md) | no | T2 (T1 · T3 · T2) | T2 | `MA-parcels-massgis-l3`, `MA-zoning-mbta3a-atlas`, `MA-land_cover-lclu2016` | — | — |
| [Michigan](states/MI.md) | no | T4 (R · T4 · T4) | T4 | — | — | `MI-parcels-statewide-internal`, `MI-zoning-detroit` |
| [Minnesota](states/MN.md) | no | T2 (T2 · T4 · T3) | T2 (pending terms) | `MN-landuse-metc-2025`, `MN-zoning-minneapolis` | `MN-parcels-opt-in` | — |
| [Mississippi](states/MS.md) | no | T2 (T2 · T4 · T4) | T2 (pending terms) | — | `MS-parcels-maris-2024` | — |
| [Missouri](states/MO.md) | no | T3 (T3 · T4 · T4) | T3 (pending terms) | — | `MO-parcels-stlcity` | `MO-parcels-stlcounty`, `MO-parcels-none-statewide` |
| [Montana](states/MT.md) | no | T2 (T2 · T4 · T4) | T2 (pending terms) | — | `MT-parcels-dnrc-mirror` | `MT-parcels-msl` |
| [Nebraska](states/NE.md) | no | T2 (T2 · T3 · T2) | T2 (pending terms) | — | `NE-parcels-statewide`, `NE-zoning-omaha` | — |
| [Nevada](states/NV.md) | no | R (R · T4 · T4) | T4 | — | — | `NV-parcels-dwr` |
| [New Hampshire](states/NH.md) | yes | T2 (T2 · R · T2) | T2 | `NH-parcels-mosaic` | — | `NH-zoning-atlas` |
| [New Jersey](states/NJ.md) | no | T2 (T2 · T4 · T2) | T2 | `NJ-land_use-lulc2020`, `NJ-parcels-modiv-composite` | — | — |
| [New Mexico](states/NM.md) | no | T3 (T3 · T3 · T4) | T3 (pending terms) | — | `NM-parcels-santafe`, `NM-zoning-abq` | `NM-parcels-none` |
| [New York](states/NY.md) | no | T3 (T3 · T3 · T4) | T3 | `NY-parcels-nyc-pluto`, `NY-parcels-nys-public` | — | — |
| [North Carolina](states/NC.md) | no | T2 (T2 · R · T4) | T2 (pending terms) | — | `NC-parcels-statewide` | `NC-zoning-ncatlas` |
| [North Dakota](states/ND.md) | no | T2 (T2 · T4 · T2) | T2 | `ND-assessment-taxroll`, `ND-parcels-statewide` | — | — |
| [Ohio](states/OH.md) | no | T2 (T2 · T3 · T2) | T2 | `OH-parcels-statewide`, `OH-zoning-cincinnati`, `OH-zoning-columbus` | — | — |
| [Oklahoma](states/OK.md) | no | T4 (T4 · T4 · T4) | T4 | — | — | `OK-parcels-oklahoma-tulsa`, `OK-parcels-none` |
| [Oregon](states/OR.md) | yes | T3 (T3 · T2 · T3) | T3 | `OR-zoning-dlcd`, `OR-parcels-rlis-taxlots`, `OR-zoning-rlis` | — | `OR-parcels-geohub-statewide`, `OR-zoning-geohub-low-link` |
| [Pennsylvania](states/PA.md) | yes | T3 (T3 · T3 · T3) | T3 | `PA-land_cover-chesbay-lulc`, `PA-parcels-pasda-statewide`, `PA-assessment-allegheny`, `PA-assessment-philadelphia-history` +53 | `PA-land_use-lawrence-spc2010`, `PA-land_use-snyder`, `PA-land_use-spc-2010`, `PA-land_use-union` +20 | `PA-zoning-nza-pa`, `PA-parcels-berks`, `PA-parcels-chester` +24 |
| [Rhode Island](states/RI.md) | yes | T2 (T3 · T1 · T2) | T2 | `RI-zoning-overlays-dsp`, `RI-zoning-statewide-dsp`, `RI-land_cover-lulc2020`, `RI-land_use-clu-statewide` | `RI-parcels-cranston`, `RI-parcels-eastgreenwich`, `RI-parcels-providence`, `RI-parcels-southkingstown` | `RI-parcels-statewide-initiative`, `RI-parcels-ridoh-compilation`, `RI-parcels-westerly` +1 |
| [South Carolina](states/SC.md) | no | T3 (T3 · T4 · T4) | T3 (pending terms) | — | `SC-parcels-charleston`, `SC-parcels-horry`, `SC-zoning-horry` | `SC-parcels-greenville`, `SC-parcels-richland`, `SC-parcels-scdot-statewide` +1 |
| [South Dakota](states/SD.md) | no | T3 (T3 · T4 · T4) | T3 | `SD-parcels-siouxfalls` | — | `SD-parcels-pennington`, `SD-parcels-none-statewide` |
| [Tennessee](states/TN.md) | yes | T4 (R · T3 · R) | T4 | — | `TN-parcels-nashville`, `TN-zoning-nashville` | `TN-parcels-comptroller`, `TN-parcels-tnmap`, `TN-land_use-comptroller-maps` |
| [Texas](states/TX.md) | no | T2 (T2 · T4 · T2) | T2 | `TX-parcels-stratmap` | — | `TX-parcels-stratmap-mapserver` |
| [Utah](states/UT.md) | yes | T2 (T2 · T4 · T2) | T2 | `UT-parcels-sgid-lir`, `UT-housing_inventory-hui`, `UT-land_use-wrlu`, `UT-parcels-sgid-basic` | — | — |
| [Vermont](states/VT.md) | no | T2 (T1 · R · T2) | T2 | `VT-parcels-vcgi`, `VT-land_cover-baselc2016` | — | — |
| [Virginia](states/VA.md) | yes | T2 (T2 · R · T2) | T2 | `VA-parcels-vgin`, `VA-parcels-vgin-localschema` | `VA-land_cover-vgin` | `VA-zoning-atlas` |
| [Washington](states/WA.md) | no | T1 (T2 · T1 · T2) | T1 | `WA-zoning-waza`, `WA-parcels-state` | — | `WA-land_use-ecology2010` |
| [West Virginia](states/WV.md) | no | T2 (T2 · T4 · T4) | T2 | `WV-parcels-wvgistc` | — | — |
| [Wisconsin](states/WI.md) | yes | T2 (T2 · T3 · T2) | T2 | `WI-parcels-v12`, `WI-zoning-county-2016` | `WI-land_cover-wiscland2` | — |
| [Wyoming](states/WY.md) | no | T3 (T3 · T4 · T4) | T3 (pending terms) | — | `WY-parcels-laramie` | `WY-parcels-deq` |

**Tool runs at:** T1: 4 · T2: 22 · T3: 19 · T4: 6 — of which 19 are *pending terms* (data scriptable, license not yet published or read).

## Outcome-data quality notes (Census Building Permits Survey)

Glassbox's outcome measure is the Census Building Permits Survey (BPS). Where a state's own records show BPS is unreliable, the ledger says so here.

- **Rhode Island — BPS undercounts substantially (verified 2026-10-15; D-037).** Statewide BPS units were 0.48 (2023), 0.66 (2024) and 0.46 (2025) of local counts (HousingWorks RI Fact Books; RI Executive Office of Housing municipal survey: 2,655 in 2024 excluding ADUs, 3,778 in 2025). The gap is uneven by town and year: Pawtucket ≈ 0.01, Providence 0.005–0.42, Warwick 0.97 (2024) then 0.29 (2025). The largest gaps are in towns that report to Census every month, so the cause is mainly under-reporting of new units (especially 5+ unit buildings), not Census imputation. The state's own reporting uses its municipal survey from 2018 onward. No single correction factor fits, and the state survey covers too few years to fit a baseline. Consequence: Rhode Island results are shown for illustration with this caveat, not used for calibration; **New Hampshire is flagged as the fallback second demo state**, subject to the same check.

## Eligible lots and lot room — what each county uses (D-042, D-046)

| Basis | Where | Confidence | Tested error (held-out test set; training leave-one-out) |
|---|---|---|---|
| County parcel counts (single-family detached, count-only queries) | Pennsylvania open-terms counties with usable land-use codes (e.g. Bedford, Bucks, Cumberland, Indiana, Montgomery, Venango; Allegheny, Erie, Philadelphia and York are no longer used, limits 67 and 73); validation counties in CT, DC, MD, NJ, NY, VT, WA and WI (the Ohio and Utah rows were dropped because the access guard refuses their hosts or their terms were unclear, with no clean copy found) | high (medium if urban or rowhouse/dense core) | none (the counts are the measurement) |
| National estimate, rural (< 75 homes/sq mi): ACS detached × 0.935 | most U.S. counties | medium | typical 3.0% (test); worst Ashtabula OH −21%, Seneca OH +18% (training) |
| National estimate, suburban (75–750) | | medium | typical 4.3% (test); worst Utah UT +15%, Portage OH +26% |
| National estimate, urban (≥ 750) | | low | only 8 validation counties; Queens −40%, Staten Island −35% |
| Rowhouse-dominant (attached ≥ 50% of single-unit homes) or dense core (detached < 10% of homes) | e.g. Philadelphia, Brooklyn, the Bronx, Manhattan without parcel counts | low | parcels ÷ ACS from 0.02 (Manhattan) to 0.95 (Baltimore city) |
| Lot room (share of lots ≥ ~5,000 sq ft): density + pre-1940 share | every county without parcel lot areas | medium (rural/suburban), low (urban) | typical 1.4–1.5 points (test); worst Licking OH −9.6 points; urban NYC boroughs −51 to −71 points |

Truth set: `validation/eligible_lots_truth.json` (the October counts, 184 rows and 124 usable, are superseded: rows were added since, and rows whose terms never cleared or whose host the source guard refuses were removed; read the current counts from the file). Results and the full error list by county: `validation/eligible_lots_validation.json`. Not yet used: NLCD and building footprints (planned for urban counties).
