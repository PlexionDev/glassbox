# Data catalog

What housing-relevant data exists for every state, how it can be fetched, and under what license. It feeds the **State Data Availability Ledger** (what data was available in each state and what the tool used) and the Data Provenance document.

## Files
| File | What it holds |
|---|---|
| `ledger.md` | **State Data Availability Ledger**: per state, the data tier, the tier the tool runs at, and the open, pending-terms and restricted sources |
| `recommendations.md` | Tier counts, biggest gaps, fallback strategy, Pennsylvania county summary, demo-state ranking, open questions |
| `coverage-matrix.md` | State × data type (parcels, zoning, land use, local permits, GTFS) → tier or availability |
| `catalog.md` | Index of every catalogued dataset, by state |
| `catalog.schema.json` | JSON Schema for one catalog row (25 fields) |
| `catalog.json`, `coverage-matrix.json` | Machine-readable versions (authoritative), validated against `catalog.schema.json`; see *Machine-readable files* below |
| `national.md` | National datasets that cover every state (the T4 floor) |
| `official-list-audit.md` | Link-by-link audit of the organizers' Official Data List (11 states) |
| `pa-counties.md` | Pennsylvania: all 67 counties (parcels, zoning, land use, license class) |
| `licensing-flags.md` | Every dataset whose license is restricted, unknown or not usable, with the reason |
| `city-permits.md` | City building-permit portals checked for permit-level truth (W2, D-107): licence, ADU/conversion/unit fields, usable or not and why |
| `not-usable.md` | Sources rejected as core inputs (paid, login, form, or terms forbid our use) |
| `states/XX.md` | One card per state and DC |

## Tiers
T1 = statewide scriptable parcels **and** zoning/land use with a usable license · T2 = statewide parcels or land use, no zoning · T3 = county patchwork · T4 = national data only · R = data exists but is restricted (the tool treats it as T4). Every state runs at T4 at minimum.

## Method (metadata only)
- Checked 2026-10-14/15. **No dataset was downloaded and no record values were stored.** The only requests made were HEAD requests, ArcGIS layer metadata (`?f=json`), record counts (`returnCountOnly=true`), ArcGIS item / Socrata view / CKAN package metadata, license and terms pages, and robots.txt.
- All requests went through one fetch helper. It identified itself with the project's data-recon user agent (under the project's earlier name), waits at least 1.1 s between requests to the same host, backs off on HTTP 429/5xx, and refuses row queries and file downloads. Total: about 2,100 requests.
- No logins, forms, tokens or CAPTCHAs were used. Sources behind them are recorded as blockers.
- **robots.txt disclosure:** a few metadata requests were sent before the host's robots.txt had been read. The hosts were vginmaps.vdem.virginia.gov `/arcgis/` (3), data.ca.gov `/api/` (3), gisservice.mt.gov `/arcgis/` (~5), and the WPRDC and DVRPC CKAN `/api/` (~6). rigis.org also got one request less than its 60 s crawl-delay after its robots.txt. Probing of each host stopped once its robots.txt was read, and the pipeline must use the allowed paths (dataset pages, item downloads, or mirrors).
- Parcel layers often contain owner names and mailing addresses. The catalog records only the **field names** (to be dropped on ingest, Rules Gate R5), never values.
- Where an agency publishes only a disclaimer or nothing at all, `license_ok` is *unknown*, not *yes*.

## Machine-readable files
`catalog.json` (one object per dataset) and `coverage-matrix.json` (one object per state) are the authoritative machine-readable catalog; the Markdown files are views of the same rows. `tests/python/test_data_catalog.py` validates every row against `catalog.schema.json` (`$defs.coverageRow` for the matrix), keeps each file at or under 1 MB, and scans every value for email addresses, phone numbers and street addresses. The Rules Gate also scans these files for secrets, emails and strategy wording. JSON was chosen over CSV so the Rules Gate's data-file rule (no `.csv` outside `data/sample/`) stays unchanged. Every row has a `status` — `usable`, `pending_terms`, `blocked` or `restricted_not_used` — and only `restricted_not_used` rows may name a restricted source (Rules Gate R12): the catalog records what exists and what we deliberately do not use.

## Restricted by project decision
The National Zoning Atlas and Mercatus-hosted atlas files, the Tennessee Comptroller parcels, and paid aggregators are catalogued for transparency only, never as core sources (Rules Gate R12).
