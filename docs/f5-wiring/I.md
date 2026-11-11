# F5 wiring note, group I: opt_out (local opt-out and the floor clause)

Decision D-388. Spec: docs/F4-LEVER-DESIGN.md section 4.11 and levers/f4/levers_f4.yaml (D-373), with the coordinator's rulings (the share is a user setting shown with its range; the label "assumption-driven: shows direction, not size"; D-384's distribution rule; nothing from portal.ct.gov). This note is for the integrator, who owns `cli/run.ts`, `app/scripts/lever-grid.ts`, `app/lib/levers.ts`, `model/index.ts` and `model/src/benchmarks.ts`. Group I changed none of them; it extended `cli/district-increments.ts` (not integrator-owned: `placeSplitShares` weights, `optOutOutsideShares`, `districtIncrements`'s `optOut`) under the coordinator's rulings.

## What group I built

- **Model** (`model/src/exclusions.ts`, exported through the existing `export *` in `model/index.ts`, no edit there):
  - `optOutExclusions(parts, counties, setting, rng, alreadyExcluded)` returns `{ rows, municipalities, reachedSfDetached, targetSfDetached, optedOutSfDetached }`. `rows` are `ExcludedPlace` rows keyed by 10-digit county subdivision codes, the same shape `reachExclusions` returns, so `reformReach` and D-381's district path take them unchanged. `setting` is `"none"` (official, returns no rows) or `{ share, floor, restrictiveWeight, restrictive }`.
  - Whole municipalities opt out: one uniform per municipality is drawn from `rng` in code order (always all 2,560, whatever the setting or the exclusions), the key is ln(u) / weight (weight `restrictiveWeight` for restrictive towns, 1 otherwise), and municipalities are taken highest key first while the opted-out single-family detached homes are below `share` of those the run reaches. Every county part of a taken municipality is a row, its counts times (1 minus `floor`).
  - `alreadyExcluded`: municipality codes (state + 5-digit county subdivision) already out of the run. They cannot opt out and are not in the base, so `reformReach` never sees a part twice. Unknown codes are refused.
  - `restrictiveTowns(tracker.municipalities)`: the municipalities whose ADU status is `not_adopted` or `partial` in `assumptions/local_implementation/42.json` (33 of 73 tracked).
- **Assumptions** (`assumptions/levers/opt_out.yaml`, read only with the flag): `f4_opt_out_share` 0.25 (user setting, 0 to 0.7), `f4_opt_out_restrictive_weight` 2 (1 to 4), `f4_floor_credit` 0.2 (0 to 0.5), all `fixed` (not drawn; see "One selection per run"); `evidence_label`; the three settings.
- **Tests**: `tests/model/opt-out.test.ts`.

## One selection per run (accepted by the coordinator on D-388)

The register words the change as "a per-draw opted-out share of each county's lots". It is built as one seeded selection per run, the same municipalities in every draw, because the coordinator's ruling requires the district split to give the districts inside opted-out municipalities no share through D-381's 10-digit path, and that path, like `c.reformReach`, takes one fixed list per run. A selection that changed draw by draw would need per-draw reach in every consumer of `c.reformReach` (benchmarks.ts and five other groups' files) and a per-draw district split, which D's path does not have. **Accepted (coordinator ruling 1):** which towns opt out is not knowable and staff set the share. Consequences: (1) the run's band does not include which towns opt out; the disclosure says so (`disclosure` in `assumptions/levers/opt_out.yaml`, shown on screen and in the limits), and the three-seed sensitivity runs below are **required**, with their spread shown beside the result; (2) `f4_opt_out_restrictive_weight` and `f4_floor_credit` are fixed at their centrals, their ranges run as full-run sensitivities, so `validation/input_medians.json` gains no rows (checked: its tests pass unchanged). 
## Exact call (cli/run.ts, in the municipal-exclusions block, after D's reach rows)

```ts
// once per run; OPT_OUT is "none" unless the flag is given
const tracker = TRACKER; // assumptions/local_implementation/42.json (already read by run.ts; absent under --as-of)
const optFile = loadYaml("assumptions/levers/opt_out.yaml"); // validateAssumptions as for the other lever files
const setting: OptOutSetting = OPT_OUT === "none" ? "none" : {
  share: OPT_OUT_SHARE ?? param(optFile, "f4_opt_out_share").value,
  floor: OPT_OUT === "opt_out_no_floor" ? 0 : (OPT_OUT_FLOOR ?? param(optFile, "f4_floor_credit").value),
  restrictiveWeight: OPT_OUT_WEIGHT ?? param(optFile, "f4_opt_out_restrictive_weight").value,
  restrictive: restrictiveTowns(tracker!.municipalities),
};
const already = [...EXCLUDE.map((e) => e.place), ...new Set(reachRows.map((e) => municipality(e.place)))];
const opt = optOutExclusions(parts, countyHomes, setting, makeRng(streamSeed(seed, ["f4_opt_out", "f4_opt_out_2", "f4_opt_out_3"][OPT_OUT_SEED - 1]!)), already, REACH_SETTING);
const reach = reformReach([...placeRows, ...reachRows, ...opt.rows]);
for (const c of contexts) { const r = reach.get(c.geoid); if (r) c.reformReach = { lots: r.lots, units: r.units }; }
```

`parts` and `countyHomes` are D's (docs/f5-wiring/D.md: the frozen `cousub_reach_pa.csv` and `cousub_reach_county_pa.csv`, SHA-256 checked against `data/frozen/manifest.json`). **Refused (coordinator ruling 3):** `--opt-out` with `--reach-population hb2185` and `--reach-district-share` above 0. Under the district reading a non-qualifying municipality is only partly out, so it could neither opt out nor keep a floor without counting part of its lots twice, and the district split cannot hold two partial weights for one town. `optOutExclusions` throws when given that `REACH_SETTING` (tested); the CLI should refuse the flag pair before reading data, with the same reason.

**Floor and the local ADU town mix.** County output is linear in reached lots for ADUs and missing middle (tested at function level: `runAduBenchmark` and `runMissingMiddleBenchmark` at reach 0, 0.2, 0.37 and 0.8 equal reach times the reach-1 output, draw by draw), so counting an opted-out town's lots at the floor share is the register's floor (a share of the reform's output the town still allows), with one condition on the integrator's side: in the tracker town mix (`localTowns`, cli/run.ts, D-109), an opted-out tracked town stays in the mix with its weight times the floor (`t.sf_detached x floor / countyLots / reach`), and is left out at floor 0, as excluded towns are today. With that rule a town at floor f gives exactly f x its full output plus (1 minus f) x the output without it (tested with a partial and an adopted town); leaving it at full weight overstates current law (tested to differ). No change to `benchmarks.ts` is needed.

```ts
const optWeight = new Map(opt.rows.map((e) => [municipality(e.place), setting === "none" ? 1 : setting.floor]));
// in the localTowns loop: skip a town whose optWeight is 0; otherwise multiply its weight by optWeight.get(municipality(t.geoid)) ?? 1
```

**District split (coordinator rulings on D-388).** The opt-out goes through `districtIncrements`'s own `optOut` argument, separate from `exclude`, and its shares come from `optOutOutsideShares` (cli/district-increments.ts):

```ts
const optOut = opt.rows.length ? {
  rows: opt.rows, floor: setting === "none" ? 0 : setting.floor, basisPlaces: reached.map((b) => b.place),
  outside: await optOutOutsideShares(DATA, opt.rows, setting === "none" ? 0 : setting.floor, [...EXCLUDE, ...reachForDistricts, ...reached]),
} : undefined;
const out = districtIncrements({ shares, outside, exclude: EXCLUDE, scenarios: scen, draws, baselineBalance2031: districtBaselineBalance2031,
  ...(split ? { split } : {}), ...(allocation ? { allocation } : {}), ...(optOut ? { optOut } : {}), drawsSink });
// the same `optOut` in the second districtIncrements call (the sensitivity sink, cli/run.ts near line 3207)
```

`placeSplitShares(DATA, [...EXCLUDE, ...reached])` is called exactly as today (opt-out rows are not added to it). What `districtIncrements` then does, only in counties holding an opted-out town and only for scenarios the exclusions reach (TOD and the E-181 baseline keep today's split):
- **Opt-out only** (Bucks): shares of 2020 block population outside the towns that opt out, their blocks counted at the floor share. Lower district 018 (wholly inside Bensalem and Hulmeville) gets 0 at floor 0 and, at floor f, f x its share without opt-out over (1 minus (1 minus f) x the towns' population share), draw by draw (tested end to end).
- **A reached basis place in the county** (HB 2186 runs: Allegheny with Pittsburgh, Philadelphia): the inside component keeps the basis places' own shares (`split.inside`, unchanged), the outside component uses the opt-out shares, and the outside mass is the reached homes outside the basis places over all reached homes after the opt-out: (f minus Eo) / ((f minus Eo) + (1 minus f minus Ei)), f D-229's reach share, Eo and Ei the opted-out (floor-scaled) lot or home shares outside and inside the basis places. So Pittsburgh's homes stay in Pittsburgh's districts and none go to opted-out districts (tested: every other Allegheny town opted out at floor 0 puts all of Allegheny's homes in Pittsburgh's districts; one town at floor 0.3 gives the formula's mass). Philadelphia opting out: its districts keep Philadelphia's own shares (and 0 when the county increment is 0).
- **An excluded basis place in the county** (SB 1346 runs, Allegheny): the outside shares are the opt-out shares with Pittsburgh fully out, so Pittsburgh's districts stay at 0.
- Counties and districts add to the state in every draw (tested in every case).

**E-181 (coordinator ruling 2).** E-181 (adopted) is unchanged for every run without opt-out: with no `optOut`, or one with no rows, `districtIncrements` returns today's output bit for bit (tested: SHA-256 digests of placeSplitShares and districtIncrements outputs and every district draw, for six setups (no allocation, E-176 and E-181, each for an HB 2186-style and an SB 1346-style run), were taken from the pre-group-I code on origin/f5/build and are reproduced by today's code, tests/model/opt-out-district-frozen.ts; and an empty opt-out list gives today's output). In an opt-out run, counties containing an opted-out town are split by the block-weighted shares above, without E-181's spread, and `allocation_uncertainty` carries `not_applied: "E-181 spread not applied in counties with towns that opt out (what-if setting)"` with `not_applied_counties`; write that sentence into the run's allocation note. Every other county keeps E-181's split, bit for bit (tested).

**Output.** In `exclusionOut`, write the setting, the seed stream key, `opt.municipalities.length`, `opt.optedOutSfDetached / opt.reachedSfDetached` (the share taken, at or just above the setting) and the opted-out municipality codes (up to about 2,560; or their count by county).

## Flags and defaults (proposed)

| Flag | Values | Default | Notes |
| --- | --- | --- | --- |
| `--opt-out` | `none`, `no-floor`, `floor` | `none` | Acts on every scenario that reads `c.reformReach` (the scope of `--exclude-places`, D-205; TOD excepted as today). Refuse with `--as-of` (the tracker is not read as of a date) and `--place`. Refuse outside Pennsylvania until another state's county-subdivision table and tracker are frozen. |
| `--opt-out-share` | 0 to 0.7 (the app's range); the function accepts 0 to 1 | 0.25 | The user setting. Refused without `--opt-out` at any value, 0.25 included (D-396). The app offers only the stored shares 0.125, 0.25, 0.375, 0.5 and 0.7, each at the three seeds. |
| `--floor-credit` | 0 to 0.5 | 0.2 | Only with `floor`. Built as `--floor-credit` (this note first called it `--opt-out-floor`; recorded under D-396). Refused without `--opt-out floor` at any value, 0.2 included (D-396). |
| `--opt-out-weight` | 1 to 4 | 2 | Sensitivity runs only. |
| `--opt-out-seed` | 1, 2, 3 | 1 | The selection stream: 1 is `f4_opt_out`, 2 is `f4_opt_out_2`, 3 is `f4_opt_out_3` (`selection_seeds` in the lever file). Required runs: all three at every stored share (ruling 1). |

Each enters the run key (D-254) and the Reproduce command only when not at its default; `--opt-out-seed` enters the run key whenever `--opt-out` is not `none` (even at 1), so the three seed runs have distinct run IDs and the seed is always printed. The floor is refused at 1 up front (`optOutExclusions` and `optOutOutsideShares` throw: a floor of 1 keeps the whole reform, which is "no opt-out"); the flag's range is 0 to 0.5. `app/lib/levers.ts`: the lever shows the share slider with its range 0 to 0.7, the three settings, and the label "assumption-driven: shows direction, not size" beside every result away from "no opt-out"; disclosure from the lever file (`disclosure`, which starts with the register's `opt_out.disclosure.limit`), and the bias line from the lever file (`bias: unknown`, `bias_reason`: "If large suburban towns opt out first, the result runs high; if small towns do, low."), shown with the disclosure.

## Published runs that must stay identical in value

- Every published run at the default (`none`): all PA, NH and other-state runs, the workspace and answer bundles, district figures, every `combos.json` cite. With `none` the opt-out block is skipped entirely: no `excluded_places.opt_out` and no opt-out district split. The run file's `lever_settings` (D-387) still records `opt_out: "none"`, as it records every lever's setting, so a new run file at `none` carries that one field and no figure changes (corrected under D-396).
- The SB 1346 runs (`--exclude-places 4260000:42101,4261000:42003`): at `none` and at share 0 `optOutExclusions` returns no rows and `reformReach` is identical bit for bit (tested with `Object.is`); the district shares for Allegheny and Philadelphia are deep-equal to today's.
- The HB 2185 and HB 2186 runs: no exclusion, unchanged.

Run IDs and the model code hash change (exclusions.ts changed); values do not.

## Full-run checks (wave 2/3, integrator)

1. Default runs: every published figure identical in value (the freeze-5 comparison).
2. Share grid (register emulator rule): full runs at 0, 0.25, 0.5 and 0.7, held-out at 0.125 and 0.375, with `no-floor` and `floor`; the straight line is shown only where both emulator thresholds pass at the held-out settings. Share 0 equals `none` exactly.
3. Statewide and every county's five-year P50 for each scenario that reads reach: non-increasing in the share at a fixed seed (the opted-out set only grows), non-decreasing in the floor.
4. Share 1 with `no-floor` gives 0 for every scenario that reads reach (statewide, every county and every district).
5. **Required (ruling 1):** three selection seeds (stream keys `f4_opt_out`, `f4_opt_out_2`, `f4_opt_out_3`, listed as `selection_seeds` in the lever file) at every stored share; the spread of the statewide, county and district P50 across the three is shown beside each opt-out result. Sensitivities: weight 1 and 4 and floor 0 and 0.5 at share 0.25.
6. With `--exclude-places` (SB 1346) at any share: each county's reach is at most the place-only reach, Philadelphia and Pittsburgh never opt out, and nothing throws "listed twice".
7. Counties and districts sum to the state in every run; same seed gives identical results; P10 <= P50 <= P90.
8. District allocation at `no-floor`: every district whose 2020 populated blocks all lie in opted-out municipalities shows 0 homes for every scenario the reach applies to; at `floor`, such a district shows homes, and districts still sum to the county and the state draw by draw.
9. On screen: the evidence label and the disclosure from the lever file ("How many towns opt out, and which, is assumed and set by the user; the result moves almost one for one with that share. The range shown does not include which towns opt out: the towns are one seeded choice, and the spread across three such choices is shown beside the result."), bias unknown, and the three-seed spread.
