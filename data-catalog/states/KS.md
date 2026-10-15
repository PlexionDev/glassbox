# Kansas (KS) — Data Card
**Assigned tier:** parcels T4 · zoning T4 · land use T4 · overall T4
**Primary portal(s):** DASC https://www.kansasgis.org ; data.kansasgis.org (403 to automated HEAD)
**On official challenge list:** no

## Parcels
- No state-run statewide parcel service confirmed. DASC reportedly distributes county appraisal data (unverified). Wyandotte County parcels exist but under a confidentiality agreement.

- Gap pass: no tier change. Johnson County AIMS REST (FreeData2, 283 layers) has no parcel or zoning layer; parcels are purchase-only via DDR (KS-parcels-johnson). Wyandotte parcels carry a confidentiality/no-redistribution agreement (KS-parcels-wyandotte, restricted). Sedgwick service returned a WAF 'Request Rejected' to automated access (KS-parcels-sedgwick, unverified). data.kansasgis.org (DASC) 403 recorded again, not re-requested.

## Zoning
- None found.

- Gap pass: Sedgwick 'Public_Op_Zoning' probe returned only a 1-feature critical-areas layer; Wichita zoning layer not found (KS-zoning-wichita).

## Land use / land cover
- Kansas irrigated cropland 2007 (KBS) found; not housing relevant.

## Building permits (beyond Census BPS)
- Wichita west-side permit item only (not probed).

## Transit (GTFS feeds for major agencies)
- Not checked.

## Other useful (housing inventory, assessments, state housing dashboards)
- Not checked.

## Restrictions & red flags
- data.kansasgis.org 403: no access attempt beyond HEAD.

## Gaps and fallback plan
- Fallback: Johnson/Shawnee/Sedgwick county portals (unverified).

## Notes for the tool (field mappings, quirks)
- Follow-up probe of DASC catalog recommended.

_Checked: 2026-10-14 by midwest (metadata only)_
_Gap pass: 2026-10-14 by gaps (metadata only)_
