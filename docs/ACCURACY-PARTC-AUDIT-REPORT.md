# ACCURACY-PARTC-AUDIT-REPORT.md: Part C parcel coverage audit, Pennsylvania, summary (D-301, D-302, D-304, D-305)

**Status (2026-10-25).** Paul approved the method and output of `docs/ACCURACY-PARTC-AUDIT-PLAN.md` (decision 1) and started the audit (D-301). All 67 counties have a row. This is a terms, metadata and field-list audit with count-only queries. No parcel record, geometry, owner value or address was requested or kept, no agreement was accepted, and no county was contacted.

**Ruling (D-302, 2026-10-26).** Paul: "Allegheny, Centre, Crawford, Dauphin and Washington are not allowed for Part C". The five carry the tier "not allowed (D-302)" in the JSON, the generated table and their catalog rows. None of them was usable before the ruling, so the usable list is unchanged: 11 counties.

**Ruling (D-304, 2026-10-26).** Paul: "Franklin is not allowed for Part C, consistent with the other counties sold under signed terms". Franklin carries the tier "not allowed (D-304)" in the JSON, the generated table and its catalog row (PA-parcels-franklin: restricted_not_used, licence_ok no). It was not usable before the ruling (needs ruling), so the usable list is unchanged: 11 counties. No county needs a Part C terms ruling now.

**Ruling (D-305, 2026-10-26).** Paul: "Keep Cumberland usable; record the distinction from Franklin." The distinction: Cumberland County publishes its own open parcel service (gis.ccpa.net) with a disclaimer only. That the county also sells packaged countywide data does not restrict that free county service. Franklin's free copy was on PASDA, a third-party host, while the county itself licenses the same data only under signed terms. So Franklin is not allowed (D-304) and Cumberland stays usable. The same note is in Cumberland's catalog row (PA-parcels-cumberland).

**Files.**
- `validation/accuracy/partC_coverage_audit.json`: the plan §4 output, one object per county (candidates, terms class, fields with non-null shares, vintage, tier, sanity check, evidence).
- `docs/ACCURACY-PARTC-AUDIT.md`: the 67-row table, generated from the JSON.
- `validation/accuracy/partC_candidates.yaml`: the hand-reviewed reading per county (sources, terms class and basis, field map, residential clause).
- `validation/accuracy/partC_evidence.json`: every request with URL, UTC access time, bytes and SHA-256 (the bytes are kept by the release archive under the git-ignored `data/archive/partc_coverage_audit/`, listed in `validation/release_archive/partc_coverage_audit.json`).
- `validation/accuracy/partC_counts.json`: the count-query results.
- `pipeline/access_extra.yaml` `datasets:`: one terms row per dataset checked (77 new rows; the `hosts:` list is unchanged).
- `data-catalog/catalog.json`: each county's PA parcel row carries the audit result.
- Code: `pipeline/partc_coverage_audit.py` (fetch, counts, build); tests in `tests/python/test_partc_coverage_audit.py`.

**How it ran.** Every request went through `pipeline/source_access.check()` and `pipeline.http`: project User-Agent, no email in any header, https only, robots.txt, the AI-agent rule and Crawl-delay. Each host was registered with the audit basis. During the run the audit machine tried IPv4 addresses first, because its IPv6 connections timed out. This changed name-resolution order only, and the committed module leaves resolution to the system. In all, 395 requests to 74 hosts were recorded: 343 answered (about 15 MB), 31 were refused by the guard, 16 failed on the network and 5 returned an HTTP error. Only 59 of the 395 were queries, and every one was count-only or a single max() statistic. The residential clause for each count is the one D-042 already reviewed (`validation/eligible_lots_truth.json`). Code meanings are as D-042 recorded them, several of them inferred, as its notes say.

## 1. Counts by tier

| Tier | Counties | Count |
|---|---|---|
| P1, full pro forma | Cumberland, Philadelphia | 2 |
| P2, physical fit only | Adams, Bedford, Bradford, Bucks, Butler, Forest, Indiana, Montgomery, Venango | 9 |
| Not usable | the other 50 (below) | 50 |
| Not allowed (D-302) | Allegheny, Centre, Crawford, Dauphin, Washington | 5 |
| Not allowed (D-304) | Franklin | 1 |

**Usable for parcel-level work (11 counties).**
- **Cumberland (P1).** The county's own property-assessment service on gis.ccpa.net. The county GIS page carries a disclaimer-only text, and the county's open-data item uses the same text as its licence. All five fields are at least 0.98; the latest edit is 2026-10-23. Sanity ratio 1.08. The open-data copy itself sits on ArcGIS Online, which the guard refuses (§4). The county also sells packaged countywide data; that sale does not restrict its free service, which is what Part C reads (D-305: the distinction from Franklin, whose county licenses its data only under signed terms).
- **Philadelphia (P1).** OpenDataPhilly OPA properties, queried by Carto SQL counts. City of Philadelphia License, which the plan classes as open; acceptance is by browsing, with no click-through. All five fields are at least 0.998. The sanity ratio of 0.46 is flagged but explained: Philadelphia is rowhouse-dominant and ACS over-reports detached homes (D-042 found 0.43).
- **The nine P2 counties.**
  - Adams, Bradford and Venango: use and lot size only.
  - Bucks, Forest and Indiana: no year-built field.
  - Montgomery: total appraisal only, with no separate land and building values.
  - Bedford: has all five fields, but its 2023-07 vintage is older than three years.
  - Butler: vintage 2023-04 and no year built. Its lot size comes from geometry area in degrees, a flagged fallback (plan §2).
  - All nine passed the sanity check, with ratios from 0.90 (Bedford) to 1.10 (Forest).

**Not allowed (5, D-302).** Allegheny (before the ruling: terms clear but no use field; WPRDC kept out, D-299), and Centre, Crawford, Dauphin and Washington (before the ruling: needs Paul's ruling, §2).

**Not allowed (1, D-304).** Franklin (before the ruling: needs Paul's ruling, §2): the county sells its GIS data under a signed Terms and Conditions of Use.

**Not usable (50), by first reason.**
- **Terms clear but the fields fail (14).** No land-use or class field in the published layer: Blair, Cambria, Columbia, Erie, Fayette, Fulton, Lehigh, Lycoming, Mercer, Mifflin, Monroe, Montour, Perry, Warren.
- **Restricted (15).**
  - Fee, request form or agreement: Beaver, Lebanon, Luzerne, Potter, Tioga, Wayne, Westmoreland, Greene, Schuylkill.
  - No redistribution, non-commercial or internal-use terms: Berks, Chester, Juniata, Lancaster, Wyoming.
  - York: not allowed (D-297, D-299).
- **Needs Paul's ruling (0).** Franklin was ruled not allowed (D-304); Centre, Crawford, Dauphin and Washington were ruled not allowed (D-302).
- **Terms clear but no residential clause (1).** Carbon: its terms are disclaimer-only, confirmed (D-302) from the county GIS organisation's ArcGIS Online item for the service, but LandUseCode has no published code table, so D-042 defined no residential clause and the plan §3 count queries cannot be run.
- **Terms unknown (7).** No terms were found on any source read, so not usable under plan §3: Clinton, Delaware, Lackawanna, Lawrence, Northampton, Snyder, Union. Five of them publish rich county assessment services (§3).
- **Not reachable (9).** Cameron, Clarion, Clearfield, Huntingdon, McKean, Northumberland, Pike, Sullivan, Susquehanna (§4).
- **No official parcel source found (4).** Armstrong, Elk, Jefferson, Somerset.

## 2. Counties needing Paul's ruling

No count query was run for these (plan §2: counts only where the terms clear). **D-302 (2026-10-26):** Centre, Crawford, Dauphin and Washington are not allowed for Part C, and so is Allegheny. **D-304 (2026-10-26):** Franklin is not allowed for Part C either, consistent with the other counties sold under signed terms. The readings below are kept as the record the ruling was made on.

1. **Centre.** The county GIS Data Policy says every user of county GIS data must accept a GIS Data License Agreement, which is not published online. Digital data are otherwise sold from a cost sheet. If allowed, the OpenData parcels layer could reach P2 at most (total value only, no year built).
2. **Crawford.** The county open-data item says "Upon using any of the data ... you agree to the following disclaimer". The linked disclaimer PDF returns HTTP 404, so its text was not read. The public service describes itself as the unrestricted version, and the full dataset is sold at cost. If allowed, the fields could reach P2 (no year built).
3. **Dauphin.** The PASDA metadata reads "For reference use only.", plus no-warranty language. If allowed: P2 at most (no year built; vintage 2022-05).
4. **Franklin.** The PASDA copy states no access or use constraints. The county GIS page, however, offers its GIS data for personal and business use only by purchase, under a signed Terms and Conditions of Use (free for academic use). If allowed: P2 at least (year built present; the land and building value fields are not documented).
5. **Washington.** The PASDA metadata says use of the data is acceptance of binding county terms, with no click-through. The user also indemnifies the county if it passes the data on. A ruling would not change the tier: the layer has no use field.

**WPRDC (Allegheny)** needs a click-through, so it is not accepted (D-297), and Paul has since ruled to keep it out (D-299). No Allegheny County publication of assessment fields outside WPRDC was found. The county's own open-data parcels (gisdata.alleghenycounty.us, disclaimer-only) carry boundaries and acreage only.

## 3. Terms unknown, with rich fields (no contact made)

Northampton, Lawrence, Carbon, Lackawanna, Snyder and Union publish county assessment services carrying most of the five fields. Clinton carries values and acreage but no use field, and Delaware's layer carries boundaries only. None of these eight showed terms on any page the audit could read (Carbon's terms were later confirmed disclaimer-only from its ArcGIS Online item, D-302; see §1):
- Carbon's and Lackawanna's county sites redirect to a CMS host whose robots.txt disallows the project User-Agent.
- Clinton's site answers robots.txt with HTTP 403.
- Northampton's site fails TLS hostname checks.
- Lawrence, Snyder, Union and Delaware publish no data terms on the pages read.

They stay "unknown", and not usable, until terms are found on the county's own pages.

## 4. Not reachable

- **ArcGIS Online hosted layers.** services*.arcgis.com answers robots.txt with HTTP 403 to the project client. The guard treats unreadable robots rules as a refusal (D-217 rule 3), and no workaround was tried.
  - This removes the only source for Cameron, Huntingdon, Sullivan and Susquehanna.
  - It also blocks the hosted open-data copies for Cumberland, Crawford, Lancaster, Washington, Greene, Lehigh and Schuylkill.
  - Item metadata on www.arcgis.com remained readable.
- **County servers.**
  - Clarion: the host does not resolve.
  - Clearfield: robots.txt answers HTTP 500, twice.
  - McKean: the server timed out.
  - Northumberland and Blair: the TLS certificate chain does not verify, and verification was never switched off.
  - Pike and Erie: robots.txt redirects within the host, which the guard refuses.
  - Mifflin's county service has moved.

## 5. Changes since the 2026-10-14/15 catalog check

- **Lancaster: open/disclaimer to restricted.** The PASDA metadata bars reproduction or redistribution without permission and states an illustration-and-demonstration-only purpose.
- **York: to not allowed** (D-297).
- **Dauphin, Franklin, Washington, Centre, Crawford: open/disclaimer to needs ruling** (§2).
- **Carbon, Snyder, Union: open/disclaimer to unknown** for the county services. The PASDA copies stay disclaimer-only but carry no use field. Carbon's county service: back to disclaimer-only, confirmed (D-302); still not usable (no residential clause).
- **Armstrong: restricted (unverified) to unknown.** No county GIS source was found.
- **Allegheny: WPRDC to kept out** (D-297, D-299). The county's own boundaries are disclaimer-only.
- **Read as restricted:** Luzerne, Potter, Lebanon, Tioga, Wayne, Westmoreland and Beaver. The catalog listed their licence class as open/disclaimer, with parcels blocked; their sale terms, forms or agreements read as restricted, and the parcels stay blocked.
- **Mercer.** The county's CAMA service is restricted (sold under a signed internal-use agreement). The PASDA copy is disclaimer-only, with fields redacted.
- **New source: Cumberland's county assessment service** (P1).

The catalog rows changed status as follows:
- Carbon, Centre, Crawford, Dauphin, Franklin and Washington: usable to pending_terms.
- Centre, Crawford, Dauphin and Washington: pending_terms to restricted_not_used, licence_ok no (D-302); Allegheny's PASDA parcels row keeps its disclaimer-only status, with the D-302 note.
- Franklin: pending_terms to restricted_not_used, licence_ok no, with a D-304 note.
- Armstrong: restricted_not_used to pending_terms.
- Lancaster and York: usable to restricted_not_used.

No model input reads these statuses.

## 6. Limits

- **Share basis.** The shares are among the D-042 residential clause, and several of those code meanings were inferred by D-042, as its notes record. The use share is over all parcels.
- **Vintage.** Vintage is the PASDA publication month. For Cumberland and Philadelphia it is the latest edit or assessment date, from one max() statistic each.
- **Live services.** A county service can change after 2026-10-25.
- **Terms discovery.** County terms pages were found from county home and GIS pages. A county may publish terms elsewhere.
- **Use of the 11 usable counties.** Part C may use them at record level only under D-297 clarification 2: local, never committed, non-personal fields only, no owner names.
