# Grand Rapids: pre-reform parking minimum (correction before pre-registration, D-210)

**Old input:** the production default for `parking_spaces_required_per_unit`: 1.5 (uniform 1.0-2.0, set for Pennsylvania).

**New input (D-210 amendment, replacing the first D-210 value of 2.0):** 1.51 spaces per home, fixed (`overlay.yaml`). This is the ordinance requirement for each building type the model represents, weighted by the model's own building mix. All three values are inputs, not outcomes.

**Source:** City of Grand Rapids Chapter 61 Zoning Ordinance, edition "Last Amended October 23, 2018" (city PDF created 2018-11-16). This is before the 2018-12-17 as-of date and before Ordinance 2018-69 (adopted 2018-12-18).
- Table 5.10.04.C, two-family dwelling: 1.5 per unit in the TN-TCC/TN-TOD and TN-MDR/TN-TBA/MCN-TOD/MON-TOD columns; 2.0 in all other districts.
- Archived copy: http://web.archive.org/web/20190217211511/https://www.grandrapidsmi.gov/files/assets/public/departments/development-center/files/starting-and-running-a-business/zoning-ordinance.pdf (captured 2019-02-17).
- The 12-15-15 edition (Table 5.10.04.E) gives the same 2.0 for two-family homes in all other districts: http://web.archive.org/web/20160910043150/http://grcity.us:80/design-and-development-services/Planning-Department/Documents/ZONING_ORDINANCE_Last_Amended_12-15-15_WEB_LINKS.pdf

**How 1.51 is built (D-210 amendment):**
- Values from the "All Other Zone Districts" column of Table 5.10.04.C. These are the LDR lots that carry almost all of the case's lot share.
  - Two-family dwelling (2-unit buildings): 2.0 per unit.
  - Multiple-family dwelling (3-4 unit buildings): 1.5 per unit. The extra 0.25 per bedroom above 2 is left out (judgment).
- The 2015 edition gives the same two values.
- The model's building mix for this case is an input: homes per project from `mm_units_per_project` (triangular 2 / 4 / 6), rounded and held to 2-4 by the case's 4-home cap.
  - 2-unit buildings: probability 0.03125.
  - 3-unit: 0.25.
  - 4-unit: 0.71875.
- Weighted by homes: (0.0625 x 2.0 + 3.625 x 1.5) / 3.6875 = 1.508, recorded as 1.51.
- TN-MDR lots carry about half a point of the share. They required 1.5 per two-family and 1.25 per multiple-family home, and are not weighted in (judgment, small).

**Blindness:** a blind reviewer read only Wayback index listings and the two archived city ordinance PDFs. It opened no news, reports or permit data.
- One search summary mentioned post-2018 parking-policy changes. Its sources were not opened.
- No Grand Rapids permit or production figure was seen.
