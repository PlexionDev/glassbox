# WPRDC usage report (D-299, item 2)

**Ruling (Paul, 2026-10-25, verbatim):** "WPRDC: keep it out. Drop city_permits_pittsburgh from use (no published result or score depends on it), disclose it, and mark D-107's city permit-level plan and E-076 accordingly; Census building permits remain the source for Pittsburgh."

**Why WPRDC is out.** The Western Pennsylvania Regional Data Center's site data-use agreement is a dialog on its dataset pages: access requires clicking "I Agree", it takes effect on click-through acceptance and it adds an indemnification clause (read through the source guard for D-297 item 13; the same reasoning as the click-through bar in D-278).

**How this list was made (2026-10-25).** A search of every tracked file on branch stageA/accuracy-reg (code, tests, assumptions, registries, validation records, experiments, generated documents, app sources and bundles) for `wprdc`, `city_permits_pittsburgh`, `city_permits/pittsburgh` and `pipeline.city_permits`, then a read of each hit. No page was fetched and nothing was downloaded for this report. `pipeline/sources.yaml` holds one WPRDC-hosted source, `city_permits_pittsburgh`; the other WPRDC-hosted datasets below are registered elsewhere (`pipeline/access_extra.yaml`, adapter constants or validation records), not in sources.yaml.

## 1. `city_permits_pittsburgh` and its adapter (the source this ruling drops)

| Place | What it is | Does a published or scored number depend on it? | Action (D-299) |
|---|---|---|---|
| `pipeline/sources.yaml` (`city_permits_pittsburgh`) | Registry row, `city_permits_only`; never fetched by `make data` | No | Disabled: `license_status: not-usable` with a `disabled` entry citing D-299. The guard no longer clears data.wprdc.org from this row (it only clears `ok` rows) |
| `adapters/city_permits/pittsburgh.py`, `pittsburgh_files.json` | Parser for the monthly archive | No | Kept for its parsing tests; header marks it dropped |
| `pipeline/city_permits.py` (`ADAPTERS`) | Loader registry and guards (D-107) | No | Removed from `ADAPTERS`; `DROPPED` refuses it with the D-299 reason |
| `tests/python/test_city_permits.py` | Parsing tests (no network) | No | Kept; new test that the loader refuses Pittsburgh and the registry row is disabled |
| `tools/rules_check.py` R6 | Provenance completeness | No | R6 accepts `not-usable` only with a `disabled` entry |
| Retrocast cases (`validation/retrocasts/`) | No case is a Pittsburgh place case; no case's `permit_truth` names the source (`validation/g0/measurement_map.json`: no committed case scores on the city adapters) | No | None needed |
| E-076 (`validation/experiments.json`, `validation/experiments/e076/rescores.json`) | Pittsburgh was parsed June 2019 to 2022 for coverage only; it has no case and no number in rescores.json; the calibration rule covered only San Francisco | No | Annotated (`amendment_d299`, note): the Pittsburgh informational re-score is withdrawn; no decision changes |
| D-107 (`docs/DECISIONS.md`) and `data-catalog/city-permits.md`, `data-catalog/catalog.json` (`PA-permits-pgh-archive`) | City permit-level truth plan and inventory | No | Pittsburgh marked dropped (WPRDC terms, D-299); Census BPS remains the Pittsburgh source; catalog row `restricted_not_used` |
| `docs/DATA_PROVENANCE.md` (registry table) | Generated from sources.yaml | No | Regenerated (`python -m pipeline.provenance_doc`): the licence cell says not used |
| `tools/vintage_register.py`, `validation/vintage_register.json` | Lists the source's vintage evidence | No (labels only) | Unchanged; `--check` passes |
| `outputs/city_permits/` | Git-ignored local outputs | No | None present in this worktree |
| App (`app/`), generated briefs (`docs/generated/`), golden runs | No reference to the source or adapter (Pittsburgh appears there only as a place name) | No | None needed |
| Model limitations (`docs/MODEL_AND_ASSUMPTIONS.md`) | Disclosure | n/a | New limit 68 |

**Census BPS covers Pittsburgh.** Pittsburgh's permits in every model run, test and published result already come from Census Building Permits Survey place and county series (`census_bps_*` in sources.yaml). What BPS does not give is permit-level ADU and conversion flags; with this source gone, no Pennsylvania city has permit-level ADU truth (Philadelphia stays pending terms), and the limit says so.

## 2. Other WPRDC-hosted sources found (listed for Paul; not changed here)

| Source | Where used | Does a published or scored number depend on it? |
|---|---|---|
| Allegheny County property assessments (data.wprdc.org/dataset/property-assessments), D-042 truth row 42003 Allegheny in `validation/eligible_lots_truth.json` (count queries, 2026-10-15) | Sets Allegheny's own freeze-3 eligible lots and lot-room share through its parcel count and lot-size bins (as York's row does, `cli/run.ts` usableTruth and usableRoom); in the hide-one-county fit of the lot-count ratios (urban class) and of the lot-room fit (`validation/eligible_lots_validation.json` lists its errors); counted in the published cross-validation figures | **Yes**: freeze-3 eligible lots for Allegheny, the fitted eligible_k values and the published hide-one-county errors |
| The same dataset, office parcel counts (`pipeline/office_stock.py`, `validation/office_stock.json`, 2026-10-17; E-091, D-127) | Context "for scale" in the rationale of `oc_stock_base_gsf_pittsburgh` (`assumptions/levers/office_conversion.yaml`; the value itself comes from the Allegheny Institute); the file enters the office-conversion run ID (`cli/run.ts`) | No published number is computed from it; the run ID hash of the office-conversion lever includes the file |
| The same dataset, Part C audit row (`pipeline/access_extra.yaml` `datasets`, `PA-assessment-allegheny`) | Config only, `allowed: false`, "needs ruling" | No |
| Pittsburgh Regional Transit GTFS Archive (data.wprdc.org/dataset/gtfs-archive; `adapters/national/gtfs_frequent_stops.py` OFFICIAL_CHANNELS, D-279) | Refused on its click-through agreement (D-279 review); never read for headways | No |
| Catalog-only rows (`data-catalog/catalog.json`: PLI Permits, zoning, municipal land-use ordinances, regional copies) | Inventory | No |

Side effect to note: data.wprdc.org was cleared by the guard only through the `city_permits_pittsburgh` row, so disabling it also stops any new fetch by `pipeline/office_stock.py` or the GTFS WPRDC channel. No committed file or published number changes because of that.

## 3. Archived copies

The release archive keeps six WPRDC files (bytes under the git-ignored `data/archive/`, records committed): two reads of the property-assessments dataset page (`validation/release_archive/__main__.json`) and three reads of the GTFS Archive page plus one GTFS zip (`validation/release_archive/gtfs_frequent_stops~1.json`). None is deleted. Each record now carries the note "not used (D-299, 2026-10-25): WPRDC kept out; archived copy kept, never read by the model". No archived copy of `city_permits_pittsburgh` exists (it was accessed 2026-10-17, before the archive started on 2026-10-21).
