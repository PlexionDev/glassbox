# Freeze-5 reproducibility diagnosis (D-422)

Branch f5/fixes, from tag freeze-5 (bc172f6a1). Written 2026-11-15 for validation item V10 of
validation/freeze5/validation_report.md (branch f5/validation, 88a1a244b), which said the published Pennsylvania
reproduce command, run alone, gives 120,494 / 138,036 / 168,397 instead of the published 120,694 / 138,620 / 169,533,
and matches only after `make sensitivity`. Nothing below was tuned or changed to make a check pass; no model code, no
published file and no published number was changed.

## Finding in plain words

- The published reproduce command does not depend on `make sensitivity`. Run alone from an empty outputs/ folder
  (no sensitivity cache), `node cli/run.ts --state 42` gives 120,694 / 138,620 / 169,533, and its run file is byte for
  byte the published brief run (SHA-256 8694bacc...4623, outputs/briefs/runs/pa/run_42.json in
  validation/freeze5/run_record.json). The same command run again with the cache present gives the same bytes.
- 120,494 / 138,036 / 168,397 is the `--live` run, not the published command. The validation runner's step V10live ran
  `node cli/run.ts --state 42 --live`; that run uses 1,000 draws (cli/run.ts LIVE_DRAWS, line 622) instead of the
  production 5,000 (assumptions/baseline.yaml draws). Its log (outputs/f5valid/logs/V10live.log in the validation
  worktree) prints exactly these figures, while V10.log (the plain command, run before `make sensitivity`, V12) prints
  the published 120,694 / 138,620 / 169,533. The report read the live run's figures as the plain command's.
  Rerun here from a clean cache: the live run gives 120,494 / 138,036 / 168,397 again.
- So the correct answer under the model as documented is the published one: 120,694 / 138,620 / 169,533 (production
  draw count, the run the published files cite). No published number changes.

## The real weakness found on the way (held, not changed: cli/ is a frozen path)

A `--live` run carries the production run's ID (cefc59635355) and prints the production reproduce command
(`make setup && make data-live && node cli/run.ts --state 42`), with no `--live` and no draw count, although its figures
differ. cli/run.ts leaves `live` out of the run ID and of the reproduce command (the run ID hashes `--draws` only when it
is given, line 3509; PANEL_FLAGS drops `live`, line 629). That is what made the live figures look like a failed
reproduction. Fixing it means changing cli/run.ts (a path the Spokane scorer pins to freeze-5) and would change the
reproduce block, and so the bytes, of every live-path run file, including the 291 lever-grid runs. Held for the
coordinator.

The same gap, smaller: the reproduce command a run file carries never names `--sensitivity skip`, `--live` or the
`GLASSBOX_GRID_KEY` environment variable, so validation/freeze5/run_record.json (which copies each file's own command)
under-states how three families were made. Each reproduces byte for byte with the command in the table below.

## Which runs share a dependency (sample rerun from a clean outputs state)

Every run below started with no outputs/cache (the only file under outputs/ that cli/run.ts reads; cli/run.ts lines
3412 and 3460-3471, cli/live-cache.ts), into its own out-dir, and its run file's SHA-256 was compared with the record.
"Warm" means the run started after a plain PA run had built the production sensitivity panel (what `make sensitivity`
leaves).

| Run (record) | Command as made | Clean | Warm |
|---|---|---|---|
| PA brief run (run_record) | `node cli/run.ts --state 42` | match | match |
| NH brief run | `node cli/run.ts --state 33` | match | |
| PA HB 2185 brief run | `... --state 42 --set middle_max_units=4 --middle-parking market --reach-population hb2185` | match | |
| app run ks-law (Kansas) | `... --state 20 --economy typical --lot-size-cap ks_sb418 --approval-clock ks_sb418_hb2088` | match | |
| app run pa-current | `... --state 42 --economy typical` | match | |
| hero baseline NH (33) | `... --state 33 --sensitivity skip` | match | |
| hero baseline CA (06) | `... --state 06 --sensitivity skip` | match | |
| lever grid official_current (grid_record) | `GLASSBOX_GRID_KEY=official_current node cli/run.ts --state 42 --live --draws 5000 --economy typical` | match | differs |
| lever grid mm_u2_required | same, `--set middle_max_units=2`, key mm_u2_required | match | |
| lever grid f5_opt_floor_0p125_s3_current | same, `--opt-out floor --opt-out-share 0.125 --opt-out-seed 3` | match | |
| combined-bills current (run_record) | its recorded SHA-256 is the grid's official run's; made the same way (app/scripts/combo-runs.ts) | match (by that run) | differs |

What the differences are:
- Live-path runs (the 291 lever-grid runs, the combined-bills and funnel runs) read the sensitivity panel from the
  cache only. Made with no cache they carry "not built" in their `sensitivity` block, which is how they were recorded
  (validation/d387/grid_record.json says so, D-406). After `make sensitivity` the same command loads the panel, and the
  file differs in its `sensitivity` block only (6 pointers; no figure outside it). So these runs depend on the cache in
  the opposite direction to the report's claim: they reproduce only without it. Their figures do not move.
- The grid, combined-bills and funnel runs need `GLASSBOX_GRID_KEY=<id>` (set by app/scripts/lever-grid.ts and
  combo-runs.ts); without it the only difference is `/lever_settings/grid_key` (null).
- Hero baselines are made with `--sensitivity skip` (pipeline/hero_baselines.py line 74). The recorded command without
  it makes the brief run's file instead (same figures, plus the sensitivity panel).
- No run's figures depend on the cache. The 51 hero baselines, the 10 app runs, the 8 brief runs and the lever pin panel
  are made in auto or skip mode, where D-270 already makes the file independent of the cache.

## Installed packages against the lockfiles (coordinator's lead)

The node_modules linked from ~/Projects/permit-f5build differ from package-lock.json: hyparquet 1.31.4 (locked 1.32.0)
and @types/node 26.6.5 (26.6.6); in app/, maplibre-gl 6.14.0 (6.16.0), @maplibre/vt-pbf 4.3.2 (4.3.3) and @types/node
26.6.5 (26.6.6). The other differences are platform packages for other systems, absent as expected. The Python
environment (.venv) matches uv.lock (colorama is Windows-only; the project itself is not installed as a package).

This worktree's links were replaced by its own `npm ci` and `npm --prefix app ci` (permit-f5build was not touched), so
it runs hyparquet 1.32.0 as locked. hyparquet 1.32.0 changes the parquet reader's source (a new ALP decoder and edits in
eleven files). Eight runs were then repeated from a clean cache: the PA brief run (clean and warm), the NH brief run, the
HB 2185 brief run, the Kansas law app run, the grid's official run with its key, and the NH and CA hero baselines. All
eight match their recorded SHA-256 byte for byte. So the published runs, made with 1.31.4, are the runs a clean
checkout with the locked 1.32.0 makes; the version does not interact with the sensitivity cache (the warm PA run
matches too). maplibre-gl and vt-pbf are map display packages that no run reads. Rebuilding permit-f5build's
node_modules to the lock is left to the coordinator.

## Scope of the claim

Sampled, not exhaustive: 29 reruns covering every family in the two records (brief runs, app runs, hero baselines,
combined bills, three lever-grid runs of 291). Not rerun: the funnel runs (same files as three combined-bills runs by
SHA-256), the lever pin panel, the other 288 grid runs. The live goldens (V4) are a separate matter (validation/freeze5/
golden_trace.md).
