# bills/

Rule-based bill reader and bill definitions for the Pennsylvania bills (CLAUDE.md §5). Each operative clause is mapped to the model, with a citation to the official text (page, line and a quoted span under 15 words). No AI reads the bills: clause rules are written by hand, and the reader finds each quote in the text, numbers its page and line, and reads any number from the quoted words. The MPC modernization bill is not encoded yet.

| Bill | Printer's no. | What | Scenario | Overlay flags |
| ---- | ------------- | ---- | -------- | ------------- |
| HB 2186 (Inglis) | 3373 | One ADU per lot by right, all municipalities with zoning | `adu_benchmark` | none |
| SB 1346 (Rothman) | 1747 | ADUs by right through the Municipalities Planning Code (Philadelphia and Pittsburgh are outside it) | `adu_benchmark` | none (exclusion not modeled yet) |
| HB 2185 (Inglis) | 2841 | Duplex to quadplex where single-family homes are allowed | `missing_middle_benchmark` | `--set middle_max_units=4` |
| HB 2155 (Scott) | 2789 | No municipal parking minimums | `parking_benchmark` | none |

Status, sponsors and printer's numbers are as of 2026-10-16 from each bill's page on palegis.us (recorded in each definition).

## Files

| Path | What |
| ---- | ---- |
| `reader.py` | `fetch` (download the PDFs, hash them, write numbered text), `read` (rules → definitions), `check` (definitions are current) |
| `sources/manifest.json` | For each bill: printer's number, PDF URL, retrieval date, PDF SHA-256 and size, text SHA-256, extraction method |
| `sources/*.txt` | The bill's numbered lines (`p<page> l<line>: text`) extracted from the official PDF — the hashed text every citation is checked against. The PDFs themselves go to `data/raw/bills/` and are not committed. |
| `rules/<bill>.yaml` | Hand-written clause rules: quote, topic, plain reading, values (numbers extracted from the quote by pattern), model mapping |
| `definitions/<bill>.json` | Generated definition: source and hashes, status, overlay (scenario + `--set` pins + command), clauses with citations, municipal exclusions, absence checks (opt-out words searched), summary |
| `definitions/adu_hb2186_vs_sb1346.json` | Topic-by-topic House-vs-Senate ADU comparison, overlay diff and the municipalities only one bill excludes (FIPS place and county-subdivision codes) |
| `schema/bill_definition.schema.json` | Schema every definition validates against |

## Model mapping kinds

- **set** — the clause changes an existing assumption; it becomes a `--set id=value` flag.
- **default** — the clause matches an existing assumption's current value.
- **structural** — the clause matches how the model is built (a named element in a named file; the tests check it still exists).
- **not_modeled** — no existing parameter expresses the clause; the reason says whether the run over- or understates the bill.

Parameters are never invented, and the reader never changes model code or `assumptions/`.

## Running a bill

```sh
uv run python -m bills.reader check                    # definitions match the rules and hashed texts
node cli/run.ts --state 42 --set middle_max_units=4    # HB 2185 (read missing_middle_benchmark)
node cli/run.ts --state 42                             # HB 2186, SB 1346 (adu_benchmark); HB 2155 (parking_benchmark)
uv run python -m bills.reader fetch                    # refresh texts from palegis.us (network), then `read`
```

Limits: the two ADU bills currently run identically; the Senate bill's exclusion of Philadelphia and Pittsburgh, HB 2185's population and density thresholds and every effective-date delay need model inputs that do not exist yet (listed as not_modeled in each definition).
