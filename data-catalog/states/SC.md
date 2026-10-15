# South Carolina (SC) — Data Card
**Assigned tier:** parcels T3 · zoning T4 · land use T4 · overall T3
**Primary portal(s):** SC RFA https://rfa.sc.gov/ ; SC DNR arcweb.dnr.sc.gov
**On official challenge list:** no

## Parcels
Row: SC-parcels-none. No statewide parcels verified. DNR SC_County_Parcel_Viewers FeatureServer is non-geometry. Charleston and Greenville county services not located.
- Gap pass: Charleston County `PARCELS_W_ATTR` 197,772 parcels (SC-parcels-charleston) and Horry County OpenData Parcels 302,406 geometry-only (SC-parcels-horry) are public ArcGIS REST; no license text found (unknown). Greenville and Richland sell parcels under a signed data-release agreement (R). Statewide SCDOT SC_Parcels MapServer (per-county layers) requires a token, so unusable (SC-parcels-scdot-statewide).

## Zoning
No statewide government zoning layer found (web search only; unverified). Use county layers where scriptable; otherwise T4 national.
- Gap pass: Horry unincorporated zoning MapServer exists (SC-zoning-horry, 2018, stale, disclaimer-only). Charleston, Greenville, Richland zoning not found.

## Land use / land cover
NLCD (national) only; no state-specific land cover verified.
## Building permits (beyond Census BPS)
No statewide permit open data found (search only; unverified). Census BPS only.
## Transit (GTFS feeds for major agencies)
Not researched.
## Other useful (housing inventory, assessments, state housing dashboards)
None.
## Restrictions & red flags
Only paid aggregators found.
## Gaps and fallback plan
Needs a second pass for county ArcGIS services.
## Notes for the tool (field mappings, quirks)
Unverified: result of search only.
_Checked: 2026-10-14 by southeast (metadata only)_
_Gap pass: 2026-10-14 by gaps (metadata only)_
