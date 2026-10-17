# Grand Rapids Housing NOW!: share of SFD lots newly opened to 2-4 unit buildings (blind derivation)

**Estimate (v2):** P10 = 5%, P50 = 9.5%, P90 = 14.5% of single-family-detached lots. v1 (5 / 9 / 14) is kept as blind_share_derivation_v1.json.

## What counts as "allowed"
A use counts as allowed if it is permitted by right or by administrative approval. A Special Land Use (SLU), which needs a discretionary Planning Commission hearing, does not count. The result barely depends on this choice. Before the reform, converting an existing house in LDR into more units was prohibited outright, unless the house was over 5,000 sq ft and then only by SLU.

## Method
1. **Baseline (ordinance as last amended July 24, 2018).**
   - MDR: attached single-family, new two-family and multiple-family were all permitted by right. 2-4 unit buildings were already allowed on MDR lots.
   - LDR: attached single-family was SLU; new two-family was SLU; multiple-family was SLU or not permitted, with a 20,000 sq ft total minimum in MCN/MON (waivable in TN).
   - SFD conversions (Sec. 5.2.07.B and 5.9.20.C) were barred except for houses over 5,000 sq ft, by SLU.
2. **What the bundle changes for existing SFD lots.**
   - 14 ft width and ADU items (2018-69, 2019-11): no 2-4 unit effect.
   - Removal of the 20,000 sq ft minimum (2018-69): applies to TN only. Multi-family stays SLU in LDR and was already by right in MDR, so nothing new by right.
   - Rows of up to 4 (2018-69): by right in LDR within 500 ft of TBA, TOD, TCC or C zones, but **only on a vacant lot with no demolition**; otherwise SLU. An occupied SFD lot does not qualify, so this channel adds about 0.
   - Corner-lot conversion (2019-09): new in LDR. In MDR, duplexes were already allowed, so MDR corners do not count.
   - Density bonus (2019-10): changes per-unit lot area for qualifying projects, not which districts allow 2-4 units. Adds about 0.
3. **Formula:** share = LDR share of SFD lots x corner share x dimensional eligibility (+ about 0 from rows).
4. **Factor ranges (triangular), all judged:**
   - LDR share of SFD lots: 0.70-0.92 (mode 0.83).
   - Corner share: 0.08-0.20 (mode 0.13), from grid blocks of about 10-16 lots per face plus the curvilinear MCN/MON areas.
   - Eligibility under site and placement standards: 0.55-1.0 (mode 0.88). Two-family minimum lot areas exceed the corner SFD minimums, though the drafts offered a block-median alternative.
5. **Result:** the Monte Carlo gives 6.8% / 9.2% / 12.1%. I widened this to 5% / 9% / 14% because I could not read the adopted 2019-09 text directly.

## Sources (all public, pre-cutoff unless they are reform text; retrieved through web.archive.org copies of grandrapidsmi.gov)
- Zoning Ordinance Ch. 61, last amended 2018-07-24: baseline use table, conversion bans, dimensional tables.
- Public-hearing resolution memo, 2018-02-20: proposed amendments, PC changes, baseline statements.
- Attachment 1 amendment analysis for the 2018-01-25 PC hearing: buffer zones and section references.
- HAC Zoning Strategies presentation, Nov 2017: baseline confirmation; 77% of residential lots are at least 5,000 sq ft.
- LDR parcels near TBA maps, Nov 2017, and the citywide 500 ft buffer map, Feb 2018: qualitative block and lot geometry; buffer extent.
- WMCAT feedback report and presentation (Oct 2018) and Housing NOW! FAQ (Jan 2018): corner-lot clause scope; conversions contemplated.
- COW worksheet, 2018-11-27: which items advanced, which needed more work, which were deferred.
- Dec 18, 2018 agenda action request and ordinance text (the reform itself): adopted 2018-69 provisions, including the vacant-lot condition on rows.
- 2019-09 content: taken from the task statement; I could not retrieve the full text.

## Measured vs judged
- **Measured (from ordinance text):** district permission status before and after; the vacant-lot and no-demolition limit on rows; the TN-only removal of the 20,000 sq ft minimum; dimensional minimums.
- **Judged:** the LDR share of SFD lots, the corner share, the eligibility rate, and the exact scope of 2019-09. I found no pre-cutoff parcel counts. The 2018 "Data Compendium for Informed Housing Policy: Zoning" could not be located.

## Confidence
Low to moderate. The channel logic is solid, but all three multiplying factors are judged.

## Blindness statement
I accessed none of the following: post-cutoff outcomes (permits, construction, news on results); city reports dated after 2018-12-17, other than reform/adoption text; Minneapolis 2040 results; zoning-atlas files; Mercatus files; Google Maps or Mapbox; the project repository.

One web-search summary showed a snippet from a post-cutoff Planning Commission annual report describing the content of the 2019-09 rule. I did not open that report and used no outcome information from it.

## v2 update: the TN-MDR channel
**(1) Pre-reform text.** In the July 2018 ordinance (Table 5.5.06.A), multi-family in TN-MDR needed a 20,000 sq ft total lot. TN lots could reduce it only by Special Land Use (Sec. 5.5.06.B.4.b). MCN-MDR (20,000) and MON-MDR (25,000) are unchanged by 2018-69. So on an ordinary TN-MDR lot, only a duplex was allowed by right. Even the duplex usually needed a lot 30% above the block median.

**What still binds after 2018-69.** Four rules were left unchanged:
- 80 ft minimum lot width for multi-family in TN-MDR, with no median alternative;
- Sec. 5.9.20.B: multi-family only on Regional, Major or Collector streets, or within 200 ft of a Regional or Major street, unless the Planning Commission waives it;
- Sec. 5.9.20.C: no SFD-to-multi-family conversion, so the house must be demolished and rebuilt;
- 1,250 sq ft per unit.

Typical TN lots are 33-50 ft wide, so the width rule excludes most of them.

**(2) TN-MDR estimate (judged; no pre-cutoff count found):**
- TN-MDR share of SFD lots: 5-20% (mode 11%);
- share of those at least 80 ft wide: 3-20% (mode 8%);
- share meeting the location rule: 25-70% (mode 45%).

Channel is about 0.5% of city SFD lots (P10 0.3%, P90 1.0%).

**(3) Combined.** LDR corners and TN-MDR lots are separate districts, so the channels add without double counting. Monte Carlo gives 7.4% / 9.8% / 12.8%, widened to **5% / 9.5% / 14.5%**.

**What changed and why.** The estimate rises by about half a point. The removed 20,000 sq ft minimum was binding on TN-MDR lots, but the unchanged width, location and conversion rules stop it from opening most ordinary lots.

Under the strict reading (a lot that already allowed a duplex is not "new"), the TN-MDR channel is 0 and v1 stands.

Correction to the v1 wording: MDR allowed 2-4 unit buildings as a use by right, but dimensional rules constrained them on ordinary lots.
