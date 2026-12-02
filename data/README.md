# Data

No raw or large data is committed to this repository. The root `.gitignore` ignores everything in `data/` except this README, the small extracts in `sample/` and the frozen tables in `frozen/`; `DATA_SOURCES.md` is the challenge's official source list, kept for reference. Every source, with its publisher, URL, version, access date, licence or terms and cleaning steps, is in [docs/DATA_PROVENANCE.md](../docs/DATA_PROVENANCE.md) and, machine-readably, in [`pipeline/sources.yaml`](../pipeline/sources.yaml). No API key, account or fee is needed for any of it.

## How to obtain the data

1. `make setup`, then one of:
   - `make data` (default, offline, minutes): builds every input table from the committed extracts in `data/sample/` (fixture mode). This is what `make test` and `make all` use.
   - `make data-live` (network, about 2 to 3 hours, about 3 GB): downloads every registered source from its publisher into `data/raw/` and builds the tables in `data/processed/`, with `data/processed/provenance.json` recording each file's URL, access time, size and SHA-256. Every fetch goes through `pipeline/http.py` (bandwidth limits, `pipeline/bandwidth.yaml`) and the source guard `pipeline/source_access.py` (terms basis, robots, the AI-agent rule, Crawl-delay; project User-Agent, no email in any header). From 2026-10-21 each fetched file is also kept, read-only, in the release archive `data/archive/<source_id>/<download_date>/` (git-ignored).
   - `make data-flood-national` (optional, about 70 minutes): flood-insurance aggregates for every state (by default only the demo states).
2. Layers with their own commands:
   - `make districts`: state legislative districts for every state and DC (TIGER 2026, about 1.5 GB download, kept in `data/raw/`).
   - `make law-data`: the Pennsylvania law corpus (official texts, about 5 MB) for the law package.
   - `make fiscal-data` (network): the fiscal inputs (Census of Governments, school finance, ACS, BPS valuation, PUMS, County Business Patterns, Pennsylvania rate pages), reduced to the committed aggregates `validation/fiscal/inputs_<fips>.json`, which list every file with its SHA-256. Indiana and Kansas also need their full current-law runs first (`make hero-baselines`). `make fiscal` reruns the calculation offline from the committed aggregates.
   - The market conditions panel: `make data` rebuilds `app/public/bundles/market.json` offline from `data/sample/market_signals/`; `make data-live` fetches the two federal series again first.
3. `make app`, or `node cli/run.ts --state <FIPS>`, reads the tables in `data/processed/`; each run's Reproduce block lists every table's version and checksum. The dashboard extracts are remade with `make dashboard-data` (README, "Instructions to replicators").

## What a replicator gets, and what is limited

- **Frozen tables** (`data/frozen/`, D-217, D-218): BLS LAUS county annual averages, BLS PPI residential inputs and the other tables listed in `data/frozen/manifest.json`, committed with their SHA-256. `make data-live` copies them checksum-verified and does not download them again (BLS refuses scripted access outside its documented open-data files).
- **Sources that cannot be fetched again by script** (checked 2026-11-07; D-340, D-342): FEMA National Risk Index (`fema_nri_county`), OpenFEMA NFIP (`openfema_nfip_policies`) and California HCD APR ADU counts (`hcd_apr_adu_county`). Their terms clear, but the source guard now refuses a fresh fetch of each (robots rules or HTTP 403). `make data-live` marks each "limited (D-217)" and keeps its stored table, so outputs are unchanged; a replicator gets the committed tables for these, not fresh copies. Nothing works around the refusal. BTS National Transit Map rail stops (`bts_ntm_rail_stops`, robots answer HTTP 403) were a fourth until D-447 (2026-12-01): rail stops now come from the NTD Facility Inventory (`ntd_facility_rail_stations`), stations with map coordinates only.
- **Data mode of the published runs**: the published run files record data mode "mixed", meaning their input tables were built over more than one pipeline pass in more than one mode. Compare each table's checksum in a run's Reproduce block with your own `data/processed/provenance.json` to see whether a rerun used the same files.
- **Live sources move**: publishers revise data, so a later `make data-live` can build different tables; the checksums show it.

## Sample data

`data/sample/` holds small extracts (each file at most 1 MB) so the tests and an offline demo run without network: Pennsylvania and New Hampshire slices of the national sources, the market-signal extracts and other fixtures. Each is permitted by its source's terms and carries no personal or restricted records (the Rules Gate, R4 and R5, checks size and scans committed fixtures for personal data).

## Provenance

Full source, version, licence and cleaning details for every dataset are in [docs/DATA_PROVENANCE.md](../docs/DATA_PROVENANCE.md); what each state has, and what the tool uses, is in the State Data Availability Ledger (`data-catalog/ledger.md`).
