# ACCURACY-PARTC-MULTISTATE-PLAN.md: Part C widened to states with open statewide parcel layers (E-187 draft registration, D-306)

**Status (2026-10-26, D-306).** This plan and the draft registration `validation/accuracy/partC_multistate_registration_DRAFT.json` were pushed before any record of an added state was acquired. **E-187 is report-only:** 8 states qualify (Pennsylvania and 7 added), against protocol 2.3's minimum of 10, so a PASS is impossible for the gated design (pass_possible false) and the hybrid cannot be adopted from it. E-187 is not entered in `validation/experiments.json`. No model code, model number, freeze-3 record or registered score changes. E-186 (Pennsylvania, D-305) is untouched.

**Paul's ruling (2026-10-26), verbatim:** "In parallel, widen Part C to other states that publish open statewide parcel layers, checked through the source guard (candidates to check include Wisconsin, Massachusetts, Utah, Vermont, New Jersey, Texas and North Carolina, excluding Raleigh, Wake and Durham and anything sealed), until protocol 2.3's 10-state requirement can be met; register any added states before acquiring their records, same acquisition rules as PA. Report which states qualify."

**Rules carried over.** Everything in `docs/ACCURACY-PARTC-PLAN.md` §7 and §10 (design, leakage rules, acquisition rules), D-297 clarification 2, D-258 (private), D-136, D-057 (locked units), D-294 and D-303 (protocol v2.3), D-305 (H0 to H4 approved as written).

---

## 1. Survey (phase 1, terms and field lists only)

Every page was read through the source guard (`pipeline/partc_multistate_survey.py`; each fetch with its UTC time, bytes and SHA-256 in `validation/accuracy/partC_multistate_evidence.json`): project User-Agent, no email in any header, https only, robots, the AI-agent rule and Crawl-delay, no login, token or click-through. A refusal stands and is recorded. The ArcGIS Online hosts (services*.arcgis.com) answer robots.txt with HTTP 403, which the guard treats as a refusal, so a layer served only there is not reachable. Terms were read from ArcGIS item pages on www.arcgis.com (which the guard allows), the publishers' own pages and the layer descriptions. Hand-reviewed entries: `validation/accuracy/partC_multistate_candidates.yaml`; the generated table with county counts: `validation/accuracy/partC_multistate_survey.json`.

**Qualifying bar (PA's usable bar):** clear terms (open or disclaimer-only), a reachable keyless layer whose count queries answer, a land-use field and a lot-size field; within a state, a county is usable at P2 or better (use non-null at least 0.95 among all parcels, lot size at least 0.90 among residential parcels; P1 adds land value, building value and year built) and its D-042 sanity check is not flagged.

| State | Layer | Terms | Fields (lot, land, building, use, year built) | Qualifies | Why |
|---|---|---|---|---|---|
| WI | Statewide Parcel Map V11, DNR copy (dnrmaps.wi.gov) | open | GISACRES (else DEEDACRES, ASSDACRES), LNDVALUE, IMPVALUE, PROPCLASS with AUXCLASS; no year built | yes | 72 counties; 39 usable (P2); 22 below P2; 11 flagged by D-042 and kept out |
| MA | MassGIS Property Tax Parcels | disclaimer-only | LOT_SIZE, LAND_VAL, BLDG_VAL, USE_CODE, YEAR_BUILT (from the standard; not read) | no | arcgisserver.digital.mass.gov robots answered HTTP 502 on every try; hosted copy on services1.arcgis.com |
| UT | UGRC Parcels LIR, per county | disclaimer-only | not read | no | services1.arcgis.com only; Open SGID needs a login |
| VT | VCGI standardized parcels | disclaimer-only | not read | no | services1 and dservices1.arcgis.com only (refused) |
| NJ | Parcels and MOD-IV Composite (maps.nj.gov) | disclaimer-only | CALC_ACRE, LAND_VAL, IMPRVT_VAL, PROP_CLASS, YR_CONSTR | yes | 21 counties; 4 usable (P1: Hunterdon, Morris, Salem, Union); 17 below the use or lot cut-off (parcels without a MOD-IV match) |
| TX | TxGIO StratMap Land Parcels | open | gis_area, land_value, imp_value, stat_land_use, year_built | no | the service refuses every query ("operation not supported"); bulk files on data.geographic.texas.gov (robots 403) |
| NC | NC OneMap parcels (services.nconemap.gov) | open | gisacres (else polygon area), landval, improvval, parusedesc, structyear | yes | 100 counties; Wake and Durham excluded; 50 usable (P2); 48 have no use code |
| MD | MD iMAP Parcel Points (mdgeodata.md.gov) | disclaimer-only | ACRES, NFMLNDVL, NFMIMPVL, LU, YEARBLT | yes | 24 jurisdictions; 22 usable (P1); Calvert and Baltimore City below the lot cut-off |
| NY | NYS Tax Parcels Public (gisservices.its.ny.gov) | disclaimer-only | CALC_ACRES, LAND_AV, TOTAL_AV, PROP_CLASS, YR_BLT | yes | 38 counties that permit public sharing; 32 usable (29 P1, 3 P2); the 5 NYC boroughs and Hamilton flagged by D-042 and kept out |
| DC | Owner Polygons (maps2.dcgis.dc.gov) | open (CC BY 4.0) | LANDAREA, PHASELAND, PHASEBUILD, USECODE; no year built | yes | one county-equivalent, P2; FIPS 11 counts as a state in the protocol (flagged) |
| MN | Opt-in open parcels (enterprise.gisdata.mn.gov) | open | acres_poly (else acres_deed, polygon area), emv_land, emv_bldg, useclass1, year_built | yes | 59 opt-in counties; Hennepin excluded; 37 usable (36 P2, 1 P1); 21 have no use class |
| CT | CAMA and Parcel Layer | open (CC0) | not read | no | services3.arcgis.com only |
| OH | Statewide parcels (OGRIP) | disclaimer-only | not read | no | maps.ohio.gov HTTP 500; geo1 and geo.oit.ohio.gov did not answer; ODNR robots disallow; current copy on services2.arcgis.com |
| WA | Geoportal Current Parcels | disclaimer-only | not read | no | services.arcgis.com; the state copy asks for a token (a login) |
| IN | Parcel Boundaries of Indiana Current | disclaimer-only | not read | no | the guard refused gisdata.in.gov (robots.txt redirected while being read) |
| CO | Colorado Public Parcels | needs ruling | landSqft, total value only, landUseCde | no | "Resale of this data is strictly forbidden": a redistribution limit, sent to Paul |
| MT | Montana Cadastral | not read | not read | no | robots.txt is an HTML page (refused); MT county-years from 2024 are sealed |
| VA, AR, NE, IA, TN, FL | statewide parcel services | not read | not read | no | VA robots disallow; AR redirects to a web page; NE and IA robots redirected while being read; TN robots 403; FL no copy off ArcGIS Online |
| DE, WV, RI, HI | statewide parcel layers | not read or disclaimer-only | no land-use field | no | cannot meet the bar |

**Qualifying: 7 added states** (WI, NJ, NC, MD, NY, DC, MN), **8 with Pennsylvania**, against 10. Even if Massachusetts and Ohio answer later, the count would reach exactly 10, with DC counted as a state. The three guard refusals for a robots.txt redirect (IN, NE, IA) and Colorado's no-resale clause are decisions for Paul (§6).

**Count-only queries** (returnCountOnly and grouped counts, no record) ran only where the terms cleared. The D-042 sanity check by county (residential parcels by the state's D-042 clause against ACS 1-unit homes × 0.930, or × 0.98 for single-unit clauses, within 25%) passed in every usable county with a clause (WI 39, NJ 4, MD 22, NY 32, DC 1). NC and MN use codes are set by each county (4,081 and 1,525 distinct values), so their check runs on the records after acquisition, and a flagged county is kept out until explained, as in Pennsylvania.

## 2. Design (E-187)

Same as E-186 (`docs/ACCURACY-PARTC-PLAN.md` §7 and §8) with states as the clusters:
- **Universe:** 196 counties in 8 states: Pennsylvania's 11 usable counties and the usable counties above (WI 39, NJ 4, NC 50, MD 22, NY 32, DC 1, MN 37).
- **Outcome, unit, candidate, benchmark:** as E-186 (BPS county units by building type 1, 2, 3-4, 5+; parcel-level against lot-class on the same parcels).
- **Time split:** fit outcome years 1995-2009; test 2010-2025 (origins 2009-2024, horizon 1). **Rows:** 12,544 (3,136 county-years × 4 types), counted from the geoid and year columns through `pipeline.sealed.read_county_permits`; no permit column read.
- **Thresholds:** H0 to H4 as approved for E-186 (D-305), unchanged; H0's 25% check is by state. R1 to R3 and S1 report only, plus R4 (each state alone; Pennsylvania against the added states).
- **Year-built gate:** as E-186. Year built is acquired into a separate gated file and read only through `read_year_built()`, which withholds every year at or after 2010 until the registered E-187 file records its scoring commit.
- **Seed** 20261026.

**Excluded whole:** Wake (37183) and Durham (37063), sealed by D-294; Hennepin (27053), a tuning retrocast (as E-184). Kent, Travis, Harris and Multnomah are in no qualifying state; Spokane and Montana are not in the universe. No other county in the universe is sealed. No sealed or locked path, or its history, was opened.

**Outcomes already seen (per state):** no state is blind.
- PA: P1 (2023-2025 2-4 counts), T3 and the freeze-3 baseline back-tests (E-186 disclosure).
- WI, NJ, MD, NY, DC: county permit totals in the test window read in the national baseline back-tests (E-058, E-108b, E-117).
- NC: county totals read in the national back-tests after D-284; the Raleigh case (Wake, Durham) was scored at freeze-3 and is excluded.
- MN: county totals read in the national back-tests; Hennepin (Minneapolis tuning retrocast) is excluded.
The result is labelled "tested on observed construction, not blind-tested".

## 3. Adequacy (protocol v2.3, counts only)

`uv run --frozen python validation/accuracy/partc_multistate_registration.py` builds the draft and runs `pipeline.protocol_v2.adequacy`.

| Component | Have | Need | Met |
|---|---|---|---|
| Independent periods | 4 | 4 | yes, no slack |
| Macro episodes covered | 4 | 3 | yes |
| States | 8 | 10 | **no** |
| Rows | 12,544 | 200 | yes |
| Calibration pooled: rows, clusters, periods | 12,544; 8; 4 | 100; 10; 3 | **no** (clusters) |

**pass_possible: false for the gated design.** So E-187 is **report_only** (stored adequacy pass_possible null); the registration check and the protocol scan pass. Groups (rural 6 states, suburban 7, urban 8, each size group 8) are below 10 clusters.

## 4. Acquisition (phase 3, after this plan was pushed)

The same rules as Pennsylvania (`docs/ACCURACY-PARTC-PLAN.md` §10), by extending `pipeline/partc_parcels.py`:
- only the kept fields fixed in the draft registration (`acquisition_multistate`) are requested (outFields), filtered by the usable counties; owner, mailing, site-address and sale fields are never requested; fields that encode recent construction (change, edit, revision and transform dates, permit codes, inspection dates, remodel years) are never requested; the write-time filter refuses any personal-looking name;
- no polygon is requested (`returnGeometry=false`): lot size comes from the layer's acreage or area attributes; the location steps are applied at county share, as in Pennsylvania until Part A's layers exist; point layers (MD) keep their coordinates;
- year built is requested in a separate key-and-year pass, kept out of the release archive and stored only in `data/partc_parcels/gated/`;
- pages are requested by object-id ranges (keyset), through the guard, with Crawl-delay and the 1-second per-host gap;
- records stay local (`data/partc_parcels/<geoid>/parcels.csv.gz`, git-ignored); only `validation/accuracy/partC_multistate_manifest.json` is committed (rows, field lists, bytes, SHA-256 of every page and file);
- **stops:** a guard refusal, HTTP 401/403, a token or login answer, an acceptance page, terms that differ from the survey, or an estimated fetch above about 2 GB for a state or 10 GB in all stops that state, and it is reported.

## 5. Sanity check

After each state: the record count is compared with the survey's count, and the D-042 ±25% check is run by county on the records. For NC and MN, whose use codes are set by each county, the residential rule is fixed in the draft before acquisition (`acquisition_multistate[].residential`): a use description naming a single-unit home (single, 1 unit, one family, SFR, SFD) without vacant, condominium, townhouse, mobile, seasonal or multi-unit words, against ACS 1-unit homes × 0.98, labelled approximate. A flagged county is kept out until explained.

## 6. Decisions for Paul

1. **E-187 gate.** 8 states qualify. A gated E-187 needs 2 more states. Options: (a) keep E-187 report-only; (b) a protocol amendment counting counties as clusters within states (196 counties would meet it); (c) re-try Massachusetts and Ohio later (both were unreachable today, not refused) and count DC as a state, which would reach exactly 10.
2. **Guard refusals for a robots.txt redirect** (Indiana, Nebraska, Iowa): the guard refuses a robots.txt that redirects while it is being read. Whether that rule should accept a same-host redirect is a guard decision; nothing was worked around.
3. **Colorado's no-resale clause:** allowed for local, private use or not.
4. **Counties flagged by D-042** (11 in WI, NYC's five boroughs and Hamilton in NY): explain and admit, or keep out.

## 7. Acquisition results (phase 3, after the push, D-306)

The draft registration was pushed at 2026-10-26T12:55:20Z (commit 94280f0b; draft SHA-256 421466115f5dcb53a25962a63f1bd8a831624557f2d1024f84c29e20041cc652) before any record of an added state was requested. All 7 added states were acquired under section 4; every county's record count equals the survey's count. Details: `validation/accuracy/partC_multistate_manifest.json`.

| State | Counties | Rows | Requests | Fetched | Stored | Year built (gated) | D-042 sanity by county |
|---|---|---|---|---|---|---|---|
| DC | 1 | 137,400 | 69 | 28.2 MiB | 2.9 MiB | no | 1 of 1 pass (0.859) |
| MD | 22 | 2,115,292 | 2,138 | 1,028.8 MiB | 63.5 MiB | yes | 22 of 22 pass (0.980 to 1.134) |
| MN | 37 | 1,943,856 | 1,982 | 694.8 MiB | 67.6 MiB | yes | 19 of 37 pass; 18 flagged (approximate rule; 11 at 0: no use text the rule reads) |
| NC | 50 | 3,580,305 | 1,484 | 1,409.8 MiB kept (1,566.1 MiB with the discarded partial county) | 113.1 MiB | yes | 14 of 50 pass; 36 flagged (approximate rule; 30 at or near 0: county codes such as "R" or "RESIDENTIAL" the rule does not read; 6 above 1.25) |
| NJ | 4 | 417,377 | 838 | 152.4 MiB | 9.2 MiB | yes | 4 of 4 pass (0.891 to 1.001) |
| NY | 32 | 2,957,913 | 148 | 1,167.5 MiB | 73.4 MiB | yes | 32 of 32 pass (0.768 to 1.227) |
| WI | 39 | 2,099,728 | 2,119 | 582.8 MiB | 53.3 MiB | no | 39 of 39 pass (0.750 to 1.196) |

In all: 13,251,871 rows, 8,778 requests, about 5.1 GiB fetched (no state above 2 GB, under 10 GB in all) and 382.9 MiB stored, plus the gated year-built files. No refusal, acceptance step or terms change. **One transient stop:** North Carolina's run stopped in Mecklenburg when a page came back as something other than JSON (not a refusal); the rerun kept the 25 complete counties by their recorded SHA-256, fetched the rest again, and the earlier stop is kept in the manifest. No year-built distribution was looked at (one header check of a gated file showed its two column names and a pre-2010 value).

**Counties kept out by the pre-registered D-042 rule:** 36 in NC and 18 in MN, flagged by the approximate use-text rule, are kept out until explained, as in Pennsylvania. With them out, the usable universe is 142 counties (PA 11, WI 39, NJ 4, NC 14, MD 22, NY 32, DC 1, MN 19) in the same 8 states, so the protocol's state count and E-187's report-only status are unchanged. Explaining the NC and MN rule misses (most are counties whose use code the text rule cannot read, not missing parcels) is a decision for Paul (§6, item 5).

**Decision for Paul (added to section 6), item 5. NC and MN counties flagged by the approximate residential rule** (§7): accept a per-county code list reviewed by hand (D-136 permits a rule applied the same way everywhere, not a per-county exception), or keep them out.

## 8. Amendment 1 (dated, before any score): the D-042 residential-use mapping

`validation/accuracy/e187_amendment_1.json` was pushed at 2026-10-26T15:14:01Z (commit c4059fde; SHA-256 d8da882d2ce1159afecb4095203b11c717c18892117a50d6191bdd5fcbcce8d1) before the sanity check was run again. The registration file is unchanged and nothing is scored. The new rules come from the layers' code descriptions and field documentation only, with no outcome, year-built or recent-construction field:
- **NC:** a use description naming a residence or dwelling, without vacant, lot, condominium, mobile, multi-unit, commercial, exempt or agricultural words, and building value above 0.
- **MN:** the same on the use class and dwelling type, with class 1a, 4bb and seasonal 4c12 included (ACS counts seasonal homes).
- **NY:** ORPTS class 260 (seasonal residences) added for every county, and MapPLUTO detached one-family building classes for the five NYC boroughs.
- **WI is unchanged:** its 11 flagged counties fall short for a different cause (homes on agricultural or other classes), not an unread code.

**Results (rule applied to every county of the state):**

| State | Pass before | Pass now | Admitted | Lost | Still out, with reason |
|---|---|---|---|---|---|
| NC | 14 of 50 | 31 of 50 | 18 | Camden (no building value) | Cherokee, Duplin, Mitchell, Surry (no use description the rule reads: only "Vacant"/"Improved" or numeric codes); Camden, Halifax, Sampson, Union (no building value in the layer); Columbus (0.32) and Hertford (0.04) (residence classes not separable); Bladen (0.735); Bertie, Greene, Lincoln, Montgomery, Pender, Rutherford, Warren, Wilson (1.26 to 1.64: residential classes include other improved parcels) |
| MN | 19 of 37 | 23 of 37 | 10 | Fillmore, McLeod, Mille Lacs, Otter Tail, Waseca, Wright (no building value) | Crow Wing, Houston, Itasca, Jackson, Koochiching, Lake of the Woods (numeric county codes, no code table in the layer); Morrison (no building value); Aitkin (1.28) |
| NY | 32 of 32 | 33 of 33 | Hamilton (1.009; acquired after its count check, 12,947 rows) | none | Bronx 0.35, Kings 0.45, New York 0.03, Queens 0.68, Richmond 0.71 (count-query check under the D-042 NYC classes; most one-family homes there are not detached) |

**Usable universe now:** 164 counties in the same 8 states: PA 11, WI 39, NJ 4, NC 31, MD 22, NY 33, DC 1, MN 23. The state count, pass_possible (false) and report-only status are unchanged.

MA and OH were re-tried through the guard at 15:01Z, 15:16Z and 15:36Z: MA robots.txt HTTP 502, Ohio HTTP 500 or no answer each time, so neither could be surveyed.

The building-value condition removed seven counties that passed before. Whether to apply it only where a county publishes building values would need a second dated amendment, so it is left as a decision (§6).

## 9. Amendment 2 (dated, before any score): building values only where published

`validation/accuracy/e187_amendment_2.json` was pushed at 2026-10-26T15:38:46Z (commit 94d98295; SHA-256 d47220e177b50856a214833097faf5f9bf919c23a01ef44000a08ea16584f7eb) before the re-run. In NC and MN the building-value condition now applies only where the county's layer publishes building values (at least 1% of its records above 0); elsewhere amendment 1's use-text rule applies alone. Nothing else changed; no outcome, year-built or recent-construction field was read and no gated file was opened.

| State | Pass before | Pass now | Admitted | Lost | Still out |
|---|---|---|---|---|---|
| NC | 31 | 31 | none | none | 19: the four counties without building values now count too many (Camden 1.26, Halifax 2.27, Sampson 1.53, Union 1.29: their residential classes include vacant lots); the other 15 as in section 8 |
| MN | 23 | 29 | Fillmore 0.949, McLeod 1.010, Mille Lacs 1.157, Morrison 0.852, Waseca 0.979, Wright 1.122 | none | 8: Otter Tail 1.29 and Aitkin 1.28 (above the band); Crow Wing, Houston, Itasca, Jackson, Koochiching, Lake of the Woods (numeric codes without a code table) |

**Usable universe now:** 170 counties in 8 states: PA 11, WI 39, NJ 4, NC 31, MD 22, NY 33, DC 1, MN 29. E-187 stays report-only.

## 10. D-310: guard redirects, Nebraska, Iowa, Indiana, Colorado and DC (amendment 3)

**Paul (2026-10-26), verbatim:** "Redirects: (b), follow up to 5 redirects within the same organisation's domain, log every hop, refuse any that leave it; this only lets the survey read terms, not admit states. 2. Colorado: (b), keep it out. 3. DC: (c), count it as defined, but any pass must also hold with DC left out; disclose it as a single-county state."

**Guard change** (`pipeline/source_access.py`):
- A robots.txt that redirects is now followed by hand for up to 5 hops.
- Each hop must stay within the same organisation's domain. That is the registrable domain; with no public-suffix library in the dependencies, the rule is the last two labels, or three under a two-letter country code with a generic second level, or four under a US locality suffix.
- Each hop must be https (http to https on the same host is allowed).
- Every hop is logged to `outputs/logs/robots_redirects.jsonl`.
- A hop that leaves the domain, a downgrade, or a sixth hop is refused.
- The survey reads terms pages the same way (`pipeline/partc_multistate_survey.py`), recording each hop in the evidence file. A state is still admitted only if it clears the bar.

**Re-survey of the three states refused before:**
- **Nebraska qualifies.**
  - gis.ne.gov/robots.txt redirects once within ne.gov, and the rules allow the project User-Agent.
  - Terms are disclaimer-only: "This information is for general use and analysis, but the authority of this information lies with the counties."
  - Fields: GIS_Acres (lot size), Land_Value, Improvements_Value, Property_Parcel_Type (use; code table in Title 350 Chapter 10 section 005.02) and BuildingYear (gated). Vintage 2025.
  - 93 counties. Lancaster has no parcel type and Sioux's use share is 0.91, so both fall below the use cut-off. 15 western and Sandhills counties are flagged by D-042 (0.31 to 0.75) and kept out. That leaves 76 usable counties, with D-042 ratios 0.76 to 1.19 under the code table's single-family improved clause.
- **Indiana does not qualify.** Its robots.txt redirects within in.gov in 4 hops to the portal home page, an HTML page, so the rules are unreadable and the guard refuses.
- **Iowa does not qualify.** Its robots.txt is read after one same-domain redirect, but the parcel service answers "not started" and no other parcel service is listed.

**Colorado** is recorded as out: terms that are not clearly open stay out (D-310).

**DC** counts as a state, as protocol v2.3 defines states. Any PASS must also hold with DC left out: each gating component is scored with and without DC's rows and passes only if both pass. DC is a single-county state (one county-equivalent, 11001), and every E-187 report says so.

**Amendment 3** (`validation/accuracy/e187_amendment_3.json`, built by `validation/accuracy/partc_multistate_amendment3.py`) adds Nebraska's acquisition entry (same field lists, rules and stops) and the DC rule. It was pushed before any Nebraska record was requested.
- **Universe:** 246 counties in 9 states (PA 11, WI 39, NJ 4, NC 31, MD 22, NY 33, DC 1, MN 29, NE 76).
- **Against 10:** 9 states with DC, 8 without.
- **Gate:** pass_possible false for the gated design either way, so E-187 stays report-only.

**Nebraska acquisition (after amendment 3 was pushed):**
- 966,777 rows, equal to the survey in all 76 counties.
- 1,040 requests; 486.3 MiB fetched, 37.3 MiB stored; year built gated.
- No refusal, acceptance step or terms change.
- D-042 by county: 76 of 76 pass (0.762 to 1.192).

## 11. D-313: ten states excluding DC, MA and OH retries, further states (amendment 4)

**Paul (2026-10-26), verbatim:** "On E-187: since passes must also hold without DC, confirm that a full pass needs 10 states excluding DC; keep retrying Massachusetts and Ohio periodically and report any further open statewide parcel layers."

**Confirmed (amendment 4, `validation/accuracy/e187_amendment_4.json`).**
- The scoring without DC is a scoring in its own right, so protocol 2.3's adequacy minimums apply to it unchanged: 10 states for the time-series component and 10 clusters for pooled calibration.
- A full PASS therefore needs 10 states excluding DC (11 counting DC).
- Amendment 3 implied this without saying it in words. Amendment 4 says it, and was pushed at 2026-10-26T17:29:57Z (commit 9492f6d1; SHA-256 1b72a1e3f261ae3868344478b0ea66cd64f9d335c8c7019314c35dce551193c2).
- **Current count:** 8 states excluding DC (PA, WI, NJ, NC, MD, NY, MN, NE), 9 with DC. pass_possible is false either way; E-187 stays report-only.

**MA and OH retries** (`validation/accuracy/partC_ma_oh_retries.json`, one row per attempt):
- **MA:** robots.txt answered HTTP 502 every time (this run: 17:25Z, 17:50Z and 18:10Z).
- **OH:** maps.ohio.gov answered again from 17:25Z, but its statewide parcel service answers "Token Required" (a login, not accepted). There is no other parcel service in its folders, and geo1 and geo.oit.ohio.gov still do not answer.

**Further states** (same bar, same guard):
- **New Hampshire:** the parcel mosaic is reachable and carries a state land-use code and polygon area. Its licence says the data are "for estimation/planning purposes only", a purpose statement of the kind the audit plan sends for a ruling. It is not clearly open, so it stays out (D-310), and it is listed for Paul.
- **Maine:** the cadastral folder needs a token.
- **Oregon:** the tax-lot service offers maps only, with no queries.
- **Nevada:** restricted ("cannot be shared outside the department") and has no use field.
- **Idaho:** the service answers HTTP 404.
- **Alaska and California:** found only on ArcGIS Online.
- **Kansas, Kentucky, Michigan, South Carolina, Georgia, Arizona, Oklahoma, Mississippi, Louisiana, Alabama, North Dakota, South Dakota, Wyoming and New Mexico:** no open statewide parcel service on a state host. Arizona's statewide layer is a commercial vendor's cache and Mississippi's copy is a private firm's; both are out.
- **No new state qualifies.** Montana (sealed from 2024), Spokane and the excluded counties and tuning markets were not used.
