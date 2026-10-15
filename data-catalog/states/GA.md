# Georgia (GA) — Data Card
**Assigned tier:** parcels T3 · zoning R · land use T4 · overall T3
**Primary portal(s):** Georgia GIO https://gio.ga.gov/ ; county servers
**On official challenge list:** no

## Parcels
Rows: GA-parcels-fulton (373,242; LUCode, ClassCode, LivUnits), GA-parcels-dekalb (246,422; USECD, RESYRBLT, BLDGAREA, ZONING), GA-parcels-statewide-gio (none). Cobb, Gwinnett, Chatham not probed (Gwinnett has MapServer parcels per search).
- Gap pass: Cobb (279,855; 'all rights reserved' wording), Gwinnett (309,818; as-is disclaimer only) and Chatham/SAGIS (125,326 for 2025 plus 1998-2024 vintages; 'available for public use and download') are scriptable. With Fulton and DeKalb that covers the five largest counties. Rows GA-parcels-cobb, -gwinnett, -chatham.

## Zoning
Georgia Zoning Atlas (UGA) is National Zoning Atlas related: restricted. DeKalb parcels carry a ZONING field.
- Gap pass: Not probed in this pass.

## Land use / land cover
NLCD (national) only; no state-specific land cover verified.
## Building permits (beyond Census BPS)
No statewide permit open data found (search only; unverified). Census BPS only.
## Transit (GTFS feeds for major agencies)
US-transit-marta: https://itsmarta.com/google_transit_feed/google_transit.zip HEAD 200, 18.6 MB.
## Other useful (housing inventory, assessments, state housing dashboards)
None.
## Restrictions & red flags
Owner fields in county layers. No licenses seen.
## Gaps and fallback plan
Cobb, Gwinnett, Chatham to be added.
## Notes for the tool (field mappings, quirks)
Fulton fields CamelCase; DeKalb has duplicate geometry for condos.
_Checked: 2026-10-14 by southeast (metadata only)_
_Gap pass: 2026-10-14 by gaps (metadata only)_
