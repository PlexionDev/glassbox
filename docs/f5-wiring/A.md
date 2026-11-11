# F5 wiring note, group A: tod_frequency (D-378)

Lever register entry: `levers/f4/levers_f4.yaml` id `tod_frequency` (D-373). Settings: "rail only", 10, 15 (official), 20, 30 minutes peak headway. No model/src change. Built in `adapters/national/gtfs_frequent_stops.py`; tests in `tests/python/test_tod_frequency.py`.

## What group A built

- `min_departures(h)`: departures of one route and direction needed in each two-hour weekday peak, `ceil(120 / h)` (10 gives 12, 15 gives 8, 20 gives 6, 30 gives 4). 15 equals the existing `MIN_DEPARTURES`.
- `frequent_stops(path, headway_minutes=15)` and `clean(raw_dir, source, headway_minutes=15)`: the existing rule with the headway as a parameter. Defaults are the official rule, so `pipeline.run` is unchanged.
- `rebuild(h, out)`: remakes the table at headway `h` from the feeds already cached in the release archive (`data/archive/gtfs_frequent_stops`), with no network. The feed set is the committed record `validation/gtfs_feed_basis.json` (713 kept); each feed is the newest archived copy fetched at or before the pinned fetch time in `validation/freeze3/freeze_manifest.json` (2026-10-23T16:21:58Z), or the archived copy the record names; every copy's SHA-256 is checked. It writes Parquet exactly as `pipeline.run` does (`clean`, PII column drop, Snappy). At 15 minutes it reports `matches_official` (rows equal the official table: same schema, every column equal once sorted) and `bytes_match_official` (file bytes equal the pin).
- Constants: `OFFICIAL_HEADWAY = 15`, `HEADWAYS = (10, 15, 20, 30)`, `RAIL_ONLY = "rail"`, `RAIL_ONLY_LABEL` (the on-screen and run-file label for the rail-only setting).
- `table_path(h, processed)`: `frequent_bus_stops.parquet` at 15, `frequent_bus_stops_h{h}.parquet` otherwise.

## Building the tables (no fetch)

```
uv run --frozen python -m adapters.national.gtfs_frequent_stops --headway 15 --out /tmp/h15.parquet   # check only; exits 1 unless its rows equal the official table's
uv run --frozen python -m adapters.national.gtfs_frequent_stops --headway 10   # writes data/processed/frequent_bus_stops_h10.parquet
uv run --frozen python -m adapters.national.gtfs_frequent_stops --headway 20   # writes data/processed/frequent_bus_stops_h20.parquet
uv run --frozen python -m adapters.national.gtfs_frequent_stops --headway 30   # writes data/processed/frequent_bus_stops_h30.parquet
```

The command refuses to write the official file (15 without `--out`). Run it in the locked environment (`uv run --frozen`). The file bytes depend on the polars version that writes them: the official table was written under polars 2.0.0, and D-376 moved `uv.lock` to polars 2.1.0. Under the current lock the 15-minute rebuild gives the same 10,113 rows as the official table (same schema; every column equal once sorted, and equal in the order written) with a new byte hash, 5417e3941cb9702c974c8ffe9bffa6a3e855eb5633654746ad1a6cbb7c84fb01; under polars 2.0.0 it gave the pinned bytes, f1d43d25...b534. The check is therefore on rows, and freeze-5 re-records this table's hash. The 10, 20 and 30 minute tables also have the same rows under both versions. A copied `.venv` must have its script first lines pointed at its own Python, or `pytest` runs the other checkout's interpreter. Results of the group A build under the current lock (polars 2.1.0; 2026-11-10, written to a scratch folder, not to the shared `data/processed`):

| Headway | Departures per peak | Rows | Feeds with stops | SHA-256 | Pennsylvania rows |
| --- | --- | --- | --- | --- | --- |
| 10 | 12 | 1,047 | 40 | 97a1a0e4b66436607bdb2214c3682c0e076e6fdcd501f33fc0459ae0e84668fa | 0 |
| 15 (official) | 8 | 10,113 | 89 | 5417e3941cb9702c974c8ffe9bffa6a3e855eb5633654746ad1a6cbb7c84fb01 (rows equal the official table; the pinned bytes f1d43d25...b534 were written under polars 2.0.0) | 0 |
| 20 | 6 | 17,255 | 121 | b3681d671d5db164a7fe46aefdf374e8b8d6699f78b0600da0f3f30f4c6fa0b8 | 8 (Altoona) |
| 30 | 4 | 59,532 | 262 | 3a2b63532dcb889caa87d30f62529619f9d58ee3e67db1d4bfa318f1888953c4 | 1,103 (9 agencies) |

Pennsylvania has no frequent bus stop at 10 or 15 minutes because the SEPTA and Pittsburgh Regional Transit feeds are skipped under their terms (D-278, D-279). So in Pennsylvania runs, "rail only", 10 and 15 give the same figures; only the label differs for "rail only".

## Flag for `cli/run.ts` (integrator)

Proposed: `--tod-stops <rail|10|15|20|30>`, default `15`.

- `15`: read `data/processed/frequent_bus_stops.parquet` exactly as today (same code path, same D-247 stop when missing).
- `10`, `20`, `30`: read `table_path(h)`; if the file is missing the run stops with the build command above. Never fall back to the official table or to rail only.
- `rail`: bus stops are an empty list; no bus table is read; the run carries its own label (for example `tod_stops: { setting: "rail", label: RAIL_ONLY_LABEL }`), separate from `tod_rail_only`. `--allow-rail-only-tod` keeps its D-247 meaning only (a missing official table), and the two flags are never merged.
- Record the setting in `panel_flags`, and the SHA-256 of the table actually read in `reproduce.optional_tables.frequent_bus_stops` (the run ID already hashes the table bytes, so use the variant's bytes).
- `--as-of` runs read no bus table (today's feeds postdate every cutoff); refuse any setting other than 15 with `--as-of`.
- `runTodBenchmark` and `model/src/tod.ts` are unchanged; only the bus stop list passed to `stationAreas` changes.

## Published runs that must stay identical in value at 15 minutes

Every published run and figure: `docs/generated/runs/*.json` (all states), the workspace and answer bundles, district figures and every `combos.json` cite. At 15 the official table is read unchanged, and a rebuild has the same rows, so any value difference points at the flag wiring. Run IDs and the code hash may change (D-373 C1); the freeze-5 republish handles them.

## Full-run checks the integrator must run

1. Official: with `--tod-stops 15` (and with the flag omitted), every published run is identical in value; `reproduce.optional_tables.frequent_bus_stops.sha256` is the hash of the table actually read (f1d43d25...b534 today; freeze-5 re-records it if the table is rewritten under the current lock); `combos.json` unchanged.
2. One full run per setting (rail, 10, 20, 30) for every published state (register: "Discrete: one full run per setting"); same seed gives identical results; P10 at most P50 at most P90; counties and districts sum to the state; output at least 0.
3. Other scenarios unchanged: only the TOD scenario moves between settings.
4. Direction (mandatory, coordinator ruling): TOD station-area homes, by tract, county and statewide, and five-year output never fall from rail to 10 to 15 to 20 to 30. See the limit below.
5. "Rail only" equals a run with an empty bus stop list and carries its own label; it is never labelled `tod_rail_only`.
6. Station-area homes never exceed county homes, at every setting.
7. Published comparison (`pipeline/evidence.py` consistency rule): implied five-year added homes as a share of station-area stock at each setting against K10 (0 to 4.5%, median 2.4%, IQR 0 to 4.1%, n 5). A failure is an on-screen label and a limits line, never a re-tune.
8. Disclosure on every non-official setting: "Looser frequency rules add bus stops whose areas take a rate measured mostly around rail and citywide upzonings; Los Angeles's bus-defined incentive areas showed no permitted-home effect." Bias: over.
9. Pennsylvania line (register `disclosure.pennsylvania`, exported as `PENNSYLVANIA_NOTE`), shown on screen at every setting other than 15 minutes in Pennsylvania runs: "SEPTA and Pittsburgh Regional Transit bus feeds are excluded under their terms; in Pennsylvania rail only, 10 and 15 minutes give the same result, and looser settings add stops in smaller systems only."

## Limit found while building (for the integrator and the coordinator)

The table keeps one row per feed per ~50 m cell (the first qualifying stop in the feed's stop order). A looser headway always covers every cell a stricter one covers (tested), but in a few cells a newly qualifying stop comes first in the feed and replaces the stop kept at the stricter setting: 36 cells from 10 to 15, 137 from 15 to 20, 221 from 20 to 30, nationwide; moved by at most 39, 54 and 62 m (median about 22 m); none in Pennsylvania. Because `stationAreas` uses the union of circles, such a move can in principle lower one tract's share slightly, so check 4 is a full-run check rather than a property of the table. The official table is not affected. **Coordinator ruling (2026-11-10):** the cell-level superset is accepted; check 4 is mandatory; if it ever fails in any tract, the fix is a nested stop choice within a cell (keep the stop the stricter setting kept) for settings other than 15, which leaves the official table unchanged.
