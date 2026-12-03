# bills/

Rule-based bill reader and bill definitions for the Pennsylvania bills (CLAUDE.md §5). Each operative clause is mapped to the model, with a citation to the official text (page, line and a quoted span under 15 words). No AI reads the bills: clause rules are written by hand, and the reader finds each quote in the text, numbers its page and line, and reads any number from the quoted words. The MPC modernization bill is not encoded yet.

| Bill | Printer's no. | What | Scenario | Overlay flags |
| ---- | ------------- | ---- | -------- | ------------- |
| HB 2186 (Inglis) | 3373 | One ADU per lot by right, all municipalities with zoning; covers Philadelphia and Pittsburgh (Title 53 reading; Paul, 2026-10-18); detached and attached ADUs and conversions | headline `adu_all_types_scenario` (detached `adu_benchmark` + the ADU-types variant, D-175) | `--adu-headline all_types` |
| SB 1346 (Rothman) | 1747 | ADUs by right through the Municipalities Planning Code (the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether "home rule municipality" brings them in is a question for counsel); 14-day deemed approval of ADU permits | headline `adu_all_types_scenario` (+ `approval_clock_scenario`, separate) | `--exclude-places 4260000:42101,4261000:42003 --approval-clock pa_sb1346 --adu-headline all_types` |
| HB 2185 (Inglis) | 2841 | Duplex to quadplex where single-family homes are allowed | `missing_middle_benchmark` | `--set middle_max_units=4 --middle-parking market` |
| HB 2155 (Scott) | 2789 | No municipal parking minimums | `parking_benchmark` | none |

Status, sponsors and printer's numbers are as of 2026-10-16 from each bill's page on palegis.us (recorded in each definition).

Model version 6 (D-440, E-199) adds two scenario inputs for the ADU bills, on the all-types headline: `--adu-attached-lots on` (rowhouse and twin lots as a second lot pool, with the ADU types they can hold; HB 2186 only, since SB 1346 reaches single-family detached lots) and `--adu-size-cap hb2186|sb1346` (the half-the-house size limit, by AHS house floor areas). Both live in `cli/adu-lots.ts` with their parameters in `assumptions/version6/adu_bill_lots.yaml`. The overlays above stay as published until the bill runs are rerun for version 6, because the committed results extract must come from each overlay's own command; the version 6 mapping is written beside the clauses it changes in `rules/hb2186.yaml` (eligible_lots, max_size_cap_floor) and `rules/sb1346.yaml` (max_size_cap_floor). With it, HB 2186's command becomes `node cli/run.ts --state 42 --adu-attached-lots on --adu-headline all_types --adu-size-cap hb2186` and SB 1346's `node cli/run.ts --state 42 --exclude-places 4260000:42101,4261000:42003 --approval-clock pa_sb1346 --adu-headline all_types --adu-size-cap sb1346`.

## Files

| Path | What |
| ---- | ---- |
| `reader.py` | `fetch` (download the PDFs, hash them, write numbered text), `read` (rules → definitions), `check` (definitions are current) |
| `sources/MPC_ACT247_P6.txt` | Excerpt of the Municipalities Planning Code (page 6, section 107 "Municipality"), hashed; SB 1346's reach cites it |
| `sources/manifest.json` | For each bill: printer's number, PDF URL, retrieval date, PDF SHA-256 and size, text SHA-256, extraction method |
| `sources/*.txt` | The bill's numbered lines (`p<page> l<line>: text`) extracted from the official PDF — the hashed text every citation is checked against. The PDFs themselves go to `data/raw/bills/` and are not committed. |
| `rules/<bill>.yaml` | Hand-written clause rules: quote, topic, plain reading, values (numbers extracted from the quote by pattern), model mapping |
| `definitions/<bill>.json` | Generated definition: source and hashes, status, overlay (scenario + `--set` pins + command), clauses with citations, municipal exclusions, absence checks (opt-out words searched), summary |
| `definitions/adu_hb2186_vs_sb1346.json` | Topic-by-topic House-vs-Senate ADU comparison, overlay diff and the municipalities only one bill excludes (FIPS place and county-subdivision codes) |
| `schema/bill_definition.schema.json` | Schema every definition validates against |
| `results/pa_adu_runs.json` | Extract of the ADU bills' own runs (run ID, command, run-file hash; HB 2186's result split by ADU type on both runs), read into the comparison (D-175) |
| `sources/T53_2962_P1_2.txt`, `sources/FCCHRA_ACT155_P8_9.txt` | Hashed excerpts of the home rule laws behind HB 2186's coverage reading (53 Pa.C.S. § 2962; First Class City Home Rule Act § 18) |

## Model mapping kinds

- **set** — the clause changes an existing assumption; it becomes a `--set id=value` flag.
- **default** — the clause matches an existing assumption's current value; with `parameters` and `bound`, every draw of each listed parameter lies within a limit read from the quote (HB 2186's size limits on every priced ADU size, D-175).
- **structural** — the clause matches how the model is built (a named element in a named file; the tests check it still exists).
- **flag** — the clause is applied by a scenario input of `cli/run.ts` (D-093): `--exclude-places <place>:<county>,…` (municipalities a bill does not reach: a place that is a whole county drops it; a place inside a county scales that county's increment by the share of its homes outside the place, ACS B25024), `--middle-parking market` (no parking minimums for missing-middle buildings: builders provide the parking scenario's spaces built anyway) or `--adu-headline all_types` (an ADU bill that allows every ADU type is headlined on all types, adu_all_types_scenario, D-175) or `--approval-clock pa_sb1346` (SB 1346's 14-day ADU deemed approval, P1 lever 3, E-080: a pending bill run as a proposal; its ADUs are reported as a separate increment, `approval_clock_scenario`).
- **not_modeled** — no existing parameter expresses the clause; the reason says whether the run over- or understates the bill.

Parameters are never invented, and the reader never changes model code or `assumptions/`. With none of these flags set, every model result is identical to a run without them (golden tests, D-093).

## Running a bill

```sh
uv run python -m bills.reader check                    # definitions match the rules and hashed texts
node cli/run.ts --state 42 --set middle_max_units=4 --middle-parking market   # HB 2185 (missing_middle_benchmark)
node cli/run.ts --state 42 --adu-headline all_types --out-dir outputs/bill_hb2186   # HB 2186 (all ADU types, D-175)
node cli/run.ts --state 42 --exclude-places 4260000:42101,4261000:42003 --approval-clock pa_sb1346 --adu-headline all_types --out-dir outputs/bill_sb1346   # SB 1346 (all types + its 14-day clause)
node cli/run.ts --state 42                             # HB 2155 (parking_benchmark)
uv run python -m bills.reader results                  # extract both ADU bill runs -> bills/results/pa_adu_runs.json, then `read`
uv run python -m bills.reader fetch                    # refresh texts from palegis.us (network), then `read`
```

Limits: HB 2185's population and density thresholds (follow-up: Census county-subdivision population and land area, bulk files, no key) and every effective-date delay need model inputs that do not exist yet (listed as not_modeled in each definition).

## Pending bills for Indiana and Kansas (D-372)

`pending_records.py` builds a per-state pending-bill list (win plan W7 / N2) for the two other full-run states, from official legislative records only: `fetch` reads through the source guard (`pipeline/source_access.py`, `pipeline/http.py`); `build` and `check` run offline.

| Path | What |
| ---- | ---- |
| `pending/<in,ks>.json` | The list: access record (robots, terms pages checked, the Kansas biennium scan), what is pending, the app label, and each listed bill's status, chamber, last action and date, levers changed (cited), whether a definition was written |
| `pending/rules/<in,ks>.yaml` | Hand-written readings and labels |
| `pending/status/ks.json` | Status records as published by the Kansas Legislature's API |
| `sources/KS_*.txt`, `sources/pending_manifest.json` | Printed texts as numbered lines (lines counted from the top of each page) and the read records with SHA-256 |
| `schema/pending_list.schema.json` | Schema every list validates against |

As of 2026-11-10: Kansas has nothing pending (the 2025-2026 biennium has ended; its housing bills are listed with their final status); Indiana's record (iga.in.gov) cannot be read (robots rules answer with an HTML page, refused by the guard), so no list is given.

```sh
uv run python -m bills.pending_records check    # lists match the readings, status extracts and hashed texts
uv run python -m bills.pending_records fetch    # network: re-read the records through the guard, then `build`
```

## Bill watch (D-442)

`watch.py` checks each build state's official legislative record for new or changed housing bills, through the source
guard only, and writes `watch/<state>.json` (number, title, prime sponsor, chamber, status, last action and date,
official link, the rule terms matched, whether a definition exists, and what changed since the last check) plus the
bill pickers' file `app/public/bundles/bill_watch.json`. Housing relevance is the written rule `watch/housing_rule.yaml`.
A state whose record the guard refuses is "checked by hand", with the reason. Each encoded bill's printer's number is
compared with the record; a new one is flagged, never re-encoded here. How to encode a new bill: `docs/ENCODING-A-BILL.md`.

```sh
make bill-watch                                  # network: every state, a few minutes; designed to run once a day
uv run python -m bills.watch check               # offline: watch files follow the current rule; the app file matches
```
