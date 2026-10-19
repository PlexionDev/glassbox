# Grand Rapids: pre-reform parking minimum (correction before pre-registration, D-210)

**Old input:** the production default for `parking_spaces_required_per_unit`: 1.5 (uniform 1.0-2.0, set for Pennsylvania).

**New input:** 2 spaces per two-family home, fixed (`overlay.yaml`). Both values are inputs, not outcomes.

**Source:** City of Grand Rapids Chapter 61 Zoning Ordinance, edition "Last Amended October 23, 2018" (city PDF created 2018-11-16). This is before the 2018-12-17 as-of date and before Ordinance 2018-69 (adopted 2018-12-18).
- Table 5.10.04.C, two-family dwelling: 1.5 per unit in the TN-TCC/TN-TOD and TN-MDR/TN-TBA/MCN-TOD/MON-TOD columns; 2.0 in all other districts.
- Archived copy: http://web.archive.org/web/20190217211511/https://www.grandrapidsmi.gov/files/assets/public/departments/development-center/files/starting-and-running-a-business/zoning-ordinance.pdf (captured 2019-02-17).
- The 12-15-15 edition (Table 5.10.04.E) gives the same 2.0 for two-family homes in all other districts: http://web.archive.org/web/20160910043150/http://grcity.us:80/design-and-development-services/Planning-Department/Documents/ZONING_ORDINANCE_Last_Amended_12-15-15_WEB_LINKS.pdf

**Why 2.0:**
- The case's lot share comes almost entirely from LDR corner lots, which fall under "all other districts".
- TN-MDR lots carry about half a point of the share. They required 1.5 per two-family home and 1.25 per multiple-family home, but they are not weighted in (judgment, small).
- **Building size (flagged for Paul):** the model prices mostly 3-4 unit buildings in this case (cap 4). The ordinance classes those as multiple-family: 1.5 per home plus 0.25 per bedroom above 2, in all other districts. 2.0 follows the two-family channel that carries the lot share; 1.5-2.0 is the alternative.

**Blindness:** a blind reviewer read only Wayback index listings and the two archived city ordinance PDFs. It opened no news, reports or permit data.
- One search summary mentioned post-2018 parking-policy changes. Its sources were not opened.
- No Grand Rapids permit or production figure was seen.
