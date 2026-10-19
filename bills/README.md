# bills/

Rule-based bill reader and bill definitions for the Pennsylvania bills (CLAUDE.md §5). Each operative clause is mapped to the model, with a citation to the official text (page, line and a quoted span under 15 words). No AI reads the bills: clause rules are written by hand, and the reader finds each quote in the text, numbers its page and line, and reads any number from the quoted words. The MPC modernization bill is not encoded yet.

| Bill | Printer's no. | What | Scenario | Overlay flags |
| ---- | ------------- | ---- | -------- | ------------- |
| HB 2186 (Inglis) | 3373 | One ADU per lot by right, all municipalities with zoning; covers Philadelphia and Pittsburgh (Title 53 reading; Paul, 2026-10-18); detached and attached ADUs and conversions | headline `adu_all_types_scenario` (detached `adu_benchmark` + the ADU-types variant, D-175) | `--adu-headline all_types` |
| SB 1346 (Rothman) | 1747 | ADUs by right through the Municipalities Planning Code (the MPC's § 107 does not name first- or second-class cities, so Philadelphia and Pittsburgh are treated as excluded; whether "home rule municipality" brings them in is a question for counsel); 14-day deemed approval of ADU permits | headline `adu_all_types_scenario` (+ `approval_clock_scenario`, separate) | `--exclude-places 4260000:42101,4261000:42003 --approval-clock pa_sb1346 --adu-headline all_types` |
| HB 2185 (Inglis) | 2841 | Duplex to quadplex where single-family homes are allowed | `missing_middle_benchmark` | `--set middle_max_units=4 --middle-parking market` |
| HB 2155 (Scott) | 2789 | No municipal parking minimums | `parking_benchmark` | none |

Status, sponsors and printer's numbers are as of 2026-10-16 from each bill's page on palegis.us (recorded in each definition).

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
