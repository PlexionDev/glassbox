# D-042 truth set terms review

**Applied (D-334).** D-334 (Paul, 2026-11-07): every input whose access terms never cleared is dropped from Glassbox: removal set (c): the rows are deleted from validation/eligible_lots_truth.json (field removed_d334) and the eligible-lot validation, eligible_k, the lot-size cap bins and every published run are remade; the refit reproduces after.c_next_version exactly. This page is the D-302 record; the scores made once at freeze-3 are not rescored.

**Applied (D-342).** D-342 (2026-11-07): the City of Philadelphia License incorporates the City's Terms of Use, which prohibit commercial use without written permission: Philadelphia's row, classed clear in this D-302 record, is removed from validation/eligible_lots_truth.json (field removed_d342); it was a rowhouse special case in no fit, so the eligible-lot validation and eligible_k are unchanged; this record is not rerun.

**Diagnostic at D-302, not applied then.** Freeze-3 records, the truth file, the locked set and the registered scores were left unchanged at D-302. Figures are read from `validation/accuracy/truth_terms_review.json`, made by `validation/accuracy/truth_terms_review.py`; a test checks that this page is rendered from that file.

**Ruling (D-302).** Freeze-3 keeps all 16 rows and discloses them together as one known terms limitation; the next version, shown beside freeze-3, keeps only rows with clear terms; the six unchecked rows were read through the source guard and kept only if they clear. Disclosure: Model and Assumptions limit 67 (docs/MODEL_AND_ASSUMPTIONS.md), the calibration card's known_terms_problems (validation/calibration_card.json) and docs/ACCURACY-PARTA-REGISTRATION.md.

## Terms classes

436 rows: 35 in Pennsylvania and 401 in other states.

| Class | Pennsylvania | Other states | All |
|---|---|---|---|
| clear | 20 | 401 | 421 |
| restricted | 5 | 0 | 5 |
| needs ruling | 7 | 0 | 7 |
| not reachable | 3 | 0 | 3 |

Rows outside Pennsylvania come from statewide layers whose terms are recorded in the data catalog as usable (open licence, or a disclaimer, citation or acknowledgement request only); none needed a terms page read. Pennsylvania rows use the Part C coverage audit (D-301) entry for the service each row was counted from, and the D-302 reading for the six rows first left unchecked.

Differences from the classes given in the request for the first review:

- Mercer (42085) is restricted, not unchecked: the Part C entry for the service the row was counted from (Land_Records_Publishing) is restricted
- Cumberland (42041) is clear, not unchecked: the Part C entry for the service the row was counted from (Parcels_Basemap/42) is disclaimer-only
- Carbon (42025) is unchecked: the Part C entry for its county server is unknown; the row holds no counts
- Lancaster (42071) and Washington (42125) rows were counted from county layers the audit did not read; their classes come from the audit's PASDA entries for the same county parcels, as the request gave

## The six unchecked rows, read for D-302

Terms, licence and metadata pages only, through the source guard (D-302 reading: validation/accuracy/truth_unchecked_terms_evidence.json (made by validation/accuracy/truth_unchecked_terms.py) and pipeline/access_extra.yaml). No data, query or count was requested; no click-through was accepted.

| GEOID | County | Class | What the reading found |
|---|---|---|---|
| 42013 | Blair | not reachable | the guard could not read the server's robots.txt (its TLS certificate chain does not verify; verification is never switched off) on 2026-10-25 (D-301) and 2026-10-26, so no terms page could be read; no ArcGIS Online item for the service |
| 42025 | Carbon | clear | the county GIS organisation's ArcGIS Online item for this service gives a no-liability notice only ('THE COUNTY AND THE MAPPING COMPANIES ASSUME NO LEGAL RESPONSIBILITY'); the county web page stays refused by robots; the row holds no counts |
| 42049 | Erie | not reachable | the guard refuses the host because its robots.txt redirects while being read (2026-10-25, D-301, and 2026-10-26); no ArcGIS Online item for the service |
| 42087 | Mifflin | not reachable | the service answers 'Service not found' and is not in the server's Hosted folder listing (2026-10-26), so its terms cannot be read; no ArcGIS Online item for it |
| 42109 | Snyder | needs ruling | no terms found: the service and layer metadata carry no copyright, licence or description text, the county GIS page read for D-301 gives no data terms, and no ArcGIS Online item covers the service |
| 42119 | Union | needs ruling | no terms found: the service and layer metadata carry no copyright, licence or description text, and none of the county GIS organisation's public ArcGIS Online items covers the service; its open-data hub carries CC-BY-SA but lists only a request form |

## Rows that do not clear, and their freeze-3 role

| GEOID | County | Class | Counted from | Freeze-3 role |
|---|---|---|---|---|
| 42003 | Allegheny | needs ruling | WPRDC property-assessments datastore | own eligible lots and lot room; lot-count fit (urban), eligible_k_urban, between-state variance; lot-room fit (urban); lot-size cap bins (lever 2, validation/lot_size_cap_bins.json) |
| 42013 | Blair | not reachable | Blair County GIS server (Parcels_Basic_External) | single-unit check (reported only; the model does not use it) |
| 42021 | Cambria | restricted | Cambria county AGOL (Surface Owners) | none (no usable count) |
| 42027 | Centre | needs ruling | Centre County OpenData MapServer (ParcelsPlus) | single-unit check (reported only; the model does not use it) |
| 42039 | Crawford | needs ruling | Crawford County CivQuest_Public MapServer | none (no usable count) |
| 42043 | Dauphin | needs ruling | PASDA Dauphin parcels | single-unit check (reported only; the model does not use it) |
| 42049 | Erie | not reachable | Erie County GIS server (TaxParcel049_Final_WFL1) | own eligible lots and lot room; lot-count fit (suburban), eligible_k_suburban, between-state variance; lot-room fit (suburban); lot-size cap bins (lever 2, validation/lot_size_cap_bins.json) |
| 42055 | Franklin | restricted | Franklin county FC_TaxRecords | none (no usable count) |
| 42071 | Lancaster | restricted | Lancaster county hub layer (Parcels_HUBnew) | single-unit check (reported only; the model does not use it) |
| 42085 | Mercer | restricted | Mercer County Land_Records_Publishing MapServer | single-unit check (reported only; the model does not use it) |
| 42087 | Mifflin | not reachable | Mifflin County hosted parcels (parcels_101326) | locked single-unit unit (not in final_accuracy.json) |
| 42109 | Snyder | needs ruling | Snyder land records (Union County GIS server) | single-unit check (reported only; the model does not use it) |
| 42119 | Union | needs ruling | Union land records (Union County GIS server) | single-unit check (reported only; the model does not use it) |
| 42125 | Washington | needs ruling | Washington county AGOL (Parcels_Tyler_Viewer) | none (no usable count) |
| 42133 | York | restricted | PASDA York parcels 2022-09 | own eligible lots and lot room; lot-count fit (suburban), eligible_k_suburban, between-state variance; locked lot-room unit scored at freeze-3 |

Scored locked units found by the same rule as the validation: 49 lot-count and 43 lot-room, matching `validation/final_accuracy.json`.

## Validation before and after removal

Set (a), restricted: 42021, 42055, 42071, 42085, 42133. Set (b), all 16 rows that did not clear at the first review (restricted, needs ruling and unchecked): 42003, 42013, 42021, 42025, 42027, 42039, 42043, 42049, 42055, 42071, 42085, 42087, 42109, 42119, 42125, 42133. Set (c), the next version's removal set (D-302; every row not clear after the D-302 reading): 42003, 42013, 42021, 42027, 42039, 42043, 42049, 42055, 42071, 42085, 42087, 42109, 42119, 42125, 42133. Rows already marked restricted in the truth file (Cambria, Franklin) are already left out of every fit. The locked set is not rescored; York stays a locked lot-room unit scored at freeze-3.

| Figure | Committed (freeze-3) | Without (a) | Without (b) | Without (c), next version |
|---|---|---|---|---|
| Lot-count tuning counties | 193 | 192 | 190 | 190 |
| Lot-count tuning counties, rural | 112 | 112 | 112 | 112 |
| Lot-count tuning counties, suburban | 73 | 72 | 71 | 71 |
| Lot-count tuning counties, urban | 8 | 8 | 7 | 7 |
| States in the lot-count fit | 9 | 9 | 9 | 9 |
| Hide-one-county typical error, all | 4.91% | 4.91% | 4.95% | 4.95% |
| Hide-one-county typical error, rural | 6.52% | 6.52% | 6.52% | 6.52% |
| Hide-one-county typical error, suburban | 3.24% | 3.14% | 3.03% | 3.03% |
| Hide-one-county typical error, urban | 11.12% | 11.12% | 10.94% | 10.94% |
| Hide-one-state typical error, all | 5.84% | 5.86% | 5.84% | 5.84% |
| Hide-one-state typical error, rural | 8.84% | 8.84% | 8.84% | 8.84% |
| Hide-one-state typical error, suburban | 3.43% | 3.49% | 3.30% | 3.30% |
| Hide-one-state typical error, urban | 11.12% | 11.12% | 10.33% | 10.33% |
| eligible_k_rural | 0.9034 | 0.9034 | 0.9034 | 0.9034 |
| eligible_k_suburban | 0.9594 | 0.9603 | 0.9619 | 0.9619 |
| eligible_k_urban | 0.9007 | 0.9007 | 0.8906 | 0.8906 |
| Between-state variance | 0.006472 | 0.006506 | 0.006571 | 0.006571 |
| Within-state error pool, rural | 112 | 112 | 112 | 112 |
| Within-state error pool, suburban | 73 | 72 | 71 | 71 |
| Within-state error pool, urban | 8 | 8 | 7 | 7 |
| Lot-count pool with one state held out (smallest), rural | 57 (Indiana held out) | 57 (Indiana held out) | 57 (Indiana held out) | 57 (Indiana held out) |
| Lot-count pool with one state held out (smallest), suburban | 59 (Indiana held out) | 58 (Indiana held out) | 57 (Indiana held out) | 57 (Indiana held out) |
| Lot-count pool with one state held out (smallest), urban | 6 (Massachusetts held out) | 6 (Massachusetts held out) | 5 (Massachusetts held out) | 5 (Massachusetts held out) |
| Lot-room counties with acreage | 242 | 241 | 239 | 239 |
| Lot-room tuning counties, rural | 113 | 113 | 113 | 113 |
| Lot-room tuning counties, suburban | 77 | 77 | 76 | 76 |
| Lot-room tuning counties, urban | 9 | 9 | 8 | 8 |
| Lot-room pool with one state held out (smallest), rural | 59 | 59 | 59 | 59 |
| Lot-room pool with one state held out (smallest), suburban | 63 | 63 | 62 | 62 |
| Lot-room pool with one state held out (smallest), urban | 7 | 7 | 6 | 6 |
| Lot-room hide-one-county typical error, all | 2.27% | 2.27% | 2.19% | 2.19% |
| Single-unit check: tuning counties | 37 | 36 | 32 | 32 |
| Single-unit check: parcels per ACS single-unit home | 0.8738 | 0.8742 | 0.8598 | 0.8598 |

## Classes at risk

Minimum used in the repository: 5 errors in a density class pool (pipeline/eligible_lots.pooled_holdout_ranges, pipeline/e119_lots.MIN_POOL and pipeline/humming.loo_rows, where a held-out unit is scored only when its density class pool has at least 5 errors). The minimum counts of protocol v2 (validation/protocol_v2.json) and the Part A eligible-lot test (at least 10 counties) apply to test rows, not to these tuning classes.

- Committed: no class below or at the minimum
- Without (a): no class below or at the minimum
- Without (b): urban lot-count pool with one state held out 5, at the minimum of 5
- Without (c), next version: urban lot-count pool with one state held out 5, at the minimum of 5

## Next version (D-302; applied by D-334)

The next version, shown beside freeze-3, keeps only rows with clear terms: it removes set (c), 15 rows. Of the 16, it keeps Carbon, whose row holds no counts, so the next version's figures equal those without all 16.

Flag for the next version's validation report: the urban lot-count class sits at the minimum pool of 5 when a state is held out (Massachusetts).

Set (a) changes the lot-count and lot-room fits only through York; its figures equal the York diagnostic's (validation/accuracy/york_removal_diagnostic.json): yes.

Not changed: freeze-3 records, validation/eligible_lots_truth.json, the locked set, registered scores, assumptions/eligibility.yaml and validation/eligible_lots_validation.json.
