# D-042 truth set terms review

**Diagnostic, not applied.** Freeze-3 records, the truth file, the locked set and the registered scores are unchanged. Figures are read from `validation/accuracy/truth_terms_review.json`, made by `validation/accuracy/truth_terms_review.py`; a test checks that this page is rendered from that file.

## Terms classes

436 rows: 35 in Pennsylvania and 401 in other states.

| Class | Pennsylvania | Other states | All |
|---|---|---|---|
| clear | 19 | 401 | 420 |
| restricted | 5 | 0 | 5 |
| needs ruling | 5 | 0 | 5 |
| unchecked | 6 | 0 | 6 |

Rows outside Pennsylvania come from statewide layers whose terms are recorded in the data catalog as usable (open licence, or a disclaimer, citation or acknowledgement request only); none needed a terms page read. Pennsylvania rows use the Part C coverage audit (D-301) entry for the service each row was counted from.

Differences from the classes given in the request:

- Mercer (42085) is restricted, not unchecked: the Part C entry for the service the row was counted from (Land_Records_Publishing) is restricted
- Cumberland (42041) is clear, not unchecked: the Part C entry for the service the row was counted from (Parcels_Basemap/42) is disclaimer-only
- Carbon (42025) is unchecked: the Part C entry for its county server is unknown; the row holds no counts
- Lancaster (42071) and Washington (42125) rows were counted from county layers the audit did not read; their classes come from the audit's PASDA entries for the same county parcels, as the request gave

## Rows that do not clear, and their freeze-3 role

| GEOID | County | Class | Counted from | Freeze-3 role |
|---|---|---|---|---|
| 42003 | Allegheny | needs ruling | WPRDC property-assessments datastore | own eligible lots and lot room; lot-count fit (urban), eligible_k_urban, between-state variance; lot-room fit (urban); lot-size cap bins (lever 2, validation/lot_size_cap_bins.json) |
| 42013 | Blair | unchecked | Blair County GIS server (Parcels_Basic_External) | single-unit check (reported only; the model does not use it) |
| 42021 | Cambria | restricted | Cambria county AGOL (Surface Owners) | none (no usable count) |
| 42025 | Carbon | unchecked | Carbon County GIS server (Parcels_Universal) | none (no usable count) |
| 42027 | Centre | needs ruling | Centre County OpenData MapServer (ParcelsPlus) | single-unit check (reported only; the model does not use it) |
| 42039 | Crawford | needs ruling | Crawford County CivQuest_Public MapServer | none (no usable count) |
| 42043 | Dauphin | needs ruling | PASDA Dauphin parcels | single-unit check (reported only; the model does not use it) |
| 42049 | Erie | unchecked | Erie County GIS server (TaxParcel049_Final_WFL1) | own eligible lots and lot room; lot-count fit (suburban), eligible_k_suburban, between-state variance; lot-room fit (suburban); lot-size cap bins (lever 2, validation/lot_size_cap_bins.json) |
| 42055 | Franklin | restricted | Franklin county FC_TaxRecords | none (no usable count) |
| 42071 | Lancaster | restricted | Lancaster county hub layer (Parcels_HUBnew) | single-unit check (reported only; the model does not use it) |
| 42085 | Mercer | restricted | Mercer County Land_Records_Publishing MapServer | single-unit check (reported only; the model does not use it) |
| 42087 | Mifflin | unchecked | Mifflin County hosted parcels (parcels_101326) | locked single-unit unit (not in final_accuracy.json) |
| 42109 | Snyder | unchecked | Snyder land records (Union County GIS server) | single-unit check (reported only; the model does not use it) |
| 42119 | Union | unchecked | Union land records (Union County GIS server) | single-unit check (reported only; the model does not use it) |
| 42125 | Washington | needs ruling | Washington county AGOL (Parcels_Tyler_Viewer) | none (no usable count) |
| 42133 | York | restricted | PASDA York parcels 2022-09 | own eligible lots and lot room; lot-count fit (suburban), eligible_k_suburban, between-state variance; locked lot-room unit scored at freeze-3 |

Scored locked units found by the same rule as the validation: 49 lot-count and 43 lot-room, matching `validation/final_accuracy.json`.

## Validation before and after removal

Set (a), restricted: 42021, 42055, 42071, 42085, 42133. Set (b), restricted, needs ruling and unchecked: 42003, 42013, 42021, 42025, 42027, 42039, 42043, 42049, 42055, 42071, 42085, 42087, 42109, 42119, 42125, 42133. Rows already marked restricted in the truth file (Cambria, Franklin) are already left out of every fit. The locked set is not rescored; York stays a locked lot-room unit scored at freeze-3.

| Figure | Committed (freeze-3) | Without (a) | Without (b) |
|---|---|---|---|
| Lot-count tuning counties | 193 | 192 | 190 |
| Lot-count tuning counties, rural | 112 | 112 | 112 |
| Lot-count tuning counties, suburban | 73 | 72 | 71 |
| Lot-count tuning counties, urban | 8 | 8 | 7 |
| States in the lot-count fit | 9 | 9 | 9 |
| Hide-one-county typical error, all | 4.91% | 4.91% | 4.95% |
| Hide-one-county typical error, rural | 6.52% | 6.52% | 6.52% |
| Hide-one-county typical error, suburban | 3.24% | 3.14% | 3.03% |
| Hide-one-county typical error, urban | 11.12% | 11.12% | 10.94% |
| Hide-one-state typical error, all | 5.84% | 5.86% | 5.84% |
| Hide-one-state typical error, rural | 8.84% | 8.84% | 8.84% |
| Hide-one-state typical error, suburban | 3.43% | 3.49% | 3.30% |
| Hide-one-state typical error, urban | 11.12% | 11.12% | 10.33% |
| eligible_k_rural | 0.9034 | 0.9034 | 0.9034 |
| eligible_k_suburban | 0.9594 | 0.9603 | 0.9619 |
| eligible_k_urban | 0.9007 | 0.9007 | 0.8906 |
| Between-state variance | 0.006472 | 0.006506 | 0.006571 |
| Within-state error pool, rural | 112 | 112 | 112 |
| Within-state error pool, suburban | 73 | 72 | 71 |
| Within-state error pool, urban | 8 | 8 | 7 |
| Lot-count pool with one state held out (smallest), rural | 57 | 57 | 57 |
| Lot-count pool with one state held out (smallest), suburban | 59 | 58 | 57 |
| Lot-count pool with one state held out (smallest), urban | 6 | 6 | 5 |
| Lot-room counties with acreage | 242 | 241 | 239 |
| Lot-room tuning counties, rural | 113 | 113 | 113 |
| Lot-room tuning counties, suburban | 77 | 77 | 76 |
| Lot-room tuning counties, urban | 9 | 9 | 8 |
| Lot-room pool with one state held out (smallest), rural | 59 | 59 | 59 |
| Lot-room pool with one state held out (smallest), suburban | 63 | 63 | 62 |
| Lot-room pool with one state held out (smallest), urban | 7 | 7 | 6 |
| Lot-room hide-one-county typical error, all | 2.27% | 2.27% | 2.19% |
| Single-unit check: tuning counties | 37 | 36 | 32 |
| Single-unit check: parcels per ACS single-unit home | 0.8738 | 0.8742 | 0.8598 |

## Classes at risk

Minimum used in the repository: 5 errors in a density class pool (pipeline/eligible_lots.pooled_holdout_ranges, pipeline/e119_lots.MIN_POOL and pipeline/humming.loo_rows, where a held-out unit is scored only when its density class pool has at least 5 errors). The minimum counts of protocol v2 (validation/protocol_v2.json) and the Part A eligible-lot test (at least 10 counties) apply to test rows, not to these tuning classes.

- Committed: no class below or at the minimum
- Without (a): no class below or at the minimum
- Without (b): urban lot-count pool with one state held out 5, at the minimum of 5

Set (a) changes the lot-count and lot-room fits only through York; its figures equal the York diagnostic's (validation/accuracy/york_removal_diagnostic.json): yes.

Not changed: freeze-3 records, validation/eligible_lots_truth.json, the locked set, registered scores, assumptions/eligibility.yaml and validation/eligible_lots_validation.json.
