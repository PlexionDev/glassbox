# Glassbox command contract.
#   make setup        install pinned Python (uv) and Node (npm ci) dependencies; install git hooks
#   make data         the pipeline on the small offline extracts in data/sample/ (default; minutes, no network)
#   make data-live    download every dataset from its authoritative source -> data/processed/ (demo states for NFIP)
#                     (both also rebuild app/public/bundles/market.json, the market conditions panel, D-359: offline
#                     from the committed extracts in data/sample/market_signals/, or live from federalreserve.gov and census.gov)
#   make test         Python + TypeScript test suites (network disabled)
#   make app          run the tool for the demo states, Pennsylvania and New Hampshire (CLI until the web app)
#   make all          setup + data + test + app
#   make repro-check  make app's two runs (outputs/run_42.json, run_33.json) against the committed quantiles of the published
#                     runs: current law identical, every figure equal to the measured offline result (D-460 (repro lane))
#   make repro-quantiles  validation/repro/quantiles/: P5 to P95 of every published figure (state, county, district), read
#                     from the published full runs under outputs/ (found by SHA-256); make test checks them against the extracts
#   make offline-record  every published Pennsylvania and New Hampshire run remade offline from the committed extracts, then
#                     validation/repro/offline_record.json (about 4 min a run; tools/offline_record.py)
#   make validate     cross-validation on the tuning sets: hide-one-county / hide-one-state errors, maps of misses (D-057)
#   make final-accuracy   score the locked ~20% test set once, the ADU set (D-082) included; refuses before the freeze tag (D-057, D-229)
#   make freeze-regenerate  at the freeze tag only: remake every published run, brief and bundle and check their code hash (D-229)
#   make freeze-regenerate-dry-run  the same on HEAD without a tag (rehearsal; D-270)
#   make sbom         CycloneDX SBOMs (Python environment, root npm, app npm) -> outputs/sbom/, then a completeness check (D-331)
#   make sbom-lock    the committed CycloneDX SBOM docs/sbom/glassbox.cdx.json, read offline from uv.lock and both
#                     package-lock.json files; make test fails when it is stale (D-435)
#   make rules-check  the Rules Gate (RULES-GATE.md §4a), the D-157 no-inspection scan of the records and the law package's rules
#   make law-data     the Pennsylvania law corpus for the law package (official texts, about 5 MB; D-186)
#   make law-starter  Pennsylvania ADU and missing-middle starter bills: Word, PDF with an impact appendix from one run each (D-192)
#   make law-loopholes  Pennsylvania durability report: loopholes in HB 2186 and SB 1346, homes at stake from two runs (D-194)
#   make law-reach    reach, conflict and preemption check: PA's HB 2186, SB 1346 and starter bills (D-195); NH's starter bills (D-197)
#   make law-starter-nh  New Hampshire ADU and missing-middle starter bills, Word and PDF with impact appendix (D-197)
#   make law-loopholes-nh  New Hampshire durability report for the two starter bills, homes at stake from one run (D-197)
#   make law-repull   one re-pull pass of the law corpus: re-check, re-acquire what is due, diffs, history (D-199)
#   make law-health   all 51 jurisdictions: adapter, last snapshot, counts, tier, limit reasons; offline (D-198)
#   make law-replicate  the stored law corpus against its committed text-hash manifests and raw files; offline (D-201)
#   make test-law     the law package alone (packages/law: typecheck, tests, rules; part of make test)
#   make lenses       all five lenses for every PA and NH result from the full runs and law outputs (D-237)
#   make citation-check  the lens register's lending-guide citations checked on the publishers' pages (network)
#   make trap-citations  the trap catalog's sources checked on DOI records, publishers' pages and the rules register (network)
#   make lenses-publish  publish the lens results the briefs and the app read (docs/generated/runs/<abbr>_lenses.json; D-237)
#   make lenses-validate  lens validation report (docs/LENSES-VALIDATION.md; D-237)
#   make lenses-all-states  five lenses for every state and DC except the no-inspection states (D-237)
#   make test-lenses  the Five Lenses package alone (packages/lenses: typecheck, tests, rules; part of make test; D-237)
#   make briefs       one-page and full briefs (PA reforms, bills, levers; NH) from the committed run files -> docs/generated/ (D-170)
#   make briefs-pdf   print the briefs and the output samples to PDF with a local Chromium (release build; PDFs are not committed)
#   make deliverable-pages  print the Overview and the Policy Scenario Comparison honestly (11pt, one-inch margins) and check their page limits
#   make briefs-runs  remake the runs behind the briefs (about 15 min) and refresh docs/generated/runs/, then make briefs
#   make scoring-v4   D-324 rolling-origin back-test, origins 2005-2020, horizon years 1-5 and 2-6 -> validation/scoring_v4/ (about 4 min)
#   make humming      the eight "humming" criteria from committed validation outputs -> validation/humming.json, docs/HUMMING.md (D-143)
#   make replicate    outside replication of the E-058 baseline benchmark table from public data (docs/REPLICATION.md; about 4 min on a laptop, mostly download; about 0.47 GB)
#   make data-flood-national   optional: NFIP flood-insurance aggregates for all 50 states + DC (~550 API pages, ~70 min);
#                              by default only the demo states (PA, NH) are fetched
#   make sensitivity-sobol  Sobol indices for the parking and fee scenarios (precomputed, E-061)
#   make districts    state legislative districts (50 states + DC): TIGER 2026 boundaries, block assignment, crosswalks
#                     -> data/processed/districts/ (~1.5 GB download, kept in data/raw/; D-081)
#   make districts-check  all-states check of that build (counts, seats, population sums, shares)
#   make districts-profile  peak memory and runtime of the full build and check -> validation/compute/districts_profile.json
#   make purge-fema   delete every cached FEMA file and every table built from one (D-055)
#   make bandwidth    bandwidth protection status: settings (pipeline/bandwidth.yaml), this month's use, latest run report (D-190)
#   make asof-fresh   as-of inputs of the fresh cases (Raleigh, Grand Rapids): build into outputs/asof, vintage and seal
#                     checks, byte-reproducible archive, refit; record in validation/retrocasts/<case>/asof_archive.json. CASE= one case
#   make prereg-fresh MODEL=<model-freeze-* tag>   at the freeze: pre-register both fresh cases, commit, push, timestamp,
#                     and write the email text for Paul; refuses unless checklist items 5-9 are done (D-078, D-083)
#   make prereg-fresh-status   what the two pre-registrations need and what is in place (no values)
#   make prereg-fresh-dry-run  the same command on a synthetic repository, twice; fails unless byte-identical
#   make bulk-archives  reproducible .tar.gz / .tar.zst archives with SHA256SUMS of the app bundles and input tables
#                       -> outputs/bulk/ (for bulk downloads when the site is deployed; D-190). BULK_SETS= picks sets
#   make town-bundle  the town page's data, app/public/bundles/pa/town.json, from the shipped funnel files (D-540; seconds)
#   make dashboard-data  every dashboard extract below, in order (D-362): lever-grid, bill-combos, fiscal-bundles, state-bundles,
#                     accuracy-bundle, outputs-samples, regeneration-record, then repro-quantiles
#   make lever-grid   the stored lever runs (291 full runs at freeze-5.1 on the live path, 5,000 draws, about 1 minute each; needs the
#                     live tables of make data-live) -> outputs/levers/, then app/public/bundles/pa/levers.json (D-350)
#   make hero-baselines  every state's published full current-law run -> outputs/hero_baselines/ (about an hour; the
#                     prerequisite of make fiscal-data for Indiana, Kansas and Oklahoma)
#   make fiscal-bundles  the fiscal calculation from the committed inputs (make fiscal), then the Public budgets bundles
#                     app/public/bundles/<pa|nh|in|ks|ok>/fiscal.json (D-354 to D-358)
#   make state-bundles  Indiana, Kansas and Oklahoma: their app runs (about 1 minute each), the Kansas law run (SB 418 and HB 2088, D-375), their
#                     answer and district bundles and their baseline and data panels (D-353)
#   make states-runs  D-460 (states lane): the current run of every rollout state (all but PA, NH, IN, KS, OK; Montana held
#                     back), missing ones only, STATES_JOBS at a time (default 6; about 1 minute each alone)
#   make states-rollout  states-runs, then each rollout state's answer and district bundle, its state data panel, and the
#                     map file (bundles/<st>/map.json) and the index with every state's coverage label (bundles/index.json).
#                     STATES= limits it (e.g. STATES=NJ,GA,WA)
#   make states-fiscal  public budgets for the rollout states (fiscal inputs, fiscal, bundles), after hero-baselines
#   make states-fiscal-parts  district parts for those budgets: each published run rerun with the read-only dump, kept only
#                     where it equals the published full run byte for byte (D-545); run it before states-fiscal
#   make state-maps   the per-state map files (counties, House, Senate; docs/MAP-FILE.md) for every state with a bundle
#   make accuracy-bundle  app/public/bundles/accuracy.json from the calibration card (D-350, D-362)
#   make bill-combos  combined pending bills (D-367): the four PA bill runs on the lever grid's path, with and without the
#                     ledger dump (about 6 min; needs make data-live) -> outputs/combos/, then app/public/bundles/pa/combos.json
#   make outputs-samples  the R14-checked output samples in docs/generated/outputs, then a check that they are current (D-352)
#   make regeneration-record  validation/regeneration_record.json: published run hashes, model code hash, the current freeze tag (pending until cut at the merge; D-363)
#                     (D-362); make test checks it
#   make archive      the replication archive: the exact input tables of every published state run, the published quantiles,
#                     the citable CSV with its data dictionary and citation file, licences, MANIFEST.json and SHA256SUMS
#                     -> outputs/replication/ (folder and reproducible .tar.gz; nothing is uploaded) and the committed
#                     record replication/archive_manifest.json (D-536)
#   make rebuild-state STATE=oh [ARCHIVE=dir] [ADU_HOLDOUT=file]  one state's published run remade offline from the archive's
#                     tables, every quantile compared with the committed quantile file; prints PASS or FAIL (D-536)
#   make state-scenarios-csv  the citable CSV alone -> outputs/replication/glassbox_state_scenarios.csv, from the committed
#                     quantile files (also inside the archive; its SHA-256 is pinned in replication/archive_manifest.json; D-536)
#   make forecast-scores  the forecast log that scores itself (D-538): appends a waiting line for each new published forecast
#                     and, once Census posts a forecast's annual state file, scores it once into validation/forecast_scores.jsonl
#                     (append-only; Montana never read); then the page data app/public/bundles/forecast_log.json
#   make data-value   what better data would buy (D-538): from the published app runs' draws, how much each state's range
#                     would narrow if one borrowed input were measured locally -> app/public/bundles/data_value.json
#   make data-value-check  the Kansas check of that reading: the runs with the input pinned at five of its quantiles
# No API keys are needed for any target.

.PHONY: archive rebuild-state state-scenarios-csv repro-check repro-quantiles offline-record states-runs states-rollout state-maps states-fiscal bill-watch members state-channels bills-bundle lenses-runs lenses-f5 lenses-release-check dashboard-data lever-grid bill-combos hero-baselines fiscal-bundles state-bundles accuracy-bundle outputs-samples regeneration-record outputs asof-fresh prereg-fresh prereg-fresh-stage prereg-fresh-publish prereg-fresh-status prereg-fresh-dry-run bandwidth bulk-archives setup data data-live test test-law test-lenses lenses citation-check trap-citations law-data law-starter law-starter-nh law-loopholes law-preflight law-loopholes-nh law-reach law-health law-replicate law-repull law-diff app all rules-check validate final-accuracy freeze-regenerate freeze-regenerate-dry-run clean data-flood-national purge-fema scorecard diagnostics golden golden-ci profile experiments sensitivity sensitivity-sobol replicate all-states districts districts-check district-places districts-profile humming eval-breakdowns noworse-proposal briefs briefs-runs briefs-pdf deliverable-pages deliverable-record turbo-t1 turbo-t2 turbo-t3 turbo-t3b turbo-t4 lenses-publish lenses-validate lenses-all-states eval-recompute eval-forecasts parta scoring-v4 e188-score e188-development e189-score e189-dry-run sbom sbom-lock fiscal-data fiscal town-bundle states-fiscal-parts spread spread-page forecast-scores forecast-scores-reading forecast-scores-dry-run data-value data-value-check

# Optional local settings (never committed); nothing in them is required.
-include .env

# Fixture mode by default: setup and tests reproduce in minutes; `make data-live` for live data.
FIXTURES ?= 1
PIPELINE_FLAGS := $(if $(filter 1,$(FIXTURES)),--fixtures,)

setup:
	uv sync --frozen
	npm ci --no-audit --no-fund
	npm --prefix app ci --no-audit --no-fund
	@if [ -d .git ]; then git config core.hooksPath .githooks && echo "git hooks installed (.githooks)"; fi

# Offline by default: with FIXTURES=1 every request is refused before it is made (pipeline/http.py offline mode) and no
# tracked file is written; tests/python/test_make_data_offline.py runs both lines with the network disabled.
OFFLINE_ENV := $(if $(filter 1,$(FIXTURES)),GLASSBOX_OFFLINE=1,)
data:
	$(OFFLINE_ENV) uv run --frozen python -m pipeline.run $(PIPELINE_FLAGS)
	$(OFFLINE_ENV) uv run --frozen python -m pipeline.market_signals $(if $(filter 1,$(FIXTURES)),build,live)

data-live:
	$(MAKE) data FIXTURES=0

test:
	uv run --frozen pytest
	npx --no-install tsc --noEmit
	npm --prefix app run typecheck --silent
	npm test --silent
	$(MAKE) test-law
	$(MAKE) test-lenses

# Pennsylvania law corpus (packages/law, L2; D-186): terms and robots checked first, then official texts from palegis.us
# -> data/law/pa/<date>/; L3 enacted reforms of WA, OR, MT, ME (TX, CA limited) -> data/law/<st>/<date>/; L7 the New
# Hampshire corpus from gc.nh.gov (one request per 11 s, about 20 min) -> data/law/nh/<date>/ (about 9 MB in all, not committed). No API keys.
law-data:
	uv run --frozen python -m pipeline.law.pa acquire
	uv run --frozen python -m pipeline.law.nh acquire
	uv run --frozen python -m pipeline.law.jurisdictions review
	uv run --frozen python -m pipeline.law.jurisdictions acquire
	uv run --frozen python -m pipeline.law.jurisdictions ai-check
	node packages/law/src/cli.ts snapshot
	node packages/law/src/cli.ts snapshot --state nh

# Pennsylvania starter bills (packages/law, L4; D-192): bill and lever settings from the law snapshot, ONE model run each
# through the documented interface (about 1 min each), the impact appendix checked by the R14 validator, Word and PDF
# (a local permissive Chromium) -> outputs/law/starter/<kind>/ (git-ignored).
law-starter:
	@for k in adu missing_middle; do \
	  node packages/law/src/cli.ts starter $$k || exit 1; \
	  node packages/law/src/cli.ts run-model outputs/law/starter/$$k || exit 1; \
	  node packages/law/src/cli.ts starter $$k --run outputs/law/starter/$$k/run/run_42.json || exit 1; \
	  node packages/law/src/cli.ts pdf outputs/law/starter/$$k || exit 1; \
	  uv run --frozen python tools/brief_check.py --root outputs/law/starter/$$k/r14 || exit 1; \
	done
	uv run --frozen python -m pipeline.law.pdfcheck outputs/law/starter/adu outputs/law/starter/missing_middle

# New Hampshire starter bills (packages/law, L7; D-197): the same, in New Hampshire's bill form -> outputs/law/starter/nh/<kind>/.
law-starter-nh:
	@for k in adu missing_middle; do \
	  node packages/law/src/cli.ts starter $$k --state nh || exit 1; \
	  node packages/law/src/cli.ts run-model outputs/law/starter/nh/$$k || exit 1; \
	  node packages/law/src/cli.ts starter $$k --state nh --run outputs/law/starter/nh/$$k/run/run_33.json || exit 1; \
	  node packages/law/src/cli.ts pdf outputs/law/starter/nh/$$k || exit 1; \
	  uv run --frozen python tools/brief_check.py --root outputs/law/starter/nh/$$k/r14 || exit 1; \
	done
	uv run --frozen python -m pipeline.law.pdfcheck outputs/law/starter/nh/adu outputs/law/starter/nh/missing_middle

# Pennsylvania durability report (packages/law, L5; D-194): loophole library, scan of HB 2186 and SB 1346 (and of HB 2185, general categories only, no estimate; D-274), two model runs
# through the documented interface (about 1 min each), homes at stake checked by the R14 validator -> outputs/law/loopholes/.
# The stored law corpus reproduces its committed text-hash manifests (packages/law/manifests/): raw files against
# their recorded SHA-256, stored texts against the manifests, and generic adapters rebuilt from raw/ into a scratch
# folder (D-201). Offline; never overwrites a stored snapshot.
law-replicate:
	uv run --frozen python -m pipeline.law.replicate check
	uv run --frozen python -m pipeline.law.provenance --check

# Freeze-regenerate preflight (D-270): the durability report can be built from the acquired law corpus.
law-preflight:
	node packages/law/src/cli.ts loopholes > /dev/null

law-loopholes:
	node packages/law/src/cli.ts loopholes
	node packages/law/src/cli.ts run-model outputs/law/loopholes/hb2186
	node packages/law/src/cli.ts run-model outputs/law/loopholes/sb1346
	node packages/law/src/cli.ts run-model outputs/law/loopholes/sb1346_noclock
	node packages/law/src/cli.ts loopholes --run-hb outputs/law/loopholes/hb2186/run/run_42.json --run-sb outputs/law/loopholes/sb1346/run/run_42.json \
	  --run-sb-noclock outputs/law/loopholes/sb1346_noclock/run/run_42.json --export-durability
	uv run --frozen python tools/brief_check.py --root outputs/law/loopholes/r14

# New Hampshire durability report (packages/law, L7; D-197): scan of the two starter bills, one model run (the ADU starter
# bill with the model's ADU approval clock as a what-if), homes at stake checked by the R14 validator -> outputs/law/loopholes/nh/.
law-loopholes-nh:
	node packages/law/src/cli.ts loopholes --state nh
	node packages/law/src/cli.ts run-model outputs/law/loopholes/nh/adu
	node packages/law/src/cli.ts loopholes --state nh --run outputs/law/loopholes/nh/adu/run/run_33.json
	uv run --frozen python tools/brief_check.py --root outputs/law/loopholes/nh/r14

# Reach and conflict check (packages/law, L6, D-195; L7, D-197): Pennsylvania's HB 2186, SB 1346, HB 2185 and two starter bills ->
# outputs/law/reach/; New Hampshire's two starter bills -> outputs/law/reach/nh/. From the law snapshots only (no model run).
law-reach:
	node packages/law/src/cli.ts reach
	node packages/law/src/cli.ts reach --state nh

# Keeping current (packages/law, L9; D-199): ONE re-pull pass and exit (no daemon): every jurisdiction due by
# pipeline/law/repull.json is re-checked first (robots, terms, AI-agent rule; a change demotes it to limited with the
# reason), then re-acquired under the day's date inside pipeline/bandwidth.yaml's window, budget and caps; diff reports
# and history.json per jurisdiction. Schedule it from cron or CI (packages/law/README.md); none is installed.
law-repull:
	uv run --frozen python -m pipeline.law.repull run
	node packages/law/src/cli.ts health

law-diff:
	uv run --frozen python -m pipeline.law.repull diff

# All 51 jurisdictions (packages/law, L8; D-198): health check, offline, from the stored law snapshots: adapter, last
# snapshot, record counts, coverage tier and the reason for any limit (network use only in law-data).
# Dashboard outputs (D-352): standing pages for every PA county, House and Senate district and the state, for each tracked
# bill (district reports with CSVs and chart images) -> outputs/app-outputs (not committed); the committed samples
# (docs/generated/outputs) are rebuilt with `node app/scripts/build-outputs.ts --sample`.
outputs:
	node packages/law/src/cli.ts starter-variants --check app/public/bundles/pa/bills.json
	node app/scripts/build-outputs.ts --all

# The bill texts bundle the app shows (app/public/bundles/pa/bills.json), rebuilt by the freeze regeneration (D-424); the
# Makefile names the law package, model code never does.
bills-bundle:
	node packages/law/src/cli.ts starter-variants --out app/public/bundles/pa/bills.json

# Bill watch (D-442, bills/watch.py): each build state's official legislative record read through the source guard for
# new or changed housing bills (written rule bills/watch/housing_rule.yaml) -> bills/watch/<state>.json and the bill
# pickers' file app/public/bundles/bill_watch.json. Network; a few minutes (New Hampshire asks 11 s between requests).
# Designed to run once a day (docs/ENCODING-A-BILL.md); no scheduled job is set up.
# OFFLINE=1: no network and no key; the committed watch files stand, each state labelled with its check date.
# With an Open States key in the Keychain (glassbox-openstates; README step 10), the states whose own sites refuse the
# guard are read from Open States, a third party, labelled so on screen; every other state keeps its official channel.
bill-watch:
	@if [ "$(OFFLINE)" = "1" ]; then uv run --frozen python -m bills.watch run --offline && uv run --frozen python -m bills.first_reading build; else \
	  uv run --frozen python -m bills.watch run && \
	  node app/scripts/map-watched-bills.ts && uv run --frozen python -m bills.watch app && \
	  uv run --frozen python -m bills.first_reading run; fi

# Legislators by district (D-442, bills/members.py): the Open States people repository (CC0) through the source guard,
# then app/public/bundles/members/<st>.json. state-channels: each legislature's robots and recorded terms
# (pipeline/law/state_channels.py) -> bills/watch/state_channels.json. Both network.
members:
	uv run --frozen python -m bills.members fetch
	uv run --frozen python -m bills.members build

state-channels:
	uv run --frozen python -m pipeline.law.state_channels

law-health:
	node packages/law/src/cli.ts health

# The law package (packages/law, LAW-MOTOR-BUILD.md; D-186): its own typecheck, tests and rules. Needs no model run.
test-law:
	npx --no-install tsc --noEmit -p packages/law
	npm --prefix packages/law test --silent
	node packages/law/tools/rules.ts

# Five Lenses (D-237): the full runs (pipeline.brief_runs), the law package's reach and loophole outputs, then all
# five lenses for every PA and NH result -> outputs/lenses/<abbr>.json (not committed).
lenses:
	uv run --frozen python -m pipeline.brief_runs --skip-pins
	node packages/law/src/cli.ts reach
	node packages/law/src/cli.ts reach --state nh
	node packages/law/src/cli.ts loopholes
	node packages/law/src/cli.ts loopholes --state nh
	node packages/lenses/src/cli.ts compute

# The lens results the briefs and the app read (D-237, V6): docs/generated/runs/<abbr>_lenses.json, from the full runs
# already in outputs/briefs/runs (make lenses or pipeline.brief_runs first).
lenses-publish:
	node packages/law/src/cli.ts reach
	node packages/law/src/cli.ts reach --state nh
	node packages/law/src/cli.ts loopholes
	node packages/law/src/cli.ts loopholes --state nh
	node packages/lenses/src/cli.ts compute --publish

# Lens validation (D-237, V7): consistency, sanity cases (Oregon and California runs, tuning cases), threshold
# sensitivity and the usability material -> docs/LENSES-VALIDATION.md and outputs/lenses/validation.json.
lenses-validate:
	node cli/run.ts --state 41 --out-dir outputs/lenses/sanity/or
	node cli/run.ts --state 06 --out-dir outputs/lenses/sanity/ca
	node packages/lenses/src/cli.ts validate

# Five Lenses for every state and DC (D-237, V8): one run per state (no-inspection states never run, D-157), then the
# state-level lenses with each lens's coverage -> outputs/lenses/all_states.json (not committed).
lenses-all-states:
	node packages/lenses/src/cli.ts unmasked-states | xargs -P 4 -I{} sh -c 'test -f outputs/lenses/states/{}/run_{}.json || node cli/run.ts --state {} --out-dir outputs/lenses/states/{} > /dev/null'
	node packages/lenses/src/cli.ts all-states

# Market stock measures for the Market lens's five-year balance (D-246): option D (headship gap at current and 2000
# national rates) and A (vacancy gap) per county -> validation/lenses/market_stock.json (needs census_2000_national_age).
lenses-market-stock:
	node tools/market-stock.ts

# Lending-guide citations of the lens register checked on the publishers' own pages (D-237 amendment; network).
citation-check:
	uv run --frozen python -m pipeline.citation_check

# Trap catalog bibliography checked on Crossref, OpenAlex, publishers' pages and the rules register (D-291; network).
trap-citations:
	uv run --frozen python -m pipeline.trap_citations

# The Five Lenses package alone (packages/lenses, D-237): typecheck, tests (incl. model goldens with and without it), rules.
test-lenses:
	npx --no-install tsc --noEmit -p packages/lenses
	npm --prefix packages/lenses test --silent
	node packages/lenses/tools/rules.ts

bandwidth:
	uv run --frozen python -m pipeline.run --bandwidth-status

bulk-archives:
	uv run --frozen python -m tools.bulk_archives $(if $(BULK_SETS),--only $(BULK_SETS),)

app:
	node cli/run.ts --state 42
	node cli/run.ts --state 33

all: setup data test app

# Re-measure the eligible-lots ratio and its error against parcel counts (D-042).
validate:
	uv run --frozen python -m pipeline.crossval lock
	uv run --frozen python -m pipeline.eligible_lots
	uv run --frozen python -m pipeline.zoning_siblings
	uv run --frozen python -m pipeline.fee_validation
	node cli/calibrate-sigma.ts
	uv run --frozen python -m pipeline.miss_maps

# Fresh cases (Raleigh, Grand Rapids): as-of inputs now, pre-registration at the freeze (pipeline/prereg_fresh.py).
asof-fresh:
	uv run --frozen python -m pipeline.prereg_fresh asof $(CASE) --refit

prereg-fresh:
	@if [ -z "$(MODEL)" ]; then echo "make prereg-fresh MODEL=<model-freeze-* tag>: a freeze tag is required"; exit 2; fi
	uv run --frozen python -m pipeline.prereg_fresh run --model "$(MODEL)"

# D-280: stage (model runs and checks; files to push and the email for Paul outside the tree, with SHA-256s; nothing
# committed or pushed), then, after Paul approves the staged manifest's SHA-256, publish exactly those files.
prereg-fresh-stage:
	@if [ -z "$(MODEL)" ]; then echo "make prereg-fresh-stage MODEL=<model-freeze-* tag>"; exit 2; fi
	uv run --frozen python -m pipeline.prereg_fresh stage --model "$(MODEL)"

prereg-fresh-publish:
	@if [ -z "$(MODEL)" ] || [ -z "$(APPROVED)" ]; then echo "make prereg-fresh-publish MODEL=<tag> APPROVED=<staged manifest SHA-256>"; exit 2; fi
	uv run --frozen python -m pipeline.prereg_fresh publish --model "$(MODEL)" --approved "$(APPROVED)"

prereg-fresh-status:
	uv run --frozen python -m pipeline.prereg_fresh status

prereg-fresh-dry-run:
	uv run --frozen python -m pipeline.prereg_fresh dry-run

# Score the locked test set ONCE and publish the accuracy figure (D-057). Refuses if already scored.
final-accuracy:
	uv run --frozen python -m pipeline.final_accuracy

# Freeze-time regeneration (D-229): at the model-freeze-<n> tag only, remake every published run, brief and bundle and
# check that their code hash is the tag's (validation/freeze_regeneration.json). Refuses before the tag.
freeze-regenerate:
	uv run --frozen python -m pipeline.freeze_regenerate

# Rehearsal of the same steps and checks without a tag (D-270): record in outputs/freeze_regenerate/dry_run.json;
# restore the remade files afterwards (git checkout -- docs app/public/bundles && git clean -fd -- docs/generated app/public/bundles).
freeze-regenerate-dry-run:
	uv run --frozen python -m pipeline.freeze_regenerate --dry-run

# Turbocharger T1 (D-240): option economics for PA and NH (economics only; nothing adopted, production untouched).
turbo-t1:
	for s in 42 33; do node cli/turbo-t1.ts --state $$s || exit 1; done

# Turbocharger T2 (D-240): zoning categories, nested choice and capacity for PA and NH (diagnostic; nothing adopted or scored).
turbo-t2:
	for s in 42 33; do node cli/turbo-t2.ts --state $$s || exit 1; done

# Turbocharger T3 (D-240, E-174): validation as registered in validation/turbo/t3_prereg.json (not wired to production).
# Needs the national ACS vintages (Paul, 2026-10-21): uv run --frozen python tools/turbo_t3_acs.py 2020 2019 2018 2016 2015 2014;
#   ... 2017 --skip-states 55; ... 2011 --skip-states 22; ... 2013 --skip-states 22 (gaps declared in the registration).
turbo-t3:
	uv run --frozen python tools/turbo_t3_stable.py all
	echo 2012 2014 2015 2016 2017 2018 2019 2020 2021 | tr ' ' '\n' | xargs -P 6 -I{} node cli/turbo-t3.ts --pass medians --origin {}
	node cli/turbo-t3.ts --pass fit
	echo 2012 2014 2015 2016 2017 2018 2019 2020 2021 | tr ' ' '\n' | xargs -P 6 -I{} node cli/turbo-t3.ts --pass draws --origin {} --centre 0.75
	node cli/turbo-t3.ts --pass ktest
	c=$$(node -e "console.log(JSON.parse(require('fs').readFileSync('outputs/turbo/t3/centre.json','utf8')).centre)"); \
	  if [ "$$c" != "0.75" ]; then echo 2012 2014 2015 2016 2017 2018 2019 2020 2021 | tr ' ' '\n' | xargs -P 6 -I{} node cli/turbo-t3.ts --pass draws --origin {} --centre $$c || exit 1; fi
	node cli/turbo-t3.ts --pass score

# Turbocharger T4 (TURBO-BUILD §6): gap tables and the fourplex waterfall on T1 economics and T2 zoning categories only;
# the shelved developer-choice step is not applied; explanation only, not read by production, the briefs or the app.
turbo-t4:
	for s in 42 33; do node cli/turbo-t4.ts --state $$s || exit 1; done

# Turbocharger T3b (D-240, E-178): the second registered attempt (validation/turbo/t3b_prereg.json); scored once after its push.
turbo-t3b:
	uv run --frozen python tools/turbo_t3_stable.py all
	mkdir -p outputs/turbo/t3b && cp outputs/turbo/t3/stable_2019_2023.json outputs/turbo/t3/stable_rows.json outputs/turbo/t3b/
	echo 2012 2014 2015 2016 2017 2018 2019 2020 2021 | tr ' ' '\n' | xargs -P 6 -I{} node cli/turbo-t3b.ts --pass medians --origin {}
	node cli/turbo-t3b.ts --pass fit
	echo 2012 2014 2015 2016 2017 2018 2019 2020 2021 | tr ' ' '\n' | xargs -P 6 -I{} node cli/turbo-t3b.ts --pass draws --origin {}
	node cli/turbo-t3b.ts --pass score

# Tuning program instrumentation (docs/TUNING-PROGRAM.md §1).
scorecard:
	uv run --frozen python -m pipeline.scorecard $(if $(LABEL),--label $(LABEL),)

diagnostics:
	uv run --frozen python -m pipeline.diagnostics

golden:
	node cli/golden.ts --mode live $(if $(ACCEPT),--accept $(ACCEPT),)

golden-ci:
	node cli/golden.ts --mode fixtures $(if $(ACCEPT),--accept $(ACCEPT),)

# Replication review (D-460 (repro lane)): the committed quantiles of every published run and the measured offline route.
repro-check:
	uv run --frozen python -m tools.repro_quantiles check outputs/run_42.json --label pa --offline
	uv run --frozen python -m tools.repro_quantiles check outputs/run_33.json --label nh --offline

# Replication archive (D-536): every input table of the published state runs, one offline rebuild per state.
archive:
	uv run --frozen python -m tools.replication_archive build

rebuild-state:
	@test -n "$(STATE)" || { echo "usage: make rebuild-state STATE=oh [ARCHIVE=dir] [ADU_HOLDOUT=file]"; exit 2; }
	uv run --frozen python -m tools.replication_archive rebuild --state $(STATE) $(if $(ARCHIVE),--archive $(ARCHIVE),) $(if $(ADU_HOLDOUT),--adu-holdout $(ADU_HOLDOUT),)

state-scenarios-csv:
	uv run --frozen python -m tools.replication_archive csv

repro-quantiles:
	uv run --frozen python -m tools.repro_quantiles build

offline-record:
	uv run --frozen python -m tools.offline_record run
	uv run --frozen python -m tools.offline_record record

# Build-time sensitivity panels (E-028): cached per assumptions version; runs and the app then load them.
sensitivity:
	for s in $(or $(STATES),42 33); do node cli/run.ts --state $$s --sensitivity compute --out-dir outputs/build > /dev/null || exit 1; done

# Every reasonable way to run it (D-542): the registered choice grid (validation/spread/choices.json) run with the shipped
# model, a side analysis (about 540 runs; resumable; outputs/spread/ is git-ignored) -> validation/spread/result.json,
# docs/SPREAD.md and docs/spread/spread.svg. `make spread-page` rebuilds the result and page from runs already made.
SPREAD_JOBS ?= 1
spread:
	uv run --frozen python -m tools.spread run -j $(SPREAD_JOBS)
	$(MAKE) spread-page

spread-page:
	uv run --frozen python -m tools.spread collect
	uv run --frozen python -m tools.spread page
	node app/scripts/build-spread.ts

# Sobol panel (E-061, D-086): parking and fee variance decomposition for PA and NH -> validation/sensitivity_sobol.json (~8 min).
sensitivity-sobol:
	node cli/sobol.ts

# Outside replication of the E-058 baseline benchmark table (docs/REPLICATION.md, D-110). Downloads three Census
# sources (~0.45 GB; ~0.47 GB in total with the 1990s files) and the 1990s BPS county files, reruns both back-test steps, compares with the committed file.
# Overwrites validation/baseline_backtest.json and validation/baseline_benchmarks.json (`git checkout validation/` restores).
REPL_ORIGINS := 2010,2011,2012,2013,2014,2016,2018,2019
REPL_EARLY := outputs/replication/early_permits_1990s.parquet
replicate:
	@for d in data/processed data/cache data/asof; do if [ -L $$d ]; then echo "$$d is a symlink to shared data: run make replicate in a fresh clone"; exit 1; fi; done
	GLASSBOX_ARCHIVE=0 uv run --frozen python -m pipeline.run --only census_bps_county census_acs5_county census_gazetteer_counties
	GLASSBOX_ARCHIVE=0 uv run --frozen python -m pipeline.replicate early
	mkdir -p validation/replication_run
	node cli/baseline-backtest.ts --origins $(REPL_ORIGINS) --early-permits $(REPL_EARLY) --rows yes --pre-d324 --out validation/replication_run/baseline_backtest.json > outputs/replication/step1.log
	node cli/baseline-backtest.ts --origins $(REPL_ORIGINS) --early-permits $(REPL_EARLY) --calibrate-from validation/replication_run/baseline_backtest.json --loo --rows no --pre-d324 --out outputs/replication/baseline_benchmarks.json > outputs/replication/step2.log
	uv run --frozen python -m pipeline.replicate compare

districts:
	uv run --frozen python -m districts.build

districts-check:
	uv run --frozen python -m districts.check

district-places:  ## town and county search for every state but PA and MT (app/public/bundles/<st>/places.json; needs make districts)
	uv run --frozen python -m pipeline.district_places

districts-profile:
	uv run --frozen python -m districts.profile

all-states:
	uv run --frozen python -m pipeline.all_states

profile:
	node cli/run.ts --state $(or $(STATE),42) --out-dir outputs/profile && cat outputs/profile/profile_$(or $(STATE),42).json

# Humming criteria report (docs/TUNING-PROGRAM.md; D-143): reads committed validation outputs only (seconds).
humming:
	uv run --frozen python -m pipeline.humming $(if $(HUMMING_DIR),--out-dir $(HUMMING_DIR),)

# D-324: origin-safe rolling-origin back-test over origins 2005-2020 on both horizons (pipeline/scoring_v4.py); calibration
# inputs first, then the scored tables (commit the calibration files between the steps). Re-run make humming afterwards.
scoring-v4:
	uv run --frozen python -m pipeline.scoring_v4 --step cal
	uv run --frozen python -m pipeline.scoring_v4 --step score

# E-188 (D-326; docs/FREEZE-4-IMPLEMENTATION.md): the confirmation scoring, run ONCE at the scoring commit. It refuses
# unless validation/accuracy/e188_scoring_unlock.json is valid (pipeline/e188_unlock.py) and no result exists yet.
e188-score:
	uv run --frozen python -m pipeline.e188_score

# E-188 development reading on origins 2005-2020 (already seen; labelled development, never a verdict).
e188-development:
	uv run --frozen python -m pipeline.e188_score --development

# E-189 (D-337; docs/E189-REGISTRATION.md): the 2026 year-to-date check, scored ONCE. It refuses unless
# validation/accuracy/e189_scoring_unlock.json is valid (pipeline/e189_unlock.py) and no result or start marker exists.
e189-score:
	GLASSBOX_ARCHIVE=0 uv run --frozen python -m pipeline.e189_score score

# E-189 dry run (guard G-F): the full scoring path on a dummy dataset in a throwaway clone with its own bare remote
# (commit, push, hooks with gitleaks, branch tracking); writes validation/accuracy/e189/dry_run.json. Reads no real value.
e189-dry-run:
	uv run --frozen python -m pipeline.e189_score dry-run

# P0 evaluation contract (docs/MODEL-V2-SPEC.md; validation/eval_contract.json): every humming, T3, T3b and E-177 number
# recomputed from the saved forecasts in data/eval/ (git-ignored; SHA-256 in validation/eval_forecasts_manifest.json), no
# model run (about 4 min). eval-forecasts re-saves the back-test, cycle and E-177 forecasts as exact reproductions (about
# 4 min; E177_RUNS names the Pennsylvania bill runs E-177 was finalized on); T3 and T3b need scratch checkouts
# (pipeline/eval_forecasts.py turbo, see its header).
eval-recompute:
	uv run --frozen python -m pipeline.eval_recompute

eval-forecasts:
	uv run --frozen python -m pipeline.eval_forecasts backtest
	uv run --frozen python -m pipeline.eval_forecasts cycle
	$(if $(E177_RUNS),uv run --frozen python -m pipeline.eval_forecasts e177 --runs-dir $(E177_RUNS),@echo "E177_RUNS not set: E-177 forecasts not re-saved")

# D-207: coverage and weighted interval score by horizon, county size, county type and cycle phase (runs the back-test; reporting only),
# and the proposed no-worse rule beside D-191 (reads committed result files only). Re-run make humming after eval-breakdowns.
eval-breakdowns:
	uv run --frozen python -m pipeline.eval_breakdowns

noworse-proposal:
	uv run --frozen python -m pipeline.noworse_proposal

experiments:
	uv run --frozen python -m pipeline.experiments render

# Briefs (D-170): render from the committed run files; every number is checked by R14 (tools/brief_check.py).
briefs:
	uv run --frozen python -m pipeline.briefs --no-pdf
	uv run --frozen python tools/brief_check.py

# PDFs of the briefs and of the committed dashboard output samples (release build; git-ignored; D-371): needs a local
# permissive Chromium; R14 and R16 then check them. Run after make outputs-samples, so every page is printed current.
briefs-pdf:
	uv run --frozen python -m pipeline.briefs
	uv run --frozen python tools/brief_check.py
	$(MAKE) deliverable-pages

# Page check for the two page-limited submission documents (D-426): prints the Model & Assumptions Overview and the
# Policy Scenario Comparison with the same local Chromium (US Letter, one-inch margins, 11pt single-spaced body text)
# to outputs/deliverables/ and fails if the Overview is over 25 pages or the comparison over 4 (R16 reads the PDFs too).
deliverable-pages:
	uv run --frozen python -m pipeline.deliverable_pages

# The committed record of the printed pages and the R14 number-check totals (D-432): validation/freeze5/deliverable_pages.json,
# with the model code, so slides can cite a committed file. Prints both documents, then runs tools/brief_check.py.
deliverable-record:
	uv run --frozen python -m pipeline.deliverable_pages --record

# Fiscal effects by level of government (W8a, D-354): fiscal-data downloads the open inputs through the source guard and
# builds validation/fiscal/inputs_<fips>.json from them and the published full runs (make briefs-runs; other states'
# runs in outputs/hero_baselines/); fiscal reruns the calculation from the committed inputs (offline, seeded).
FISCAL_STATES ?= 42 33 18 20 40
fiscal-data:
	for s in $(FISCAL_STATES); do uv run --frozen python -m pipeline.fiscal_fetch --state $$s || exit 1; uv run --frozen python -m pipeline.fiscal_inputs --state $$s || exit 1; done

fiscal:
	for s in $(FISCAL_STATES); do uv run --frozen python -m pipeline.fiscal --state $$s || exit 1; done

# Dashboard data (D-362): each extract the app and the generated outputs read, with the command that remakes it.
# Every step copies stored values; none changes a model number (each builder's own check refuses a mismatch).
LEVER_DATA ?= data/processed
dashboard-data: lever-grid bill-combos fiscal-bundles state-bundles accuracy-bundle outputs-samples regeneration-record repro-quantiles

lever-grid:
	node app/scripts/lever-grid.ts --data-dir $(LEVER_DATA) $(if $(LEVER_JOBS),--jobs $(LEVER_JOBS),)
	node app/scripts/build-levers.ts

bill-combos:
	node app/scripts/combo-runs.ts --data-dir $(LEVER_DATA) $(if $(LEVER_JOBS),--jobs $(LEVER_JOBS),)
	node app/scripts/build-combos.ts

hero-baselines:
	uv run --frozen python -m pipeline.hero_baselines --run

fiscal-bundles: fiscal
	node app/scripts/build-fiscal.ts

state-bundles:
	node app/scripts/build-bundles.ts --run --only IN,KS,OK
	test -f outputs/app-runs/ks-law/run_20.json || node cli/run.ts --state 20 --economy typical --lot-size-cap ks_sb418 --approval-clock ks_sb418_hb2088 --out-dir outputs/app-runs/ks-law
	node app/scripts/build-state-panels.ts --only IN,KS,OK

# D-460 (states lane): every other state and DC (app/bundles.config.json). Montana is held back (held_back in the config).
STATES_JOBS ?= 6
ROLLOUT_STATES = $(or $(STATES),$(shell node -e 'const c=require("./app/bundles.config.json");console.log(c.states.map(s=>s.abbr).filter(a=>!["PA","NH","IN","KS","OK"].includes(a)).join(","))'))
states-runs:
	node -e 'const c=require("./app/bundles.config.json");const w="$(ROLLOUT_STATES)".split(",");for(const s of c.states)if(w.includes(s.abbr))console.log(s.abbr.toLowerCase()+" "+s.fips)' \
	  | while read a f; do test -f outputs/app-runs/$$a-current/run_$$f.json || echo "$$a $$f"; done \
	  | xargs -P $(STATES_JOBS) -n 2 sh -c 'node cli/run.ts --state $$1 --economy typical --out-dir outputs/app-runs/$$0-current > /dev/null || exit 255'

states-rollout: states-runs
	node app/scripts/build-bundles.ts --only $(ROLLOUT_STATES)
	node app/scripts/build-state-panels.ts --only $(ROLLOUT_STATES)
	node app/scripts/build-maps.ts --only $(ROLLOUT_STATES)
	node app/scripts/build-index.ts

# D-460 (states lane): public budgets for the rollout states, after hero-baselines and the published runs are current
# (fiscal lane f6/states-fiscal: pipeline.fiscal_inputs then pipeline.fiscal per state, then the bundles)
states-fiscal:
	for f in $$(node -e 'const c=require("./app/bundles.config.json");const w="$(ROLLOUT_STATES)".split(",");console.log(c.states.filter(s=>w.includes(s.abbr)).map(s=>s.fips).join(" "))'); do \
	  uv run --frozen python -m pipeline.fiscal_inputs --state $$f || exit 1; \
	  uv run --frozen python -m pipeline.fiscal --state $$f $$(test -f outputs/fiscal_district_parts/official_current/district_parts_$$f.json && echo --district-parts outputs/fiscal_district_parts) || exit 1; done
	node app/scripts/build-fiscal.ts

# D-545 (f7 fiscal lane): district parts for the rollout states' public budgets: each state's published run rerun with
# the read-only dump, kept only where the rerun equals the published full run byte for byte (pipeline/fiscal_parts.py);
# also leaves the verified full run where pipeline.fiscal_inputs reads it. One run at a time. Then make states-fiscal.
states-fiscal-parts:
	uv run --frozen python -m pipeline.fiscal_parts --states $(ROLLOUT_STATES)

# D-460 (states lane): the per-state map files (docs/MAP-FILE.md) for every state with an answer bundle, PA included
state-maps:
	node app/scripts/build-maps.ts

accuracy-bundle:
	node app/scripts/build-accuracy.ts

outputs-samples:
	node app/scripts/build-outputs.ts --sample
	node app/scripts/build-outputs.ts --sample --check

regeneration-record:
	uv run --frozen python -m pipeline.regeneration_record

briefs-runs:
	uv run --frozen python -m pipeline.brief_runs
	uv run --frozen python -m pipeline.reach_uncertain --reuse
	uv run --frozen python -m pipeline.briefs --extract --no-pdf
	uv run --frozen python tools/brief_check.py

# CycloneDX SBOMs (D-331): the same pinned tools as CI's sbom job, then tools/sbom_check.py checks that every installed
# lockfile package is in its SBOM with a license. Needs make setup first; the two tools are fetched by uvx and npx.
sbom:
	mkdir -p outputs/sbom
	uvx --from cyclonedx-bom==7.5.0 cyclonedx-py environment .venv --output-format JSON --output-file outputs/sbom/python.cdx.json
	npx --yes @cyclonedx/cyclonedx-npm@6.0.1 --output-file outputs/sbom/npm.cdx.json
	cd app && npx --yes @cyclonedx/cyclonedx-npm@6.0.1 --output-file ../outputs/sbom/app-npm.cdx.json
	uv run --frozen python tools/sbom_check.py

# Committed SBOM (D-435): every package pinned in uv.lock, package-lock.json and app/package-lock.json, with license,
# archive hash, kind and dependency graph. No network; tests/python/test_sbom_lock.py (make test) fails when it is stale.
sbom-lock:
	uv run --frozen python tools/sbom_lock.py

# Five Lenses freeze-5 bundle (D-397). lenses-runs rebuilds the 29 stored lever runs the bundle reads from their recorded
# commands, in LENS_RUNS_REPO (a checkout whose model/src hashes to levers.json model_code_sha256, with data/processed
# and the sensitivity caches its runs name), into outputs/lenses/levers, and checks each SHA-256 against levers.json
# (record: packages/lenses/lever-runs-record.json). lenses-f5 writes app/public/bundles/pa/lenses/. lenses-release-check
# fails (never skips) when any stored run is absent or changed, or when the bundle does not recompute identically.
LENS_RUNS_OUT ?= outputs/lenses/levers
lenses-runs:
	@test -n "$(LENS_RUNS_REPO)" || { echo "lenses-runs: set LENS_RUNS_REPO to a checkout at the stored runs' model code"; exit 2; }
	node packages/lenses/tools/lever-runs.ts --repo $(LENS_RUNS_REPO) --out $(LENS_RUNS_OUT) $(if $(LEVER_JOBS),--jobs $(LEVER_JOBS),)

lenses-f5:
	node packages/lenses/src/cli.ts f5-bundle

lenses-release-check:
	node packages/lenses/tools/lever-runs.ts --check-only
	node packages/lenses/src/cli.ts f5-bundle --check

rules-check:
	uv run --frozen python tools/rules_check.py
	uv run --frozen python tools/no_inspection_scan.py
	node packages/law/tools/rules.ts
	node packages/lenses/tools/rules.ts

data-flood-national:
	GLASSBOX_NFIP_NATIONAL=1 uv run --frozen python -m pipeline.run --only openfema_nfip_policies

# FEMA asks that its data be deleted on request: this removes all of it at once.
purge-fema:
	rm -rf data/raw/openfema_nfip_policies data/raw/fema_nri_county data/raw/fema_nfhl_county
	rm -f data/processed/flood_insurance_county.parquet data/processed/nri_county.parquet data/processed/hazard_flood_county.parquet
	@echo "FEMA data purged (raw files and derived tables). Committed fixtures hold county aggregates only."

clean:
	rm -rf data/raw data/processed outputs

# Part A eligible-lot stack, next version beside freeze-3 (E-185; D-319). Downloads through the terms and robots guard
# (pipeline/parta/fetch.py; registration §7), development-county count queries only (the refusing reader blocks test
# counties until the E-185 scoring commit), proxies fitted on development counties, then the L0-L8 funnel ->
# validation/parta/next_version/funnel_pa.json. Not part of `make data`, `make app` or freeze-3; E-185 is not scored here (deferred, D-334).
parta:
	uv run --frozen python -m pipeline.parta.fetch
	uv run --frozen python -m pipeline.parta.blocks
	uv run --frozen python -m pipeline.parta.counts
	node parta/l0.ts
	uv run --frozen python -m pipeline.parta.proxies
	uv run --frozen python -m pipeline.parta.funnel

# D-538: forecast log that scores itself, and what better data would buy
forecast-scores:
	uv run --frozen python -m pipeline.forecast_scores run
	uv run --frozen python -m pipeline.forecast_scores --check
	uv run --frozen python -m pipeline.forecast_log_page

# E-202 (validation/registrations/e202_registration.json): the registered reading from the scores log (prints; interim
# until every test-set total is scored), and the guard G-F dry run on synthetic counts in a sparse throwaway clone.
forecast-scores-reading:
	uv run --frozen python -m pipeline.forecast_scores reading
forecast-scores-dry-run:
	uv run --frozen python -m pipeline.forecast_scores dry-run

data-value:
	uv run --frozen python -m pipeline.data_value build

data-value-check:
	uv run --frozen python -m pipeline.data_value check

# D-540: the town page's data (every municipality's reach, lots and likely homes, as stored in its funnel file).
town-bundle:
	node app/scripts/build-town.ts

# Verification from saved results uses only Python's standard library. Running
# a model uses the existing pinned environment, initialized by make setup.
.PHONY: verify-evidence replay replay-senate replay-all
verify-evidence:
	python3 -m tools.economic_evidence --check
	python3 -m tools.verify_published

replay:
	uv run --frozen python -m tools.rehearse_offline --jobs 1

replay-senate:
	uv run --frozen python -m tools.sb1346_audit

replay-all: verify-evidence
	uv run --frozen python -m tools.rehearse_offline --jobs 1 --all
	$(MAKE) replay-senate

# Read-only publication checks use Python 3.11+ and the standard library.
.PHONY: national-tables check-current validate-current replay-national
national-tables:
	@if [ -e outputs/national_tables ]; then \
	  python3 -B -m tools.rebuild_publication --check outputs/national_tables; \
	else \
	  python3 -B -m tools.rebuild_publication --out outputs/national_tables; \
	fi

check-current:
	python3 -B -m tools.current_checks

validate-current: check-current
	uv run --frozen python -m tools.validate_current

NATIONAL_ARCHIVE ?= outputs/replication/glassbox-replication-v1.0.0.tar.gz
NATIONAL_OUT ?= outputs/national-replay
replay-national:
	uv run --frozen python -m tools.replay_national --archive "$(NATIONAL_ARCHIVE)" --out "$(NATIONAL_OUT)"

.PHONY: verify-release check-history
VERIFY_OUT ?= outputs/verification
verify-release:
	uv run --frozen python -m tools.verify_release --archive "$(NATIONAL_ARCHIVE)" --out "$(VERIFY_OUT)"

check-history:
	uv run --frozen node --import ./tests/model/no-network.ts --test tools/baseline_replay/national.test.mjs
	uv run --frozen python -m unittest discover -s tools/baseline_replay -p national_inputs_test.py

.PHONY: review-kit
REVIEW_ZIP ?= outputs/Glassbox_Verification.zip
review-kit:
	python3 -BS -m tools.review_kit --out "$(REVIEW_ZIP)"
