# Raleigh TC-5-20: blind derivation of the share of single-family lots newly opened to a 2-unit building

**Status:** proposed, awaiting Paul (2026-10-19). Feeds `place_sf_only_share` in overlay.yaml.

**Estimate:** P10 = 40%, P50 = 60%, P90 = 80% of single-family lots, if a duplex counts as a 2-unit building. If only 3-4 unit buildings counted, the share would be about 0.5% / 1.5% / 4% (R-10 apartments on 7,500 sq ft lots and wider).

## Who and how
- The derivation was done on 2026-10-19 by a separate reviewer.
- The reviewer was barred from this repository, from permit data, from GIS downloads, from news and from any outcome.
- Admissible sources:
  - the TC-5-20 ordinance and its adoption record;
  - City of Raleigh documents dated on or before the as-of date, 2020-12-31.
- Reconstructing the baseline:
  - The pre-reform rules come from the struck text of the ordinance's UDO redline and from the staff report's "currently / no change" statements.
  - web.archive.org could not be used, so no pre-2021 UDO edition was read directly.

## Sources
1. **TC-5-20 ordinance text** as presented to City Council on 2021-07-06 (UDO redline, 30 pp.): https://cityofraleigh0drupal.blob.core.usgovcloudapi.net/drupal-prod/COR22/TC-05-20.pdf
   - Gives the after-reform rules.
   - Its struck text gives the baseline.
   - The codified adopted text (263-TC-451) was not retrieved, so floor amendments cannot be ruled out.
2. **Planning Commission certified recommendation CR# 13018** with the TC-5-20 staff report (signed 2021-05-25): https://go.boarddocs.com/nc/raleigh/Board.nsf/files/C47SYU750345/$file/20210706TC-5-20CRandStaffReport.pdf
3. **TC-5-20 case page:** https://engage.raleighnc.gov/L7455
   - Gives the case summary and the Planning Commission date.
   - It holds no outcome data.
4. **City adopted-text-changes list:** used only to confirm 263-TC-451, adopted 2021-07-06 and effective 2021-08-05 (search-result text only).
5. **2030 Comprehensive Plan, Section 3 Land Use** (no printed edition date; PDF created 2019-03-11, maps dated 2018-02-26, so taken as the 2019 update; only its 2014 and 2016 figures were used, as context): https://cityofraleigh0drupal.blob.core.usgovcloudapi.net/drupal-prod/COR22/CPUSection03Land%20Use.pdf
   - Table LU-1 (2016): single-family residential parcels and acres.
   - Share of residential land zoned single-family only (2014).
   - Share of land under conditional-use zoning.
   - Low Density Residential roughly matches R-2 to R-6.

## What the ordinance changes (measured from the text)
| District | Two-unit living before | Two-unit living after | Other changes |
|---|---|---|---|
| R-1 | not allowed | not allowed | none |
| R-2 | conservation developments only; 2 units/acre | permitted on any lot meeting detached-house minimums (20,000 sq ft) or a lot of record | units-per-acre cap removed; townhouses in conservation developments only |
| R-4 | conservation developments only; 4 units/acre | permitted on 10,000 sq ft or a lot of record | cap removed; townhouses in compact or conservation developments |
| R-6 | permitted, but 6 units/acre needed about 14,500 sq ft | permitted on 6,000 sq ft or a lot of record | cap removed; **townhouses by right** (4,500 sq ft per unit); apartments in conservation only |
| R-10 | permitted, but 10 units/acre needed about 8,700 sq ft (the old intent statement said 6,000 sq ft, the old table 4,000) | permitted on 4,000 sq ft or a lot of record (the 6,000 sq ft clause is struck) | cap removed; townhouses 3,000 sq ft per unit; **apartments on 7,500 sq ft, 80 ft wide, 2,500 sq ft per unit** (was 15,000 sq ft, 100 ft) |
| mixed-use (RX, OX, NX, CX) | attached house on 6,000 sq ft | 4,000 sq ft | apartment minimum lot 10,000 down to 7,500 sq ft |

Changes that are not mainly about two-unit homes:
- **ADUs:** one per lot, allowed since TC-16-19 (effective 2020-07-22). TC-5-20 only exempts them from lot area per unit.
- **Parking:** minimums are unchanged. Article 7.1 is not amended.
- **Not enacted by TC-5-20:** cottage courts (the term predates TC-5-20 in the key and intent statements; no cottage-court standard is added or changed, checked on the rendered redline), tiny houses and conversions of existing houses.
- **Lots of record:** Sec. 10.3.5 lets a two-unit house go on a lawful lot of record that is short of the minimums.
- **Compact and conservation developments:** minimum site sizes are replaced by open-space thresholds.
- **Ground-floor-elevation minimums:** repealed.

## Factors (all judged)
- **Context only:** single-family residential parcels, Comprehensive Plan Table LU-1 (2016); the count frames the factors but does not enter the product.
- **F1:** share of single-family lots zoned R-2, R-4, R-6 or R-10 (not R-1, planned or mixed-use): 0.75-0.92, mode 0.85.
- **F2:** share not blocked by conditional-use zoning conditions, which still bind: 0.65-0.92, mode 0.80.
- **F3:** share meeting the dimensional standards or a lot of record: 0.85-0.99, mode 0.95.
- **F4:** share not already able to hold two units: 0.92-0.98, mode 0.95.
- **Product:** about 0.60 at the modes. The reviewer gave P10 0.40 and P90 0.80. The overlay fits a triangular distribution to those quantiles: min 0.24, mode 0.60, max 0.96 (P10 0.40, P50 0.60, P90 0.80). The fitted bounds lie outside the factor-product range (0.38-0.82); that is the cost of matching the 80% range with a triangle.

## Maximum units in one new building on a typical lot
- R-2, R-4 and R-6: 2. R-6 townhouses are Census 1-unit buildings.
- R-10: usually 2. Sometimes 3, and 4 on lots of 10,000 sq ft and 80 ft or wider.
- Proposed case setting `middle_max_units` = 2 (judgment). The R-10 3-4 unit channel is left out, so the model runs low on it (small).

## Confidence
- **After-reform rules:** high. The residual risk is that the codified text differs from the version presented on 2021-07-06.
- **Baseline:** medium-high. It is inferred from the struck text.
- **Share:** low-medium. No pre-2021 count of lots by district was found, and conditional zoning is the largest unknown.

## Blindness statement (the reviewer's)
**Accessed:** the sources above and search-result lists.

**Not accessed:** this repository, git, permit data, GIS downloads, news or think-tank pages, and Durham or Wake outcomes.

**Snippet exposures:** search results showed a few snippets the reviewer did not open or use:
- a city-linked page with recent ADU permit totals;
- a third-party zoning-map site with current acreage;
- titles and snippets from news outlets, advocacy and association pages, and city page titles about Missing Middle metrics and Missing Middle 2.0. Their visible text was about policy and lawsuits, with no 2-4 unit construction counts.

None was used. When the reviewer listed its own scratch folder, the listing showed project-like folder names; none was opened.

**This session:** the session that wrote this file read only the reviewer's report. It did not read any outcome, and it did not run the model.
