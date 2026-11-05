# ACCURACY-PARTC-AUDIT-PLAN.md: plan for the Part C parcel coverage audit (PA, 67 counties)

**Status (2026-10-25, D-290; Paul's rulings D-297).** Decisions 2 to 5 in §7 are ruled (recommendations 11 to 14 of the accuracy set), with clarification 2 on record-level data written into §3. Decision 1 (the audit method and output) was not among the items put to Paul and stays open. **Decision 1 approved and the audit run on 2026-10-25 (D-301): results in `docs/ACCURACY-PARTC-AUDIT-REPORT.md`.** The paragraph below describes the state before the run. No parcel record, owner field or data file was downloaded. A dry check read five terms and metadata pages (three counties) through the source guard (§6), and the D-297 WPRDC check read one more (§6).

**Goal (spec Part C.1).** For each of PA's 67 counties, record:
- whether open parcel and assessment data exist;
- under what terms;
- which of the five fields they carry: lot size, land value, building value, use, year built.

Then report which counties are usable for parcel-level work. The Part A parcel steps use the same list (`docs/ACCURACY-PARTA-REGISTRATION.md`).

**Starting point.** `data-catalog/pa-counties.md` (metadata-only check of 2026-10-14/15) already lists, for all 67 counties:
- **parcels:** 50 scriptable, 9 blocked, 8 none found;
- **licence class:** 35 open or disclaimer-only, 9 with no terms, 6 restrictive.

It did not record field presence or completeness, and it read PASDA terms from the catalog's summary of FGDC metadata. The dry check (§6) shows that this needs a second look for at least one county. The audit re-verifies every row and adds fields, completeness and vintage.

---

## 1. Sources checked per county (in this order)

1. **PASDA** (Pennsylvania Spatial Data Access, Penn State; https://www.pasda.psu.edu/). Read three things per county dataset:
   - the DataSummary page;
   - the FullMetadataDisplay page, for FGDC `Access_Constraints`, `Use_Constraints` and `Purpose`;
   - the PASDA site's own terms page.
2. **The county's official GIS or open-data portal**: hub item licence (`licenseInfo`), the county's GIS data policy page, and the REST service metadata.
3. **The county assessor's portal**, for the terms and whether bulk data are sold, need a form, or are open.
4. **Regional open-data hosts**: WPRDC for Allegheny (CC0 plus the WPRDC site data-use agreement) and OpenDataPhilly for Philadelphia (City of Philadelphia License).

**Excluded before any request (spec ground rule 5 and rule 3 of the instruction):**
- Commercial parcel aggregators: Regrid, CoreLogic, ATTOM, LightBox, ReportAll and similar.
- Esri-hosted restricted or subscriber services, and any item that answers "token required".
- Vendor-hosted county viewers whose terms bar bulk use: for example Westmoreland "authorized personnel only", or Lebanon's proxied viewer.
- Anything from Paul's separate parcel product. No code, data, lists or field maps from it are used.

## 2. Method (every request through the guard)

**Guard path.**
- Every URL goes through `pipeline/source_access.check()` and `pipeline/http`: project User-Agent, no email in any header, https only, robots.txt, the AI-agent rule and Crawl-delay (H24, D-272).
- The audit script registers each host with `register_gated()`, with the basis "Part C audit: terms, metadata and count queries only". This mirrors the law corpus gate.
- Per-dataset terms rows are recorded in `pipeline/access_extra.yaml` under `datasets:` (decision 3, approved, D-297). They are separate from its `hosts:` list, so a dataset row never clears a host for the guard, and a host basis never clears a dataset.

**Per county, the requests are:**

| Request | Purpose | Allowed under the standing parcel rule? |
|---|---|---|
| `https://<host>/robots.txt` | Robots and AI-agent rules | Yes (guard exemption) |
| Terms pages (portal terms, data policy, PASDA metadata) | Terms class | Yes |
| Layer metadata `<layer>?f=json` | Field names, types and aliases; max record count; whether statistics are supported | Yes (metadata) |
| `query?where=1=1&returnCountOnly=true&f=json` | Total parcels | Yes (count) |
| `query?outStatistics=[count of each field]` with the residential where clause | Non-null count per required field | Yes (aggregate) |
| `query?groupByFieldsForStatistics=<use field>&outStatistics=[count]` | Count by use code, to map single-family detached codes | Yes (aggregate) |
| `query?outStatistics=[min, max, avg of lot area, year built]` | Plausibility (units, sentinel values) | Yes (aggregate) |
| Record or geometry queries, owner fields | Not part of the audit (record-level use after the audit: §3) | **No** |

**Politeness.** At most 12 requests per county, honouring Crawl-delay, with one retry on reset, and the monthly bandwidth budget (`pipeline/bandwidth.py`).

**If a host refuses** (robots, AI-agent rule, or no statistics support): that county is recorded "not checked: <reason>". No workaround is attempted.

**Field mapping.** Each county's field names are mapped to the five targets by a reviewed table (alias plus definition from the metadata), never by guessing from values. Proposed mapping rules:

| Target | Accepted fields | Notes |
|---|---|---|
| Lot size | Land area in sq ft or acres (for example `Land_Squar`, `Land_Acres`, `ACRES`); otherwise geometry area **only** as a flagged fallback | Units confirmed from metadata and the min/max |
| Land value | Assessed or appraised land value (for example `APRLAND`) | A total-only field does not count |
| Building value | Assessed or appraised improvement value (for example `APRBLDG`) | Same |
| Use | Land-use or class code with a documented code list | The code list must separate detached homes (or be paired with a style field, as in D-042's truth rows) |
| Year built | Year built of the main structure | 0 or 1800-style sentinels counted as missing |

**Also recorded** (not required): frontage, living area, stories, and utility (water or sewer) fields, for Part A steps 3 and 7. Personal fields (owner and mailing names and addresses) are listed as present, for exclusion only.

## 3. Terms classes and how "usable" is decided

**Terms class** (from the text read, quoted under 15 words with URL and date):

| Class | Rule |
|---|---|
| open | An open licence (CC0, public domain, ODC-PDDL, City of Philadelphia License) or FGDC `Use_Constraints: None` with no restrictive purpose statement |
| disclaimer-only | Only as-is, no-warranty or no-liability language |
| unknown | No terms found on any of the sources in §1 |
| needs ruling | Text that may limit use without clearly barring it (for example "internal use", "illustration and demonstration purposes only"); sent to Paul |
| restricted | Fee, request form, signed agreement, login or token, no redistribution, internal use only, non-commercial only (the spec's DEP example) |

**Usable** for parcel-level work requires all four:
1. The terms class is open or disclaimer-only, or needs ruling and Paul has ruled it allowed.
2. The guard allows the host (robots and the AI-agent rule).
3. Count and statistics queries work keyless.
4. The fields pass the tier rule below.

| Tier | Fields (non-null share among residential parcels) | Vintage | Use |
|---|---|---|---|
| **P1, full pro forma** | Use ≥ 0.95; lot size, land value, building value and year built each ≥ 0.90 | Published within 3 years | Part C parcel pro forma, Part A steps 3 and 6 |
| **P2, physical fit only** | Use ≥ 0.95 and lot size ≥ 0.90 | Within 5 years | Part A steps 3 and 6; Part C lot-class calibration |
| **Not usable** | Anything less, or terms not cleared | | Lot-class estimates (Part C.4) |

**Sanity check.** A county's residential detached parcel count must fall within ±25% of ACS detached homes × k (D-042). Otherwise it is flagged and kept out until explained. The share cut-offs and the ±25% are judgment, approved (decision 2, D-297).

**Record-level parcel data in Part C (D-297, clarification 2).** Part C may use individual parcel records for a county only where the county's open data and terms allow it, as this audit decides (a usable county whose terms class is open or disclaimer-only, or needs ruling and was ruled allowed). Such records:
- stay local, under the git-ignored `data/` folder, and are never committed;
- carry non-personal fields only (the five target fields, the extra fields in §2 and geometry);
- never include owner or mailing names or addresses: those fields are not requested.

Part A stays on count and statistics queries only (`docs/ACCURACY-PARTA-REGISTRATION.md` §1).

## 4. Output format

**Machine-readable:** `validation/accuracy/partC_coverage_audit.json`, one object per county, all 67 counties, with these fields:

```
{"geoid": "42091", "county": "Montgomery",
 "candidates": [{"source": "PASDA", "dataset_url": "...", "metadata_url": "...", "service_url": "...",
                 "terms_class": "open", "terms_quote": "<15 words or fewer>", "terms_url": "...",
                 "terms_read_at": "2026-..", "robots": "allowed", "ai_agent_rule": "allowed",
                 "guard_basis": "...", "vintage": "2025-12", "parcels_total": 0,
                 "fields": {"lot_size": {"field": "...", "nonnull_share": 0.0},
                            "land_value": null, "building_value": null,
                            "use": {"field": "...", "code_list": "..."}, "year_built": {...}},
                 "extra_fields": ["frontage", "living_area", "stories", "utility"],
                 "personal_fields_present": ["owner", "mailing"],
                 "notes": "..."}],
 "chosen": 0, "tier": "P1|P2|not usable", "reason": "...", "checked_at": "..."}
```

- No parcel record, no owner value and no address appears in the file. Counts and shares only.
- Each candidate's terms row is also written into `data-catalog/catalog.json` (status `usable`, `pending_terms`, `blocked` or `restricted_not_used`). The catalog tests and the Rules Gate's email, phone and address scan apply to it.

**Human-readable:** `docs/ACCURACY-PARTC-AUDIT.md`:
- one table of 67 rows (county, source, terms class, the five fields, vintage, tier);
- totals by tier;
- the "needs ruling" list for Paul;
- the counties that changed class since the 2026-10-14/15 catalog check.

**Done when (spec C.1):** all 67 rows are filled (with "not checked: reason" allowed), the usable list is reported, and every needs-ruling item is put to Paul.

## 5. Restricted sources and naming

- **Restricted sources stay out:** commercial aggregators, Esri restricted services, and Paul's separate parcel product (§1). The catalog may list a restricted source only as `restricted_not_used`, as Rules Gate R12 requires.
- **Never named in repository documents:** Paul's separate parcel product (R13).

## 6. Dry check (three counties, terms and metadata pages only, 2026-10-25)

**How it ran.** A throwaway script outside the repository called `source_access.check()` and `pipeline.http.fetch_bytes()` for each URL. www.pasda.psu.edu was registered as a gated host with a dry-check basis.
- All five pages passed robots and the AI-agent rule.
- 203 KiB in total.
- No data request, no count query.
- The page copies stayed in the session scratch folder, not the repository.
- `pipeline.http` recorded the five fetches in the release archive (`validation/release_archive/__main__.json`, source id `__main__` after the script's module name; bytes under the git-ignored `data/archive/`), as every fetch is.

| County | Pages read | Terms found | Fields listed in metadata | Reading |
|---|---|---|---|---|
| Allegheny | WPRDC dataset page `property-assessments` | Licence CC0; plus the WPRDC site data-use agreement (use per the owner's licence; no transfer of ownership; as-is) | Not listed on the page (data dictionary to read in the audit) | **needs Paul's ruling** (D-297 check below): the agreement needs a click-through acceptance |
| Montgomery | PASDA DataSummary 1960; FullMetadataDisplay (Parcels 2025-12) | `Access_Constraints: None`, `Use_Constraints: None` | Land_Use_C, Land_Squar, Land_Acres, Frontage_F, Year_Built, Livable_Sq, Stories, Appraisal, Assessment (owner and site-address fields present) | open. Likely P2: no separate land and building value fields appear (to confirm by count queries) |
| York | PASDA DataSummary 1783; FullMetadataDisplay (Parcels 2022-09) | `Use_Constraints` say the data were developed solely for internal county use, plus as-is language; `Purpose`: "Intended for illustration and demonstration purposes only" | LUC, CLASS, ACRES, YRBLT, RES_LIVING, NUM_STORIE, UTILITY, APRLAND, APRBLDG, APRTOTAL (owner and mailing fields present) | **not allowed** (D-297); no contact with the county. The 2026-10-14 catalog classed it disclaimer-only and it feeds a truth row (D-042) and a locked lot-room unit; the removal from D-042 is held for Paul (D-297) because freeze-3 records depend on it |

**What the dry check taught the method:**
1. PASDA's DataSummary page carries no terms. Only the FGDC metadata page does, and its `Purpose` line can matter as much as `Use_Constraints`.
2. The guard records terms per host, not per dataset. data.wprdc.org passed on the basis recorded for the Pittsburgh permits dataset. The audit therefore records each dataset's own terms row and does not treat a host basis as clearance.
3. Metadata pages carry staff names, emails and phone numbers. The audit never copies them into the repository (catalog scan).

**WPRDC check (D-297, item 13; 2026-10-25).** One more page was read through the guard, the `property-assessments` dataset page (73,173 bytes, recorded in the release archive as source `__main__`). The WPRDC data-use agreement is embedded in that page as a dialog, so it was read there. No data, API or count request was made.
- The dialog states: "You must agree to the terms below to access the site."
- It closes with an "I Agree to the Terms of Use" button.
- The agreement takes effect on "signature or click through acceptance" and adds an indemnification clause.
- Its grant defers to the data owner's licence (CC0 for this dataset).

Access therefore needs a click-through acceptance step, so under D-297 WPRDC is **not accepted** and goes back to Paul: Allegheny is recorded as "needs Paul's ruling" (in `pipeline/access_extra.yaml` and above). The same agreement covers the WPRDC dataset already in `pipeline/sources.yaml` (the Pittsburgh building-permit summary), which Paul's ruling should also cover. Separately, the catalog records that WPRDC's robots.txt disallows `/api/` and `/datastore/dump/`, so the count queries in §2 would be refused there in any case.

## 7. Decisions for Paul (D-290) and rulings (Paul, 2026-10-25, D-297)

1. Approve the audit method (§1-§2) and output (§4). **Approved (Paul, 2026-10-25, D-301); the audit was run: `docs/ACCURACY-PARTC-AUDIT-REPORT.md`.**
2. The usable tiers and cut-offs (§3). **Approved.** Clarification 2 added: record-level parcel data in Part C only where a county's open data and terms allow, as this audit decides; kept local, never committed, non-personal fields only, no owner names (§3).
3. Per-dataset terms bases in `pipeline/access_extra.yaml`. **Approved and done:** `datasets:` rows for the three datasets checked so far (Allegheny, Montgomery and York).
4. WPRDC's site data-use agreement. **Ruling:** accepted only if no click-through is needed; otherwise back to Paul. **Checked: a click-through is needed, so it goes back to Paul (needs Paul's ruling).**
5. York County's PASDA parcels. **Not allowed;** removed from the D-042 validation set as a disclosed fix; no contact with the county. **Excluded from Part A and Part C now. The D-042 removal is held:** York's row feeds freeze-3 parameters and outputs and a locked lot-room unit scored once at freeze-3 (D-282), so it was not changed (D-297).
