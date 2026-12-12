# Gate Dry Run (W1)

A private dry run of every contest eligibility gate (docs/CHALLENGE_SPEC.md, "Eligibility Gates") and of the build plan's rules 1 to 5 (section 0 of a private planning file, kept outside the repository), run on 2026-11-07 for decision D-331. The repository is private and stays private until Paul decides (D-258); nothing here changed a repository setting, its visibility, or anything that costs money.

**What was tested.** Branch `stageW1/gates`, cut from the integration branch at 02f95671 (the last confirmed green CI run is 66d91297, an ancestor: all four jobs passed; the run for 02f95671 itself was cancelled when integration moved on). A fresh `git clone` from GitHub into an empty scratch folder, no links and no copied data, run in an empty environment the way CI runs it (`env -i PATH=... HOME=...`). Machine: macOS 26.2, Apple silicon; uv 0.11.6, Python 3.14.4 (from `.python-version`), Node 24.15.0, npm 11.12.1.

## Checklist

| # | Gate | Result | Evidence | What remains |
| --- | --- | --- | --- | --- |
| 1 | Reproducible setup from a clean checkout, no undocumented steps | **Pass** | Fresh clone; `bash scripts/setup.sh` (CI test job) exit 0; `make all FIXTURES=1` (CI reproduce job) exit 0 in 386 s, with the Pennsylvania and New Hampshire runs written (run IDs 84418ee9f365 and 84a943e8a462); `make golden-ci` exit 0, all three golden states match. No step outside the documented commands was needed. Documentation gaps found and fixed: README asked for uv 0.9 although CI and REPLICATION.md use 0.11; README did not name the app's lockfile; README said gitleaks is only for `make rules-check`, but the commit hook that `make setup` installs needs it too; REPLICATION.md had no setup and test section; README understated the test time. | Nothing for the gate. Note: `make golden-ci` rewrites the timing fields of `validation/golden/status_fixtures.json`, so a checkout shows that file modified afterwards (timings only). |
| 2 | Automated tests pass on a clean checkout from one documented command | **Pass** | Same clone: `bash scripts/test.sh` (`make test`) exit 0. Python 1,574 passed, 22 skipped (260 s); model and app 587 passed, 5 skipped; law package 134 passed, 13 skipped; lens package 66 passed, 2 skipped; both typechecks and both package rule checks pass. Every skip is an input that is not committed (full data runs, the acquired law corpus) and prints its reason. `make test` also passes in the worktree with the full data present. | Nothing. |
| 3a | No committed secrets | **Pass** | gitleaks 8.30.1 over every commit on every ref (`gitleaks git --log-opts=--all --redact`): 1,160 commits, about 172 MB scanned, **no leaks found**. The Rules Gate R1 runs the same scan; the pre-commit hook scans staged changes. | Nothing. |
| 3b | Secret scanning enabled with zero unresolved alerts | **Blocked** (setting) | `gh api repos/PlexionDev/permit` shows `security_and_analysis: null`; the secret scanning alerts endpoint answers "Secret scanning is disabled on this repository". The repository is private and owned by a user account: secret scanning and push protection for private repositories are part of GitHub Secret Protection, a paid product for organization repositories. | Paul, at the public release: switch on secret scanning and push protection (list below). Free once public. |
| 4 | Dependabot alerts on, no unaddressed critical or high | **Fail, fixed in this branch; blocked for the rest** | Alerts are on with 0 open. But Dependabot reads the default branch, `main`, which is 1,403 commits behind integration and has neither `app/package-lock.json` (118 app packages) nor pypdf. A local check of the integration lockfiles found **pypdf 6.20.1 with 14 published advisories: 10 high, 3 medium, 1 low** (GHSA-6c7f-9265-g8fw, GHSA-jr96-gvgh-j3r4, GHSA-gmh7-3g9r-mjh5, GHSA-62m5-6wh8-28x7, GHSA-42gh-23hr-vphw, GHSA-x3rh-gjgm-fmqc, GHSA-4vqv-7265-gm2w, GHSA-5849-834g-hvw5, GHSA-mfr5-77xh-9j7h, GHSA-cggf-277g-3q54 high; all fixed by 6.21.4). Fixed: pypdf raised to 6.21.4 (`pyproject.toml` floor `>=6.21.4,<7`), and pip-audit 2.9.0 then reports no known vulnerabilities in `uv.lock`; `npm audit` reports 0 for both npm lockfiles. `dependabot.yml` covered GitHub Actions, uv and the root npm lockfile, not `app/`; the `/app` npm entry is added. Five open Dependabot pull requests (#6 to #10: setup-uv, polars, pytest, @types/node, hyparquet) are version updates against `main`, not security alerts. | Paul: bring integration onto the default branch (merge to `main`, or another default branch) so Dependabot, the dependency graph and GitHub's SBOM export see the real manifests; then close or redo #6 to #10 on integration. |
| 5 | CodeQL code scanning, no unaddressed critical or high | **Blocked** (licence terms and setting) | Code scanning is not enabled (`code-scanning/default-setup` answers 403). The CodeQL CLI was **not run locally**: its terms (GitHub CodeQL Terms and Conditions, read through the source guard on 2026-11-07, archived in the release archive) allow analysis only of an "Open Source Codebase", one released under an OSI-approved licence, and name code in a private GitHub repository as outside the licence; the paid exception needs a GitHub Advanced Security licence. The workflow `.github/workflows/codeql.yml` (python, javascript-typescript, build mode none) is in place with its triggers off (D-120). As a stand-in only, bandit 1.8.6 (Apache-2.0) over 465 of the 469 tracked Python files (the 4 with "sealed" in their path were left out): **0 high severity**; 10 medium, all reviewed: 6 SQL strings built from constants for aggregate queries to public open-data portals (no user input), and `urlopen` behind the guarded https opener (and its tests). No TypeScript scanner was run. | Paul, at the public release: switch code scanning on (list below), then confirm the first CodeQL run has no unaddressed critical or high finding. Risk: the first real scan can only happen once the repository is public. |
| 6 | OSI licence; every dependency permissive and closed-source compatible | **Pass** (one optional tool to check) | `LICENSE` is Apache-2.0 with `NOTICE`; README states it (R3). All 160 packages in `package-lock.json`, `app/package-lock.json` and `uv.lock` are on the allowlist (table below; R2 agrees). No GPL, AGPL, LGPL, MPL, EUPL, CC0 or Unlicense package. No vendored third-party code: the only retained third-party files are the challenge starter template's (Apache-2.0). | Before release: the optional wildfire step installs rasterio and numpy on demand (`uv run --with rasterio`), outside every lockfile. Both are BSD-3-Clause, but their binary wheels bundle native libraries; GEOS (LGPL-2.1), if GDAL in the rasterio wheel is built with it, and numpy's gfortran runtime (GPL-3.0 with the GCC runtime library exception) need a check. The step is maintainer-only and its county output, not the tool, feeds the pipeline; now disclosed in DISCLOSURES.md. Replacement if needed: compute the zonal statistics with a pure-Python reader, or ship only the county table (already the case). |
| 7 | SBOM exported | **Pass** (fixed) | CI's `sbom` job made CycloneDX SBOMs, but no documented local command existed. Added `make sbom` (the same pinned cyclonedx-bom 7.5.0 and @cyclonedx/cyclonedx-npm 6.0.1, output to `outputs/sbom/`) and `tools/sbom_check.py`, which fails when an installed lockfile package is missing from its SBOM or has no licence; CI now calls `make sbom`. Run on this branch: CycloneDX 1.6 files for the Python environment, root npm and app npm; `SBOM check: PASS` with 16 installed uv.lock packages, 6 root npm and 49 app npm packages, each present with a licence (the other lockfile entries are binaries for other platforms, not installed here). | At release: also export GitHub's SPDX SBOM (Insights, Dependency graph, Export SBOM), which needs the default-branch fix in gate 4. |
| 8 | Memory-safe language | **Pass** | R10 passes: our code is TypeScript (268 `.ts`, 27 `.tsx`), Python (469 `.py`) and 6 shell scripts; no C, C++, Rust, Go, Java, Swift or assembly file is tracked. | Nothing. |
| 9 | Data rules: provenance, open terms, no large data, automated acquisition, no personal data | **Fail** (one open ruling) | R4 (no file over 5 MB, data only in `data/sample/` and the manifest-checked `data/frozen/`), R5 (no personal data), R6 (78 registered sources with source, version, access date, licence, cleaning and limits), R7 (66 HTTP downloads, 12 keyless APIs; no manual, login or form step) and R12 all pass. Registry: 70 sources ok, 6 conditional and documented (FHFA land prices with no posted terms, ruled by Paul 2026-10-17; FEMA NRI and OpenFEMA terms; BTS rail stops CC-BY-3.0 US; California HCD, written confirmation requested), 2 not usable and disabled. Gap fixed: the app's hero map data (Census 1:500,000 boundaries, NLCD 2021 land cover, USGS shaded relief) was documented only in HERO-PROTOTYPE-SOURCES.md; three rows added to DATA_PROVENANCE.md. **Open:** under D-302 the freeze-3 model keeps 16 parcel-count truth rows whose terms did not clear (5 restricted, 7 needs ruling, 3 not reachable, Carbon later cleared), disclosed as limit 67, with the next version dropping 15. Rule 1 says a dataset with unclear terms stays out until it clears. Also open since D-299: the Allegheny County property assessment counts read through WPRDC (truth row 42003; `validation/office_stock.json`), whose site data-use agreement needs click-through acceptance with an indemnity, and `pipeline/access_extra.yaml` still records `data.wprdc.org` for them. | Paul: rule whether the submitted model is the next version without the 15 rows (and without the WPRDC-read counts), or how those rows clear. |
| 10 | Disclosures: AI tools and models, external services, third-party code and data, with licences | **Pass** (fixed) | DISCLOSURES.md named only Claude Opus 5.5, but AI-USE-LOG.md records Claude Sonnet 5.5 for some research sub-agents and fixes: added. The dependency table lacked the web app's packages (React, MapLibre GL JS, Vite and their helpers): added. A new table lists every tool outside the lockfiles with its licence (uv, Node and npm, CPython, gitleaks, the CycloneDX tools, pip-audit, Chromium for PDFs, GitHub Actions, the CodeQL CLI, opentimestamps-client, rasterio and numpy). Development services (GitHub, PyPI, the npm registry) added. Anthropic's output terms checked through the source guard. Third-party data: DATA_PROVENANCE.md (gate 9). | Paul: confirm which Anthropic terms the work runs under (commercial or consumer); both assign outputs to the user, per the disclosure. |

## Settings and decisions for Paul (none changed here)

| # | Item | Where | Cost |
| --- | --- | --- | --- |
| 1 | Make the repository public at submission (D-258; Paul's decision) | Settings, General, Danger Zone | Free |
| 2 | Secret scanning on, then confirm zero alerts | Settings, Code security | Free once public; for this private user-owned repository it is not available without moving it to a paid organization plan with GitHub Secret Protection |
| 3 | Push protection on | Settings, Code security | Free once public (same as 2 while private) |
| 4 | Code scanning on: either the default CodeQL setup, or re-enable the disabled CodeQL workflow and restore its push, pull request and weekly triggers (a file change in `.github/workflows/codeql.yml`, then a confirmed run). Not both. | Settings, Code security, Code scanning; Actions, CodeQL | Free once public (public repositories also get hosted runner minutes free); while private it needs a paid GitHub Code Security licence, and the CodeQL CLI terms do not allow running it on the private code |
| 5 | Private vulnerability reporting on | Settings, Code security | Free; public repositories only |
| 6 | Dependabot alerts: already on. Dependabot security updates: optional | Settings, Code security | Free |
| 7 | Bring integration onto the default branch so Dependabot, the dependency graph and the SPDX SBOM export see the real manifests (main is 1,403 commits behind and lacks the app and pypdf). **Done by 2026-11-10:** `main` points at the integration tip e289b538 (D-371 re-check) | Merge to `main`, or Settings, General, Default branch | Free |
| 8 | Close or redo the open Dependabot version pull requests against `main`: #6 to #10, and since `main` carries the app lockfile, #11 to #13 (maplibre-gl, vite 8, @types/node in `/app`); version updates, not security alerts | Pull requests | Free |
| 9 | Dependency graph on and the SPDX SBOM exported | Insights, Dependency graph | Free; on by default for public repositories |
| 10 | Data ruling: submit without the 15 unclear-terms truth rows and the WPRDC-read counts, or clear them (gate 9). **Ruled (D-334, 2026-11-07): dropped**; see docs/DISCLOSURES.md and limits 60, 67 and 68 | Decision | None |
| 11 | Confirm the Anthropic plan whose terms cover the AI-assisted work (gate 10). **Ruled (D-334, 2026-11-07): Paul's individual Claude Max plan, so the consumer terms, under which the user owns the outputs**; see docs/DISCLOSURES.md | Decision | None |

Nothing on this list needs money if the scans wait for the public release. The only paid route to run them earlier would be moving the repository into a GitHub organization on a paid plan with GitHub Secret Protection and GitHub Code Security; it is not recommended and not needed for the gates.

## Re-check, 2026-11-10 (D-371)

Repeated for the gates the repository itself can meet. The fresh-clone setup, test and SBOM runs (gates 1, 2 and 7) and the GitHub reads (gates 3b to 5) are of the integration tip e289b538 (the default branch, `main`, pointed at the same commit). The Rules Gate run with every PDF (gate 8) is of branch `stageF4/gates`: commits 482cf46b (every PDF printed), 81b74b94 (memo cut to two pages) and the review fixes after them (D-371). No setting, visibility or paid item was changed.

| # | Gate | Result now | Evidence |
| --- | --- | --- | --- |
| 1 | Reproducible setup from a clean checkout | **Pass** | Fresh `git clone` into an empty scratch folder; `env -i PATH=... HOME=... bash scripts/setup.sh` exit 0. |
| 2 | Tests from one documented command | **Pass** | Same clone, empty environment: `bash scripts/test.sh` (`make test`) exit 0 in 481 s: Python 1,795 passed, 25 skipped; model and app 687 passed, 6 skipped; law package 136 passed, 13 skipped; lens package 66 passed, 2 skipped. README's test time updated. |
| 3a | No committed secrets | **Pass** | `make rules-check` R1: gitleaks over every commit on every ref, no leaks. |
| 3b | Secret scanning on, zero alerts | **Blocked** (setting) | Still `security_and_analysis: null`. SECURITY.md said secret scanning, push protection and private vulnerability reporting were already on; corrected to describe what runs now (gitleaks in the commit hook, `make rules-check` and CI) and what is switched on at publication. |
| 4 | Dependabot alerts, no critical or high | **Pass** for alerts; settings item open | 0 open Dependabot alerts. `main` now carries the integration manifests, so Dependabot reads both npm lockfiles and `uv.lock`; `npm audit` 0 for both lockfiles and pip-audit 2.9.0 no known vulnerabilities in `uv.lock`. Eight open Dependabot version pull requests against `main` (#6 to #13; version updates, not security alerts). |
| 5 | CodeQL | **Blocked** (licence terms and setting) | Unchanged: code scanning not enabled (403); `.github/workflows/codeql.yml` in place with its triggers off; its header comment, which said the analysis runs on every push, now matches the file. |
| 6 | Licence | **Pass** | `LICENSE` Apache-2.0, `NOTICE`; R2 and R3 pass. |
| 7 | SBOM | **Pass** | `make sbom` in the clean clone: CycloneDX for Python, root npm and app npm; `SBOM check: PASS`. GitHub's SPDX export waits for the dependency graph on the public repository. |
| 8 | Dry run of the full gate checklist | **Pass** | `make rules-check` with every PDF printed (`make briefs-pdf`, which now prints the dashboard output samples too, D-371): R14 passes on all 81 PDFs; R16 passes after the briefing memo was cut to its stated two pages (coordinator ruling, D-371; it had printed at three). |

## Re-check, 2026-11-26 (D-446)

Gates 1, 2 and 7 on branch `f5/clean`, from a new `git clone --branch f5/clean` of the local integration repository (not from GitHub) into an empty scratch folder under the system temporary folder, run in an empty environment with the commands below. Machine as above (macOS 26.2, Apple silicon, uv 0.11.6, Node 24), shared with other work while it ran, so the timings are upper bounds. No setting, visibility or paid item was changed.

First clone, tip 780aa11b (2026-11-27 00:31 to 01:11 UTC):

| Step | Command | Result | Time |
| --- | --- | --- | --- |
| Setup | `env -i PATH=... HOME=... bash scripts/setup.sh` | exit 0 | 3 s (uv and npm caches warm) |
| Tests | `env -i PATH=... HOME=... bash scripts/test.sh` | **exit 2**: Python 2,443 passed, 48 skipped (each with its printed reason), **1 failed**; the later suites did not start | 1,210 s |
| Reproduce | `env -i PATH=... HOME=... make all FIXTURES=1` | **exit 2**: Python 2,445 passed, 46 skipped, the same 1 failed | 1,125 s |
| Golden | `env -i PATH=... HOME=... make golden-ci` | exit 0: Pennsylvania, New Hampshire and Rhode Island match, report-only blocks match | 22 s |
| SBOM | `make sbom` | `SBOM check: PASS` | 9 s |

**Failure and fix.** `tests/python/test_f2_tools.py::test_stub_origin_problem_accepts_only_the_dry_runs_bare_repository` builds an "outside" bare repository under the checkout's `outputs/` and expects the stub guard (`tools/f2_room_counts.py stub_origin_problem`) to refuse it because it is not under the system temporary folder. A clone that itself sits under the temporary folder puts `outputs/` inside it, so the guard rightly accepted the folder and the test's premise failed. The guard is unchanged; the test now pins the temporary folder to one inside its own `tmp_path` and builds the outside case beside it, so it holds wherever the checkout sits.

The same branch also fixes the red GitHub CI run on `f5/build` 3140f405f (run 45273092205; 8 failures in the test job, 7 in the reproduce job): the test and reproduce jobs check out the full history (`fetch-depth: 0`), the E-192 tool's truth-row refusal runs before it reads any data table, and the live-data checks of three tests skip with a printed reason on fixture data (D-446). The second clone below re-proves the gates after the fix.

Second clone, tip 8026a0ab (2026-11-27 11:20 to 13:35 UTC), after the fix, the same commands:

| Step | Result | Time |
| --- | --- | --- |
| Setup | exit 0 | 3 s |
| Tests (`bash scripts/test.sh`) | **exit 0**: Python 2,444 passed, 48 skipped; model and app 875 passed, 22 skipped; law package 136 passed, 13 skipped; lens package 74 passed, 4 skipped; both typechecks and both package rule checks pass. Every skip prints its reason (inputs that are not committed: live tables, full data runs, the acquired law corpus) | 5,169 s (the Python suite 1,307 s; the machine was shared) |
| Reproduce (`make all FIXTURES=1`) | **exit 0**: Python 2,446 passed, 46 skipped; the other suites as above | 2,914 s |
| Golden (`make golden-ci`) | exit 0: all three states match | 17 s |
| SBOM (`make sbom`) | `SBOM check: PASS` | 6 s |

`make golden-ci` rewrote the timing fields of `validation/golden/status_fixtures.json` (timings only), as noted for gate 1. (Since the replication review fixes it writes its status to `outputs/golden/fixtures/` and leaves the committed file alone unless `ACCEPT=` is given.) The temporary clone was deleted afterwards.

**GitHub CI on `f5/clean` (not yet green, infrastructure).** Two manual runs (45917235059 on 780aa11b, 46008519939 on 8026a0ab) did not reach the tests: the SBOM job passed, and the test, reproduce and rules jobs ended with "The self-hosted runner lost communication with the server" while the shared machine ran at a load average near 110 with other work; runs on `f5/build` were cancelled or queued over the same hours. The fresh clones above run the same commands as the test and reproduce jobs; a CI run on an idle runner is still owed.

## Replication review fixes, 2026-12-10

`make test` on the replication branch: exit 0; about 30 to 45 min on an idle 10-core laptop, longer on a busy one: on 2026-12-10 it used 45 min of CPU time and took 63 min of wall time at load averages of 47 to 333 (the replication review measured 49 min at 70 to 137; CI's quiet Mac about 30 min). `make data` now runs with every network request refused and leaves the tree clean; `make golden-ci` and `make replicate` write git-ignored paths only (docs/reviews/replication-review-fixes.md).

## Commands to repeat this dry run

```sh
git clone --branch stageW1/gates https://github.com/PlexionDev/permit.git clean && cd clean
env -i PATH="$PATH" HOME="$HOME" bash scripts/setup.sh
env -i PATH="$PATH" HOME="$HOME" bash scripts/test.sh
env -i PATH="$PATH" HOME="$HOME" make all FIXTURES=1
env -i PATH="$PATH" HOME="$HOME" make golden-ci
make sbom
make rules-check                                   # R1 to R19 (gitleaks over the full history included)
gitleaks git --no-banner --redact --log-opts=--all .
npm audit --package-lock-only && (cd app && npm audit --package-lock-only)
uv export --frozen --all-groups --no-hashes -o req.txt && uvx --from pip-audit==2.9.0 pip-audit -r req.txt --no-deps --disable-pip
```

## Dependency licence table (from the lockfiles, 2026-11-07)

160 packages: 25 in `package-lock.json`, 118 in `app/package-lock.json`, 17 in `uv.lock`. Every one is on the R2 allowlist. Platform binary families are grouped (each member has the same version and licence; only the one for the local platform installs). No package needs a replacement.

| Ecosystem | Lockfile | Package | Version | Use | License |
| --- | --- | --- | --- | --- | --- |
| npm | `app/package-lock.json` | @esbuild/* (26 platform packages) | 0.28.2 | dev, one per platform; only the local one installs | MIT |
| npm | `app/package-lock.json` | @mapbox/jsonlint-lines-primitives | 2.0.3 | runtime | MIT |
| npm | `app/package-lock.json` | @mapbox/point-geometry | 1.1.0 | runtime | ISC |
| npm | `app/package-lock.json` | @mapbox/tiny-sdf | 2.3.0 | runtime | BSD-2-Clause |
| npm | `app/package-lock.json` | @mapbox/unitbezier | 1.0.0 | runtime | BSD-2-Clause |
| npm | `app/package-lock.json` | @mapbox/vector-tile | 3.0.0 | runtime | BSD-3-Clause |
| npm | `app/package-lock.json` | @maplibre/geojson-vt | 6.3.0 | runtime | ISC |
| npm | `app/package-lock.json` | @maplibre/maplibre-gl-style-spec | 26.4.4 | runtime | ISC |
| npm | `app/package-lock.json` | @maplibre/mlt | 1.3.0 | runtime | (MIT OR Apache-2.0) |
| npm | `app/package-lock.json` | @maplibre/vt-pbf | 4.3.3 (was 4.3.2, with maplibre-gl 6.16.0; D-376) | runtime | MIT |
| npm | `app/package-lock.json` | @napi-rs/lzma-linux-x64-gnu | 1.5.1 | dev | MIT |
| npm | `app/package-lock.json` | @rollup/rollup-* (25 platform packages) | 4.64.7 | dev, one per platform; only the local one installs | MIT |
| npm | `app/package-lock.json` | @types/estree | 1.0.9 | dev | MIT |
| npm | `app/package-lock.json` | @types/geojson | 7946.0.16 | runtime | MIT |
| npm | `app/package-lock.json` | @types/node | 26.6.6 (was 26.6.5; D-376) | dev | MIT |
| npm | `app/package-lock.json` | @types/react | 19.3.0 | dev | MIT |
| npm | `app/package-lock.json` | @types/react-dom | 19.3.0 | dev | MIT |
| npm | `app/package-lock.json` | @typescript/typescript-* (20 platform packages) | 7.0.2 | dev, one per platform; only the local one installs | Apache-2.0 |
| npm | `app/package-lock.json` | bidi-js | 1.1.0 | runtime | MIT |
| npm | `app/package-lock.json` | csstype | 3.2.3 | dev | MIT |
| npm | `app/package-lock.json` | earcut | 3.2.4 | runtime | ISC |
| npm | `app/package-lock.json` | esbuild | 0.28.2 | dev | MIT |
| npm | `app/package-lock.json` | fdir | 6.5.0 | dev | MIT |
| npm | `app/package-lock.json` | fsevents | 2.3.3 | dev | MIT |
| npm | `app/package-lock.json` | gl-matrix | 3.4.4 | runtime | MIT |
| npm | `app/package-lock.json` | json-stringify-pretty-compact | 4.0.0 | runtime | MIT |
| npm | `app/package-lock.json` | kdbush | 4.1.0 | runtime | ISC |
| npm | `app/package-lock.json` | maplibre-gl | 6.16.0 (was 6.14.0; D-376) | runtime | BSD-3-Clause |
| npm | `app/package-lock.json` | minimist | 1.2.8 | runtime | MIT |
| npm | `app/package-lock.json` | murmurhash-js | 1.0.0 | runtime | MIT |
| npm | `app/package-lock.json` | nanoid | 3.3.20 | dev | MIT |
| npm | `app/package-lock.json` | pbf | 5.1.2 | runtime | BSD-3-Clause |
| npm | `app/package-lock.json` | picocolors | 1.1.1 | dev | ISC |
| npm | `app/package-lock.json` | picomatch | 4.0.7 | dev | MIT |
| npm | `app/package-lock.json` | postcss | 8.5.30 | dev | MIT |
| npm | `app/package-lock.json` | potpack | 2.1.0 | runtime | ISC |
| npm | `app/package-lock.json` | protocol-buffers-schema | 3.6.1 | runtime | MIT |
| npm | `app/package-lock.json` | quickselect | 3.0.0 | runtime | ISC |
| npm | `app/package-lock.json` | react | 19.3.1 | runtime | MIT |
| npm | `app/package-lock.json` | react-dom | 19.3.1 | runtime | MIT |
| npm | `app/package-lock.json` | require-from-string | 2.0.2 | runtime | MIT |
| npm | `app/package-lock.json` | resolve-protobuf-schema | 2.1.0 | runtime | MIT |
| npm | `app/package-lock.json` | rollup | 4.64.7 | dev | MIT |
| npm | `app/package-lock.json` | scheduler | 0.28.0 | runtime | MIT |
| npm | `app/package-lock.json` | source-map-js | 1.2.2 | dev | BSD-3-Clause |
| npm | `app/package-lock.json` | tinyglobby | 0.2.17 | dev | MIT |
| npm | `app/package-lock.json` | tinyqueue | 3.0.0 | runtime | ISC |
| npm | `app/package-lock.json` | typescript | 7.0.2 | dev | Apache-2.0 |
| npm | `app/package-lock.json` | undici-types | 8.9.0 | dev | MIT |
| npm | `app/package-lock.json` | vite | 7.3.7 (kept: vite 8 needs lightningcss, MPL-2.0; D-376) | dev | MIT |
| npm | `package-lock.json` | @types/node | 26.6.6 (was 26.6.5; D-376) | dev | MIT |
| npm | `package-lock.json` | @typescript/typescript-* (20 platform packages) | 7.0.2 | dev, one per platform; only the local one installs | Apache-2.0 |
| npm | `package-lock.json` | hyparquet | 1.32.0 (was 1.31.4; D-376) | runtime | MIT |
| npm | `package-lock.json` | typescript | 7.0.2 | dev | Apache-2.0 |
| npm | `package-lock.json` | undici-types | 8.9.0 | dev | MIT |
| npm | `package-lock.json` | yaml | 2.9.1 | runtime | ISC |
| python | `uv.lock` | colorama | 0.4.6 | Windows only, not installed on macOS or Linux | BSD-3-Clause (approved exception, tools/rules/license-exceptions.yaml) |
| python | `uv.lock` | et-xmlfile | 2.0.0 | runtime (pipeline) | MIT License |
| python | `uv.lock` | iniconfig | 2.3.1 | dev (tests, license check) | MIT |
| python | `uv.lock` | openpyxl | 3.1.5 | runtime (pipeline) | MIT License |
| python | `uv.lock` | packaging | 26.3 | dev (tests, license check) | Apache-2.0 OR BSD-2-Clause |
| python | `uv.lock` | pip-licenses | 5.5.5 | dev (tests, license check) | MIT |
| python | `uv.lock` | pluggy | 1.6.0 | dev (tests, license check) | MIT License |
| python | `uv.lock` | polars | 2.1.0 (was 2.0.0; D-376) | runtime (pipeline) | MIT License |
| python | `uv.lock` | polars-runtime-32 | 2.1.0 (was 2.0.0; D-376) | runtime (pipeline) | MIT License |
| python | `uv.lock` | prettytable | 3.18.0 | dev (tests, license check) | BSD-3-Clause |
| python | `uv.lock` | pygments | 2.21.0 | dev (tests, license check) | BSD-2-Clause |
| python | `uv.lock` | pypdf | 6.21.4 (was 6.20.1; D-331) | runtime (pipeline) | BSD-3-Clause |
| python | `uv.lock` | pyshp | 3.1.6 | runtime (pipeline) | MIT |
| python | `uv.lock` | pytest | 9.2.0 (was 9.1.1; D-376) | dev (tests, license check) | MIT |
| python | `uv.lock` | pytest-socket | 0.8.1 | dev (tests, license check) | MIT |
| python | `uv.lock` | pyyaml | 6.0.3 | runtime (pipeline) | MIT License |
| python | `uv.lock` | wcwidth | 0.9.2 | dev (tests, license check) | MIT License |

Tools outside the lockfiles (not shipped, not needed to run the tool) are listed with their licences in [DISCLOSURES.md](DISCLOSURES.md), "Tools Outside the Lockfiles". Flag: rasterio and numpy, optional and maintainer-only (gate 6).
